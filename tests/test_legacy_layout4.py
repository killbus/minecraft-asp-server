"""Pinned layout4 archives and semantic negatives independent of current core."""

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
FIXTURE = ROOT / "tests/fixtures/legacy-layout4" / STAMP


def encoded(document):
    return (json.dumps(document, sort_keys=True, indent=2) + "\n").encode()


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


class LegacyLayout4Tests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("legacy-layout4-"))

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

    def rehash(self, snapshot, *, rebind_admission=False):
        if rebind_admission:
            admission = self.document(snapshot, "admission.json")
            for field, name in (("profile_sha256", "profile.json"),
                                ("runtime_lock_sha256", "runtime.lock.json"),
                                ("config_lock_sha256", "config.lock.json")):
                admission[field] = digest((snapshot / "provenance" / name).read_bytes())
            self.save(snapshot, "admission.json", admission)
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

    def test_pinned_fixture_and_cross_host_bindings_verify(self):
        self.assertEqual("layout4", history.verify_snapshot(FIXTURE).format)
        for windows in (False, True):
            snapshot = self.fixture(str(windows), windows=windows)
            report = history.verify_snapshot(snapshot, instance_id="alpha")
            self.assertEqual(13, report.files_verified)
            self.assertTrue(any("Frozen layout4" in note for note in report.notes))
            self.assertTrue(any("no current retention" in note for note in report.notes))
            self.assertFalse(any("reports, tooling and environment secrets are not captured" in note
                                 for note in report.notes))

    def test_recomputed_hashes_cannot_hide_semantic_tampering(self):
        cases = [
            ("catalog.json", lambda d: d.update(instance_id="beta")),
            ("catalog.json", lambda d: d["instance"].update(java="other-java")),
            ("catalog.json", lambda d: d.update(backup_resolved_targets=["/other/backups"])),
            ("deployment.json", lambda d: d.update(default_instance="absent")),
            ("deployment.json", lambda d: d.update(schema_version=True)),
            ("deployment.json", lambda d: d["instances"]["beta"].update(directory="settings")),
            ("deployment.json", lambda d: d["instances"]["beta"].update(settings="settings/alpha.json")),
            ("deployment.json", lambda d: d["instances"]["beta"].update(profile="profiles/CON")),
            ("deployment.json", lambda d: d["timeouts"].update(ready=0)),
            ("deployment.json", lambda d: d["backup"].update(keep=True)),
            ("deployment.json", lambda d: d["entry"].update(java_target="0.0.0.0:25565")),
            ("recovery.json", lambda d: d.update(schema_version=2)),
            ("recovery.json", lambda d: d.update(scope="full-deployment")),
            ("recovery.json", lambda d: d["binding"].update(profile_descriptor="/other/profile.json")),
            ("recovery.json", lambda d: d["binding"].update(root_adapter=1)),
            ("recovery.json", lambda d: d["binding"].update(path_flavor="unknown")),
            ("recovery.json", lambda d: d["binding"].update(data_dir="/removed/../instances/alpha")),
            ("recovery.json", lambda d: d["inputs"][0].update(environment="OTHER_SECRET")),
            ("recovery.json", lambda d: d["inputs"][0].update(defaults_complete=0)),
            ("recovery.json", lambda d: d["external_assets"]["resource-packs"].update(status="captured")),
            ("settings.json", lambda d: d["values"].update(SECRET="env:not-valid")),
            ("settings.json", lambda d: d["values"].update(UNDECLARED="literal")),
            ("settings.json", lambda d: d["values"].update(PAPER_SERVER_PORT="25565")),
            ("settings.json", lambda d: d["resource_packs"]["default"].update(asset="historical.zip")),
            ("settings.json", lambda d: d["resource_packs"]["default"].update(sha1="")),
            ("settings.json", lambda d: d["resource_packs"]["default"].update(url="http://public.invalid/a.zip")),
            ("profile.json", lambda d: d.update(java_major=True)),
            ("profile.json", lambda d: d.update(engine="fabric")),
            ("profile.json", lambda d: d.update(minecraft_version="latest")),
            ("profile.json", lambda d: d["jvm_args"].append("-javaagent:evil.jar")),
            ("runtime.lock.json", lambda d: d["artifacts"][0].update(version="1.21")),
            ("runtime.lock.json", lambda d: d["artifacts"][0].update(path="../paper-server.jar")),
            ("runtime.lock.json", lambda d: d["artifacts"][0].update(source="file:///runtime.jar")),
            ("config.lock.json", lambda d: d.update(schema_version=2)),
            ("config.lock.json", lambda d: d["files"][0].update(sha256="0" * 64)),
            ("config.lock.json", lambda d: d["files"][0].update(**{"class": "instance"})),
            ("config.lock.json", lambda d: d["files"][0]["placeholders"][0].update(name="OTHER")),
            ("admission.json", lambda d: d.update(schema_version=1)),
            ("admission.json", lambda d: d.update(profile_sha256="0" * 64)),
            ("admission.json", lambda d: d.update(platforms=[])),
            ("admission.json", lambda d: d.update(readiness_adapter="unknown")),
            ("admission.json", lambda d: d["evidence"].pop("packs")),
            ("admission.json", lambda d: d["evidence"]["packs"].update(path="../outside.md")),
            ("admission.json", lambda d: d["evidence"]["packs"].update(path="settings/private.json")),
            ("admission.json", lambda d: d["evidence"]["packs"].update(path="instances/beta/private.json")),
            ("admission.json", lambda d: d["evidence"]["packs"].update(sha256="0" * 64)),
            ("tooling.json", lambda d: d.update(manifest_sha256="0" * 64)),
            ("tooling.json", lambda d: d.update(requirements_text="altered requirements")),
            ("tooling.json", lambda d: d.update(git_match="matched", git_revision=None)),
            ("tooling.json", lambda d: d["environment"].update(python_version="")),
        ]
        for index, (name, mutate) in enumerate(cases):
            with self.subTest(index=index, source=name):
                snapshot = self.fixture(str(index))
                document = self.document(snapshot, name)
                mutate(document)
                self.save(snapshot, name, document)
                self.rehash(snapshot, rebind_admission=name != "admission.json")
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)

    def test_exact_payload_and_directory_coverage(self):
        for change in ("template", "report", "extra-report", "empty-report", "extra-directory", "missing-source"):
            with self.subTest(change=change):
                snapshot = self.fixture(change)
                evidence = next((snapshot / "provenance/evidence").iterdir())
                if change == "template":
                    (snapshot / "provenance/config/server.properties").write_bytes(b"different")
                elif change == "report":
                    evidence.write_bytes(b"different report")
                elif change == "empty-report":
                    evidence.write_bytes(b"")
                elif change == "extra-report":
                    (evidence.parent / ("b" * 64 + ".md")).write_bytes(b"unreferenced")
                elif change == "extra-directory":
                    (snapshot / "provenance/unreferenced").mkdir()
                else:
                    (snapshot / "provenance/deployment.json").unlink()
                self.rehash(snapshot)
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)

    def test_tooling_inventory_binding_with_recomputed_internal_hash(self):
        for name in ("requirements.txt", "scripts/instance_backup.py", "scripts/bad~1.py", "outside.py"):
            with self.subTest(name=name):
                snapshot = self.fixture(name.replace("/", "-"))
                document = self.document(snapshot, "tooling.json")
                if name in document["files"]:
                    del document["files"][name]
                else:
                    document["files"][name] = "a" * 64
                document["files"] = dict(sorted(document["files"].items()))
                document["manifest_sha256"] = digest(json.dumps(
                    document["files"], sort_keys=True, separators=(",", ":")).encode())
                self.save(snapshot, "tooling.json", document)
                metadata = json.loads((snapshot / "snapshot.json").read_bytes())
                metadata["implementation_revision"] = "sha256:" + document["manifest_sha256"]
                (snapshot / "snapshot.json").write_bytes(encoded(metadata))
                self.rehash(snapshot)
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)

    def test_duplicate_json_and_current_layout_refuse(self):
        snapshot = self.fixture()
        path = snapshot / "provenance/settings.json"
        path.write_bytes(b'{"schema_version":1,"values":{},"values":{}}')
        self.rehash(snapshot)
        with self.assertRaises(history.LegacyBackupError):
            history.verify_snapshot(snapshot)
        metadata = json.loads((snapshot / "snapshot.json").read_bytes())
        metadata["layout_version"] = 6
        (snapshot / "snapshot.json").write_bytes(encoded(metadata))
        self.rehash(snapshot)
        with self.assertRaisesRegex(history.LegacyBackupError, "verify_backup.py"):
            history.verify_snapshot(snapshot)

    def test_root_adapter_keeps_exact_frozen_baseline(self):
        snapshot = self.fixture()
        profile = {"schema_version": 1, "engine": "paper", "minecraft_version": "26.2",
                   "java_major": 25, "jvm_args": ["-Xms2G", "-Xmx4G", "-XX:+UseG1GC",
                                                   "-Dpaper.disableStartupVersionCheck=true"]}
        (snapshot / "provenance/profile.json").write_bytes(json.dumps(
            profile, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode())
        runtime = self.document(snapshot, "runtime.lock.json")
        runtime["artifacts"][0]["sha256"] = "ef3dbc68b013deafdbbee3bebf1ba351671ebcda94a8f136809b7532d5ba2fe1"
        self.save(snapshot, "runtime.lock.json", runtime)
        deployment = self.document(snapshot, "deployment.json")
        selected = deployment["instances"].pop("alpha")
        selected.update(profile=".", directory="server")
        deployment["instances"]["legacy"] = selected
        self.save(snapshot, "deployment.json", deployment)
        mapping = self.document(snapshot, "catalog.json")
        mapping.update(instance_id="legacy", instance=selected)
        self.save(snapshot, "catalog.json", mapping)
        recovery = self.document(snapshot, "recovery.json")
        root = recovery["binding"]["repository"]
        recovery["binding"].update(root_adapter=True, profile_dir=root,
                                   profile_descriptor=None, data_dir=root + "/server",
                                   admission=root + "/profiles/legacy-root/admission.json")
        self.save(snapshot, "recovery.json", recovery)
        metadata = json.loads((snapshot / "snapshot.json").read_bytes())
        metadata["instance_id"] = "legacy"
        (snapshot / "snapshot.json").write_bytes(encoded(metadata))
        self.rehash(snapshot, rebind_admission=True)
        self.assertEqual("legacy", history.verify_snapshot(snapshot).instance_id)
        runtime["artifacts"][0]["sha256"] = "a" * 64
        self.save(snapshot, "runtime.lock.json", runtime)
        self.rehash(snapshot, rebind_admission=True)
        with self.assertRaises(history.LegacyBackupError):
            history.verify_snapshot(snapshot)

    def test_report_limits_and_private_diagnostics(self):
        snapshot = self.fixture()
        report = next((snapshot / "provenance/evidence").iterdir())
        content = b"x" * (8 * 1024 * 1024 + 1)
        report.unlink()
        (report.parent / (digest(content) + ".md")).write_bytes(content)
        admission = self.document(snapshot, "admission.json")
        for item in admission["evidence"].values():
            item["sha256"] = digest(content)
        self.save(snapshot, "admission.json", admission)
        self.rehash(snapshot)
        with self.assertRaises(history.LegacyBackupError):
            history.verify_snapshot(snapshot)
        private = self.fixture("private")
        profile = self.document(private, "profile.json")
        secret = "sensitive-archived-value-must-not-print"
        profile["jvm_args"].append(secret)
        self.save(private, "profile.json", profile)
        self.rehash(private, rebind_admission=True)
        result = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts/legacy_backup.py"),
                                 str(private), "--json"], capture_output=True, text=True, timeout=20)
        self.assertEqual(1, result.returncode)
        self.assertNotIn(secret, result.stderr + result.stdout)

    def test_envelope_identity_completion_and_tooling_revision(self):
        for field, value in (("deployment_id", "88d4bd9e-bb81-4904-865b-1c255cb26a28"),
                             ("instance_id", "beta"), ("implementation_revision", "wrong"),
                             ("created_at", "20261128-101530-000000")):
            with self.subTest(field=field):
                snapshot = self.fixture(field)
                metadata = json.loads((snapshot / "snapshot.json").read_bytes())
                metadata[field] = value
                (snapshot / "snapshot.json").write_bytes(encoded(metadata))
                self.rehash(snapshot)
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)
        snapshot = self.fixture("marker")
        (snapshot / "COMPLETE").write_bytes(b"not empty")
        with self.assertRaisesRegex(history.LegacyBackupError, "empty"):
            history.verify_snapshot(snapshot)

    def test_standalone_no_source_access_or_mutation(self):
        snapshot = self.fixture(windows=True)
        standalone = self.root / "standalone.py"
        standalone.write_bytes((ROOT / "scripts/legacy_backup.py").read_bytes())
        before = {path.relative_to(snapshot).as_posix(): (path.stat().st_mtime_ns, path.read_bytes())
                  for path in snapshot.rglob("*") if path.is_file()}
        result = subprocess.run([sys.executable, "-I", "-B", str(standalone), str(snapshot), "--json"],
                                cwd=self.root, capture_output=True, text=True, timeout=20)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("layout4", json.loads(result.stdout)["format"])
        original_open = os.open

        def readonly_open(path, flags, *args, **kwargs):
            self.assertTrue(Path(path).is_relative_to(snapshot))
            self.assertFalse(flags & (os.O_CREAT | os.O_RDWR | os.O_WRONLY | os.O_TRUNC | os.O_APPEND))
            return original_open(path, flags, *args, **kwargs)

        with patch.dict(os.environ, {}, clear=True), patch.object(os, "open", side_effect=readonly_open), \
                patch.object(Path, "write_bytes", side_effect=AssertionError("no writes")), \
                patch.object(Path, "write_text", side_effect=AssertionError("no writes")), \
                patch.object(Path, "mkdir", side_effect=AssertionError("no lock directories")), \
                patch.object(os, "chmod", side_effect=AssertionError("no permissions changes")):
            history.verify_snapshot(snapshot)
        after = {path.relative_to(snapshot).as_posix(): (path.stat().st_mtime_ns, path.read_bytes())
                 for path in snapshot.rglob("*") if path.is_file()}
        self.assertEqual(before, after)
        tree = ast.parse(standalone.read_text())
        imports = {alias.name.split(".")[0] for node in ast.walk(tree)
                   if isinstance(node, ast.Import) for alias in node.names}
        imports.update(node.module.split(".")[0] for node in ast.walk(tree)
                       if isinstance(node, ast.ImportFrom) and node.module)
        self.assertLessEqual(imports, sys.stdlib_module_names)


if __name__ == "__main__":
    unittest.main()
