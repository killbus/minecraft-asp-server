"""Frozen layout5 checks independent of current capture/admission modules."""

import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from tests import scratch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import legacy_backup as history

STAMP = "20261128-101530-123456"
FIXTURE = ROOT / "tests/fixtures/legacy-layout5" / STAMP


def encoded(document):
    return (json.dumps(document, sort_keys=True, indent=2) + "\n").encode()


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


class LegacyLayout5Tests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("legacy-layout5-"))

    def fixture(self, name="case", *, windows=False):
        target = self.root / name / STAMP
        shutil.copytree(FIXTURE, target)
        if windows:
            recovery = self.document(target, "recovery.json")
            for key, value in recovery["binding"].items():
                if isinstance(value, str) and value.startswith("/removed/layout4-deployment"):
                    recovery["binding"][key] = "Z:" + value
            recovery["binding"]["path_flavor"] = "windows"
            self.save(target, "recovery.json", recovery)
            mapping = self.document(target, "catalog.json")
            mapping["backup_resolved_targets"] = ["Z:/removed/layout4-deployment/backups"]
            self.save(target, "catalog.json", mapping)
            self.rehash(target)
        return target

    def document(self, snapshot, name):
        return json.loads((snapshot / "provenance" / name).read_bytes())

    def save(self, snapshot, name, document):
        (snapshot / "provenance" / name).write_bytes(encoded(document))

    def rehash(self, snapshot):
        metadata = json.loads((snapshot / "snapshot.json").read_bytes())
        metadata["source_sha256"] = {
            path.relative_to(snapshot / "provenance").as_posix(): digest(path.read_bytes())
            for path in (snapshot / "provenance").rglob("*") if path.is_file()}
        (snapshot / "snapshot.json").write_bytes(encoded(metadata))
        entries = {path.relative_to(snapshot).as_posix(): digest(path.read_bytes())
                   for path in snapshot.rglob("*") if path.is_file()
                   and path.name not in ("COMPLETE", "manifest.sha256")}
        (snapshot / "manifest.sha256").write_bytes("".join(
            f"{value}  {name}\n" for name, value in sorted(entries.items())).encode())

    def replace_report(self, snapshot, payload):
        observation = self.document(snapshot, "admission-observation.json")
        row = observation["reports"][0]
        (snapshot / "provenance" / row["payload"]).unlink()
        if payload is None:
            (snapshot / "provenance/evidence").rmdir()
            row.update(presence="missing", payload=None, sha256=None, size=None)
        else:
            row.update(payload="evidence/" + digest(payload) + ".md",
                       sha256=digest(payload), size=len(payload))
            (snapshot / "provenance" / row["payload"]).write_bytes(payload)
        self.save(snapshot, "admission-observation.json", observation)

    def test_pinned_fixture_and_cross_host_paths(self):
        self.assertEqual("d7f1a01597feedf99228c5b4e48b630ad4c7a45ed531bfd743d7db37fd9ab654",
                         digest((FIXTURE / "manifest.sha256").read_bytes()))
        for windows in (False, True):
            snapshot = self.fixture(str(windows), windows=windows)
            report = history.verify_snapshot(snapshot, instance_id="alpha")
            self.assertEqual("layout5", report.format)
            self.assertEqual(16, report.files_verified)
            self.assertTrue(any("Frozen layout5" in note for note in report.notes))
            self.assertTrue(any("no current retention" in note for note in report.notes))

    def test_optional_observation_states_preserve_generation_and_offline_history(self):
        for state in ("absent", "invalid-json", "unsupported-schema", "invalid-schema",
                      "source-stale", "report-stale", "missing", "empty", "other-platform"):
            for generation in (None, "historical-generation"):
                with self.subTest(state=state, generation=generation):
                    snapshot = self.fixture(state + str(generation))
                    observation = self.document(snapshot, "admission-observation.json")
                    admission = self.document(snapshot, "admission.json")
                    if state in ("absent", "invalid-json", "unsupported-schema"):
                        self.replace_report(snapshot, None)
                        observation["reports"] = []
                        if state == "absent":
                            (snapshot / "provenance/admission.json").unlink()
                            observation.update(presence="absent", evidence_mode="none",
                                               status="absent", reasons=["record-absent"])
                        else:
                            raw = b"{not-json" if state == "invalid-json" else b'{"schema_version":1}'
                            (snapshot / "provenance/admission.json").write_bytes(raw)
                            observation.update(evidence_mode="raw-only", status="invalid", reasons=[state])
                    elif state in ("report-stale", "empty", "missing"):
                        self.replace_report(snapshot, {"report-stale": b"later report", "empty": b"",
                                                       "missing": None}[state])
                        observation = self.document(snapshot, "admission-observation.json")
                        observation.update(status="stale" if state == "report-stale" else "invalid",
                                           reasons={"report-stale": ["report-digest-mismatch"],
                                                    "empty": ["report-digest-mismatch", "report-empty"],
                                                    "missing": ["report-missing"]}[state])
                    else:
                        if state == "source-stale":
                            admission["profile_sha256"] = "0" * 64
                            observation.update(status="stale", reasons=["source-digest-mismatch"])
                        elif state == "invalid-schema":
                            admission.pop("readiness_adapter")
                            observation.update(status="invalid", reasons=["invalid-schema"])
                        else:
                            admission["platforms"] = ["windows"]
                            observation.update(status="platform-unadmitted", reasons=["platform-not-admitted"])
                        self.save(snapshot, "admission.json", admission)
                    self.save(snapshot, "admission-observation.json", observation)
                    metadata = json.loads((snapshot / "snapshot.json").read_bytes())
                    metadata.update(generation=generation,
                                    provenance_source="offline-observed" if generation is None else "generation")
                    (snapshot / "snapshot.json").write_bytes(encoded(metadata))
                    self.rehash(snapshot)
                    self.assertEqual("layout5", history.verify_snapshot(snapshot).format)

    def test_uppercase_raw_settings_sha1_keeps_historical_normalization(self):
        snapshot = self.fixture()
        settings = self.document(snapshot, "settings.json")
        descriptor = settings["resource_packs"]["default"]
        descriptor["sha1"] = descriptor["sha1"].upper()
        self.save(snapshot, "settings.json", settings)
        self.rehash(snapshot)
        self.assertEqual("layout5", history.verify_snapshot(snapshot).format)

    def test_recomputed_hashes_cannot_hide_semantic_tampering(self):
        cases = [
            ("admission-observation.json", lambda d: d.update(status="stale")),
            ("admission-observation.json", lambda d: d.update(reasons=["source-digest-mismatch"])),
            ("admission-observation.json", lambda d: d.update(reports=[])),
            ("admission-observation.json", lambda d: d["reports"][0].update(size=True)),
            ("admission-observation.json", lambda d: d["reports"][0].update(size=0)),
            ("admission-observation.json", lambda d: d["reports"][0].update(payload="evidence/unknown.md")),
            ("admission.json", lambda d: d["evidence"]["packs"].update(path="settings/private.json")),
            ("admission.json", lambda d: d["evidence"]["packs"].update(path="public/packs/private.json")),
            ("admission.json", lambda d: d["evidence"]["packs"].update(path="../outside.md")),
            ("admission.json", lambda d: d["evidence"]["packs"].update(path="profiles/paper/evidence/NATIVE.md")),
            ("packs.json", lambda d: d["assets"][0].update(size=True)),
            ("packs.json", lambda d: d["assets"][0].update(size=0)),
            ("packs.json", lambda d: d["assets"][0].update(sha1="0" * 40)),
            ("packs.json", lambda d: d["assets"][0].update(sha256="0" * 64)),
            ("packs.json", lambda d: d["assets"][0].update(payload="assets/packs/other.zip")),
            ("packs.json", lambda d: d.update(assets=[])),
            ("packs.json", lambda d: d["slots"][0].update(mode="external")),
            ("settings.json", lambda d: d["resource_packs"]["default"].update(asset="../historical.zip")),
            ("settings.json", lambda d: d["resource_packs"]["default"].update(url="https://example.invalid/other.zip")),
            ("recovery.json", lambda d: d.update(schema_version=3)),
            ("recovery.json", lambda d: d["binding"].update(pack_root="/elsewhere/packs")),
            ("recovery.json", lambda d: d["binding"].pop("admission")),
            ("recovery.json", lambda d: d.update(admission={"reference": "admission.json"})),
            ("recovery.json", lambda d: d["external_assets"]["resource-packs"].update(status="external")),
            ("recovery.json", lambda d: d["inputs"][0].update(environment="OTHER_SECRET")),
            ("deployment.json", lambda d: d.update(default_instance="missing")),
            ("deployment.json", lambda d: d["instances"]["beta"].update(directory="public/packs")),
            ("deployment.json", lambda d: d["instances"]["beta"].update(settings="public/packs/private.json")),
            ("catalog.json", lambda d: d.update(backup_resolved_targets=["/elsewhere/backups"])),
            ("tooling.json", lambda d: d.update(requirements_text="tampered")),
            ("config.lock.json", lambda d: d["files"][0].update(sha256="0" * 64)),
            ("runtime.lock.json", lambda d: d["artifacts"][0].update(version="1.21")),
        ]
        for index, (name, mutate) in enumerate(cases):
            with self.subTest(index=index, source=name):
                snapshot = self.fixture(str(index))
                document = self.document(snapshot, name)
                mutate(document)
                self.save(snapshot, name, document)
                self.rehash(snapshot)
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)

    def test_exact_report_and_asset_coverage_and_hashes(self):
        for case in ("extra-report", "extra-asset", "extra-asset-directory", "extra-provenance-directory",
                     "missing-asset", "changed-asset", "missing-pack-root", "missing-source",
                     "native-properties-directory"):
            with self.subTest(case=case):
                snapshot = self.fixture(case)
                asset = next((snapshot / "assets/packs").iterdir())
                if case == "extra-report":
                    (snapshot / "provenance/evidence/unclaimed.md").write_bytes(b"extra")
                elif case == "extra-asset":
                    (asset.parent / "extra.zip").write_bytes(b"extra")
                elif case == "extra-asset-directory":
                    (asset.parent / "empty").mkdir()
                elif case == "extra-provenance-directory":
                    (snapshot / "provenance/empty").mkdir()
                elif case == "changed-asset":
                    asset.write_bytes(b"corrupted but manifest rehashed")
                elif case == "missing-source":
                    (snapshot / "provenance/deployment.json").unlink()
                elif case == "native-properties-directory":
                    (snapshot / "data/server.properties").mkdir()
                else:
                    asset.unlink()
                    if case == "missing-pack-root":
                        asset.parent.rmdir()
                self.rehash(snapshot)
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)

    def test_native_property_slots_use_frozen_java_properties_rules(self):
        snapshot = self.fixture()
        settings = self.document(snapshot, "settings.json")
        settings.pop("resource_packs")
        self.save(snapshot, "settings.json", settings)
        native = (b"# escaped keys and last key wins\r\nresource-pack=ignored\r\n"
                  b"resource\\u002dpack : https\\://packs.example.invalid/\\\r\n native.zip\r\n"
                  b"resource-pack-sha1=" + b"a" * 40 + b"\n")
        (snapshot / "data/server.properties").write_bytes(native)
        packs = {"schema_version": 1, "slots": [{"kind": "native", "name": None, "mode": "external",
                 "asset": None, "url": "https://packs.example.invalid/native.zip", "sha1": "a" * 40}], "assets": []}
        self.save(snapshot, "packs.json", packs)
        for asset in (snapshot / "assets/packs").iterdir():
            asset.unlink()
        recovery = self.document(snapshot, "recovery.json")
        recovery["external_assets"]["resource-packs"] = {
            "status": "external", "reference": "packs.json", "slots": [{"kind": "native", "name": None}]}
        self.save(snapshot, "recovery.json", recovery)
        self.rehash(snapshot)
        self.assertEqual("layout5", history.verify_snapshot(snapshot).format)
        (snapshot / "data/server.properties").write_bytes(native + b"resource-pack=other\n")
        self.rehash(snapshot)
        with self.assertRaises(history.LegacyBackupError):
            history.verify_snapshot(snapshot)

    def test_report_and_raw_record_limits(self):
        for case in ("report", "raw"):
            snapshot = self.fixture(case)
            if case == "report":
                self.replace_report(snapshot, b"x" * (8 * 1024 * 1024 + 1))
                observation = self.document(snapshot, "admission-observation.json")
                observation.update(status="stale", reasons=["report-digest-mismatch"])
            else:
                self.replace_report(snapshot, None)
                (snapshot / "provenance/admission.json").write_bytes(b"x" * (1024 * 1024 + 1))
                observation = self.document(snapshot, "admission-observation.json")
                observation.update(evidence_mode="raw-only", status="invalid", reasons=["invalid-json"], reports=[])
            self.save(snapshot, "admission-observation.json", observation)
            self.rehash(snapshot)
            with self.assertRaises(history.LegacyBackupError):
                history.verify_snapshot(snapshot)

    def test_provenance_limits_refuse_before_accumulating_oversized_bytes(self):
        record = self.root / "record.json"
        record.write_bytes(b"x" * 9)
        with patch.object(history, "_l5_RECORD_LIMIT", 8), \
                patch.object(history, "_blocks", side_effect=AssertionError("oversized record was opened")):
            with self.assertRaisesRegex(history.LegacyBackupError, "byte limit"):
                history._l5_read_provenance({"provenance/admission.json": record}, ["admission.json"])
        first, second = self.root / "first.md", self.root / "second.md"
        first.write_bytes(b"1234")
        second.write_bytes(b"5678")
        read_blocks = history._blocks

        def limited_blocks(path):
            self.assertNotEqual(second, path, "total report budget must refuse before the next read")
            yield from read_blocks(path)

        with patch.object(history, "_l5_REPORT_LIMIT", 5), \
                patch.object(history, "_l5_TOTAL_REPORT_LIMIT", 7), \
                patch.object(history, "_blocks", side_effect=limited_blocks):
            with self.assertRaisesRegex(history.LegacyBackupError, "byte limit"):
                history._l5_read_provenance(
                    {"provenance/evidence/first.md": first, "provenance/evidence/second.md": second},
                    ["evidence/first.md", "evidence/second.md"])

    def test_standalone_readonly_no_core_import_or_archived_path_access(self):
        snapshot = self.fixture(windows=True)
        standalone = self.root / "standalone.py"
        standalone.write_bytes((ROOT / "scripts/legacy_backup.py").read_bytes())
        before = {p.relative_to(snapshot).as_posix(): (p.stat().st_mtime_ns, p.read_bytes())
                  for p in snapshot.rglob("*") if p.is_file()}
        result = subprocess.run([sys.executable, "-I", "-B", str(standalone), str(snapshot), "--json"],
                                cwd=self.root, capture_output=True, text=True, timeout=20)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("layout5", json.loads(result.stdout)["format"])
        for private in ("UNRESOLVED", "packs.example.invalid", "jdk/bin/java", "source_sha256"):
            self.assertNotIn(private, result.stdout + result.stderr)
        original_open = os.open

        def readonly_open(path, flags, *args, **kwargs):
            self.assertTrue(Path(path).is_relative_to(snapshot))
            self.assertFalse(flags & (os.O_CREAT | os.O_RDWR | os.O_WRONLY | os.O_TRUNC | os.O_APPEND))
            return original_open(path, flags, *args, **kwargs)

        with patch.dict(os.environ, {}, clear=True), patch.object(os, "open", side_effect=readonly_open), \
                patch.object(Path, "write_bytes", side_effect=AssertionError("no writes")), \
                patch.object(Path, "mkdir", side_effect=AssertionError("no locks")), \
                patch.object(os, "chmod", side_effect=AssertionError("no permissions changes")):
            history.verify_snapshot(snapshot)
        after = {p.relative_to(snapshot).as_posix(): (p.stat().st_mtime_ns, p.read_bytes())
                 for p in snapshot.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        tree = ast.parse(standalone.read_text())
        imports = {alias.name.split(".")[0] for node in ast.walk(tree)
                   if isinstance(node, ast.Import) for alias in node.names}
        imports.update(node.module.split(".")[0] for node in ast.walk(tree)
                       if isinstance(node, ast.ImportFrom) and node.module)
        self.assertLessEqual(imports, sys.stdlib_module_names)


if __name__ == "__main__":
    unittest.main()
