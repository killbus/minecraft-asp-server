"""Historical fixtures stay independent of current deployment/snapshot code."""

import ast
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests import scratch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import legacy_backup as history


DEPLOYMENT = "48d4bd9e-bb81-4904-865b-1c255cb26a28"
OTHER_DEPLOYMENT = "88d4bd9e-bb81-4904-865b-1c255cb26a28"
SOURCES = ("profile.json", "admission.json", "runtime.lock.json", "config.lock.json",
           "settings.json", "catalog.json")


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


class LegacyBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("legacy-history-"))

    def write(self, path, payload):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        return path

    def flat(self, name="flat"):
        snapshot = self.root / name
        payloads = {
            "world/level.dat": b"historical native save",
            "world/playerdata/player with spaces.dat": b"historical player",
            "settings/minecraft-server.json": b'{"values":{"TOKEN":"env:ABSENT_SECRET"}}',
        }
        manifest = "# Paper backup 20261128-101530\n"
        for relative, content in sorted(payloads.items()):
            self.write(snapshot / relative, content)
            manifest += f"{digest(content)}  ./{relative}\n"
        self.write(snapshot / "MANIFEST.txt", manifest.encode())
        self.write(snapshot / "COMPLETE", b"")
        (snapshot / "empty-native-directory").mkdir()
        return snapshot

    def layout2(self, name="layout2", *, generation="generation-a"):
        snapshot = self.root / name
        self.write(snapshot / "data/world/level.dat", b"old world")
        # Captured paths are evidence only, even when another OS's disks no
        # longer exist. The verifier must never reinterpret current settings.
        for source in SOURCES:
            self.write(snapshot / "provenance" / source, ("opaque historical " + source).encode())
        settings = {"schema_version": 1, "values": {"SECRET": "env:ABSENT_SECRET"},
                    "backup": {"targets": ["Z:/unmounted/history", "/removed/old/disk"]}}
        self.write(snapshot / "provenance/settings.json", json.dumps(settings).encode())
        catalog = {"schema_version": 1, "deployment_id": DEPLOYMENT, "instance_id": "alpha",
                   "instance": {"directory": "Z:/unmounted/server", "profile": "C:/old/profile",
                                "settings": "/removed/old/settings.json", "java": "old-java"}}
        self.write(snapshot / "provenance/catalog.json", json.dumps(catalog).encode())
        self.write(snapshot / "provenance/config/server.properties", b"old={{SETTING}}")
        sources = {path.relative_to(snapshot / "provenance").as_posix(): digest(path.read_bytes())
                   for path in (snapshot / "provenance").rglob("*") if path.is_file()}
        metadata = {"layout_version": 2, "deployment_id": DEPLOYMENT, "instance_id": "alpha",
                    "effective_save": "world", "generation": generation,
                    "provenance_source": "offline-observed" if generation is None else "generation",
                    "implementation_revision": "historical-revision", "created_at": "20261128-101530-123456",
                    "argv": ["C:/old/java.exe", "-jar", "paper-server.jar"], "source_sha256": sources}
        self.write(snapshot / "snapshot.json", json.dumps(metadata).encode())
        self.write(snapshot / "COMPLETE", b"")
        self.rehash(snapshot)
        return snapshot

    def rehash(self, snapshot):
        entries = {}
        for path in snapshot.rglob("*"):
            if path.is_file() and path.name not in {"COMPLETE", "manifest.sha256"}:
                entries[path.relative_to(snapshot).as_posix()] = digest(path.read_bytes())
        self.write(snapshot / "manifest.sha256", "".join(
            f"{value}  {name}\n" for name, value in sorted(entries.items())).encode())

    def layout3(self, name="layout3", *, generation="generation-a", windows=False):
        snapshot = self.layout2(f"{name}/20261128-101530-123456", generation=generation)
        mapping = {"schema_version": 2, "deployment_id": DEPLOYMENT, "instance_id": "alpha",
                   "instance": {"profile": "profiles/alpha", "directory": "instances/alpha",
                                "settings": "settings/alpha.json", "java": "java"},
                   "entry": {"java_target": "127.0.0.1:25565", "signalling_target": "127.0.0.1:19132",
                             "media_target": "127.0.0.1:19132", "geyser_advertise_address": "host:19132"},
                   "backup": {"targets": ["backups"], "keep": 5, "require_all": False,
                              "cold_start": {"enabled": True, "min_interval_minutes": 60}},
                   "backup_resolved_targets": ["Z:/unmounted/backups" if windows else "/unmounted/backups"]}
        self.write(snapshot / "provenance/catalog.json", json.dumps(mapping).encode())
        # These were valid captured source bytes, even though new operational
        # settings/admission readers would reject them. Reports were not copied.
        self.write(snapshot / "provenance/settings.json", b'{"schema_version":1,"values":{"PAPER_SERVER_PORT":"25565","TOKEN":"env:MISSING"}}')
        self.write(snapshot / "provenance/admission.json", b'{"schema_version":1,"evidence":{"build":"missing/old-report.md"}}')
        self.rehash_sources(snapshot)
        self.rewrite_metadata(snapshot, layout_version=3)
        return snapshot

    def rehash_sources(self, snapshot):
        sources = {path.relative_to(snapshot / "provenance").as_posix(): digest(path.read_bytes())
                   for path in (snapshot / "provenance").rglob("*") if path.is_file()}
        self.rewrite_metadata(snapshot, source_sha256=sources)

    def rewrite_metadata(self, snapshot, **changes):
        path = snapshot / "snapshot.json"
        metadata = json.loads(path.read_bytes())
        metadata.update(changes)
        path.write_text(json.dumps(metadata), encoding="utf-8")
        self.rehash(snapshot)

    def inventory(self, path):
        return {item.relative_to(path).as_posix(): (
            item.stat().st_mode, item.stat().st_mtime_ns,
            item.read_bytes() if item.is_file() else None)
            for item in path.rglob("*")}

    def test_flat_validates_spaces_settings_and_reports_missing_identity(self):
        report = history.verify_snapshot(self.flat())
        self.assertEqual("flat", report.format)
        self.assertEqual(3, report.files_verified)
        self.assertEqual("20261128-101530", report.created_at)
        self.assertIsNone(report.deployment_id)
        self.assertTrue(any("Exact file coverage" in note for note in report.notes))
        self.assertTrue(any("No deployment/instance identity" in note for note in report.notes))

    def test_historical_native_script_with_executable_extension_verifies(self):
        snapshot = self.layout3()
        self.write(snapshot / "data/world/script.cmd", b"echo historical native script\r\n")
        self.rehash(snapshot)
        self.assertEqual("layout3", history.verify_snapshot(snapshot).format)

    def test_layout2_refuses_unexpected_empty_envelope_directory(self):
        snapshot = self.layout2()
        unexpected = snapshot / "unlisted-empty-directory"
        unexpected.mkdir()
        before = self.inventory(snapshot)
        with self.assertRaises(history.LegacyBackupError):
            history.verify_snapshot(snapshot)
        self.assertEqual(before, self.inventory(snapshot))

    def test_flat_accepts_documented_header_suffix_and_crlf(self):
        snapshot = self.flat()
        manifest = snapshot / "MANIFEST.txt"
        content = manifest.read_text().replace(
            "# Paper backup 20261128-101530\n",
            "# Paper backup 20261128-101530 (files excluding MANIFEST.txt/COMPLETE)\n")
        manifest.write_bytes(content.replace("\n", "\r\n").encode())
        self.assertEqual("flat", history.verify_snapshot(snapshot).format)

    def test_layout2_generations_and_offline_observation_preserve_identity(self):
        for index, generation in enumerate(("generation-a", None)):
            with self.subTest(generation=generation):
                snapshot = self.layout2(str(index), generation=generation)
                report = history.verify_snapshot(snapshot, deployment_id=DEPLOYMENT, instance_id="alpha")
                self.assertEqual("layout2", report.format)
                self.assertEqual(9, report.files_verified)
                self.assertEqual(DEPLOYMENT, report.deployment_id)
                self.assertEqual("alpha", report.instance_id)
                self.assertEqual("offline-observed" if generation is None else "generation",
                                 report.provenance_source)

    def test_identity_expectations_fail_for_flat_and_mismatched_layout2(self):
        for snapshot, options, message in (
                (self.flat(), {"deployment_id": DEPLOYMENT}, "no deployment"),
                (self.layout2(), {"deployment_id": OTHER_DEPLOYMENT}, "identity mismatch"),
                (self.root / "layout2", {"instance_id": "beta"}, "identity mismatch"),
                (self.root / "layout2", {"deployment_id": "invalid"}, "canonical UUID"),
                (self.root / "layout2", {"instance_id": "../alpha"}, "safe lowercase")):
            with self.subTest(options=options), self.assertRaisesRegex(history.LegacyBackupError, message):
                history.verify_snapshot(snapshot, **options)

    def test_corrupt_payload_and_missing_complete_refuse_both_formats(self):
        for factory, payload in ((self.flat, "world/level.dat"), (self.layout2, "data/world/level.dat")):
            with self.subTest(factory=factory.__name__):
                snapshot = factory()
                original = (snapshot / payload).read_bytes()
                (snapshot / payload).write_bytes(b"corruption")
                with self.assertRaisesRegex(history.LegacyBackupError, "checksum mismatch"):
                    history.verify_snapshot(snapshot)
                (snapshot / payload).write_bytes(original)
                (snapshot / "COMPLETE").unlink()
                with self.assertRaisesRegex(history.LegacyBackupError, "COMPLETE"):
                    history.verify_snapshot(snapshot)

    def test_exact_manifest_coverage_rejects_missing_and_extra_payload(self):
        for factory, payload in ((self.flat, "world/level.dat"), (self.layout2, "data/world/level.dat")):
            snapshot = factory()
            extra = self.write(snapshot / "unexpected.dat", b"not in manifest")
            with self.subTest(factory=factory.__name__, change="extra"):
                with self.assertRaisesRegex(history.LegacyBackupError, "exact payload"):
                    history.verify_snapshot(snapshot)
            extra.unlink()
            (snapshot / payload).unlink()
            with self.subTest(factory=factory.__name__, change="missing"):
                with self.assertRaisesRegex(history.LegacyBackupError, "exact payload"):
                    history.verify_snapshot(snapshot)

    def test_flat_malformed_duplicate_and_escaping_manifest_refuse(self):
        snapshot = self.flat()
        manifest = snapshot / "MANIFEST.txt"
        original = manifest.read_text()
        invalid_lines = [
            "not a checksum", f"{digest(b'x')} *./world/level.dat", "",
            f"{digest(b'x')}  ./../escape", f"{digest(b'x')}  /absolute",
            f"{digest(b'x')}  ./C:/absolute", f"{digest(b'x')}  .//network/path",
            f"{digest(b'x')}  ./world\\level.dat", f"{digest(b'x')}  ./world/./level.dat",
            f"{digest(b'x')}  ./world/trailing.", f"{digest(b'x')}  ./world/NUL.txt",
            f"{digest(b'x')}  ./world/control\x01.dat", f"{digest(b'x')}  ./COMPLETE",
            original.splitlines()[1], original.splitlines()[1].upper(),
        ]
        for line in invalid_lines:
            with self.subTest(line=line):
                manifest.write_text(original + line + "\n", encoding="utf-8")
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)
        manifest.write_text(original.replace("# Paper backup", "# unknown producer"), encoding="utf-8")
        with self.assertRaisesRegex(history.LegacyBackupError, "header"):
            history.verify_snapshot(snapshot)

    def test_layout2_exact_envelope_and_metadata_types_refuse(self):
        cases = [
            ({"layout_version": 5}, "unsupported"), ({"layout_version": True}, "unsupported"),
            ({"extra": 1}, "fields"), ({"created_at": "bad"}, "values"),
            ({"argv": []}, "values"), ({"argv": ["java\x00"]}, "values"),
            ({"effective_save": None}, "values"), ({"implementation_revision": ""}, "values"),
            ({"generation": " "}, "generation"), ({"generation": None}, "observation"),
            ({"deployment_id": DEPLOYMENT.upper()}, "UUID"), ({"instance_id": "nul"}, "identifier"),
        ]
        for index, (changes, message) in enumerate(cases):
            with self.subTest(changes=changes):
                snapshot = self.layout2(str(index))
                self.rewrite_metadata(snapshot, **changes)
                with self.assertRaisesRegex(history.LegacyBackupError, message):
                    history.verify_snapshot(snapshot)

    def test_layout2_missing_required_fields_and_duplicate_json_refuse(self):
        snapshot = self.layout2()
        metadata = snapshot / "snapshot.json"
        original = metadata.read_text()
        delimited = original.replace('"layout_version": 2', '"layout_version": 2, "layout_version": 2')
        metadata.write_text(delimited, encoding="utf-8")
        with self.assertRaisesRegex(history.LegacyBackupError, "duplicate JSON"):
            history.verify_snapshot(snapshot)
        value = json.loads(original)
        value.pop("argv")
        metadata.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaisesRegex(history.LegacyBackupError, "fields"):
            history.verify_snapshot(snapshot)

    def test_layout2_requires_complete_source_hash_coverage(self):
        cases = ("missing", "bad-digest", "unknown-source", "unlisted-source")
        for case in cases:
            with self.subTest(case=case):
                snapshot = self.layout2(case)
                sources = json.loads((snapshot / "snapshot.json").read_bytes())["source_sha256"]
                if case == "missing":
                    sources.pop("admission.json")
                elif case == "bad-digest":
                    sources["settings.json"] = "0" * 64
                else:
                    name = "other.json" if case == "unknown-source" else "config/extra.yml"
                    self.write(snapshot / "provenance" / name, b"extra")
                    if case == "unknown-source":
                        sources[name] = digest(b"extra")
                self.rewrite_metadata(snapshot, source_sha256=sources)
                with self.assertRaisesRegex(history.LegacyBackupError, "provenance"):
                    history.verify_snapshot(snapshot)

    def test_layout2_manifest_rejects_duplicates_traversal_and_envelope_entries(self):
        snapshot = self.layout2()
        manifest = snapshot / "manifest.sha256"
        original = manifest.read_text()
        for line in (original.splitlines()[0], f"{digest(b'x')}  data/../outside",
                     f"{digest(b'x')}  COMPLETE", f"{digest(b'x')}  ./data/world/level.dat"):
            with self.subTest(line=line):
                manifest.write_text(original + line + "\n", encoding="utf-8")
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)

    def test_conflicting_unknown_and_incomplete_formats_refuse(self):
        snapshot = self.flat()
        self.write(snapshot / "snapshot.json", b'{"layout_version":2}')
        with self.assertRaisesRegex(history.LegacyBackupError, "conflicting"):
            history.verify_snapshot(snapshot)
        unknown = self.root / "unknown"
        self.write(unknown / "COMPLETE", b"")
        with self.assertRaisesRegex(history.LegacyBackupError, "unsupported"):
            history.verify_snapshot(unknown)
        incomplete = self.layout2()
        (incomplete / "manifest.sha256").unlink()
        with self.assertRaisesRegex(history.LegacyBackupError, "manifest.sha256 is missing"):
            history.verify_snapshot(incomplete)

    def test_paths_and_hardlinks_refuse_before_payload_open(self):
        snapshot = self.flat()
        with self.assertRaisesRegex(history.LegacyBackupError, "parent traversal"):
            history.verify_snapshot(snapshot / ".." / snapshot.name)
        source = snapshot / "world/level.dat"
        try:
            os.link(source, self.root / "hardlinked-world.dat")
        except OSError as error:
            self.skipTest(f"hardlinks unavailable: {error}")
        with patch.object(history, "_blocks", side_effect=AssertionError("must inspect before open")):
            with self.assertRaisesRegex(history.LegacyBackupError, "hardlinked"):
                history.verify_snapshot(snapshot)

    def test_symlink_snapshot_ancestor_payload_and_marker_refuse(self):
        snapshot = self.flat()
        alias = self.root / "snapshot-link"
        try:
            alias.symlink_to(snapshot, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"symlinks unavailable: {error}")
        with self.assertRaisesRegex(history.LegacyBackupError, "links and junctions"):
            history.verify_snapshot(alias)
        ancestor = self.root / "ancestor-link"
        ancestor.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(history.LegacyBackupError, "links and junctions"):
            history.verify_snapshot(ancestor / snapshot.name)
        link = snapshot / "linked-save"
        link.symlink_to(snapshot / "world", target_is_directory=True)
        with self.assertRaisesRegex(history.LegacyBackupError, "links and junctions"):
            history.verify_snapshot(snapshot)
        link.unlink()
        (snapshot / "COMPLETE").unlink()
        (snapshot / "COMPLETE").symlink_to(snapshot / "world/level.dat")
        with self.assertRaisesRegex(history.LegacyBackupError, "links and junctions"):
            history.verify_snapshot(snapshot)

    def test_reparse_attributes_and_special_file_types_refuse(self):
        reparse = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
        with self.assertRaisesRegex(history.LegacyBackupError, "links and junctions"):
            history._check_kind(self.root / "junction", reparse, directory=True)
        if not hasattr(os, "mkfifo"):
            return
        snapshot = self.flat()
        os.mkfifo(snapshot / "blocking-fifo")
        with patch.object(history, "_blocks", side_effect=AssertionError("must inspect before open")):
            with self.assertRaisesRegex(history.LegacyBackupError, "special file"):
                history.verify_snapshot(snapshot)

    @unittest.skipIf(os.name == "nt", "case-sensitive filesystem coverage")
    def test_case_aliased_directories_and_files_refuse(self):
        snapshot = self.flat()
        (snapshot / "WORLD").mkdir()
        with self.assertRaisesRegex(history.LegacyBackupError, "aliased snapshot"):
            history.verify_snapshot(snapshot)

    def test_changed_tree_refuses_without_locking(self):
        snapshot = self.flat()
        original_digest = history._digest
        changed = False

        def change_once(path):
            nonlocal changed
            result = original_digest(path)
            if not changed:
                changed = True
                self.write(snapshot / "unexpected.dat", b"new file after initial inventory")
            return result

        with patch.object(history, "_digest", side_effect=change_once):
            with self.assertRaisesRegex(history.LegacyBackupError, "tree changed"):
                history.verify_snapshot(snapshot)

    def test_read_only_host_independent_and_does_not_resolve_credentials(self):
        snapshots = (self.flat(), self.layout2(), self.layout3(windows=True))
        before = self.inventory(self.root)
        real_open = os.open

        def read_only_open(path, flags, *args, **kwargs):
            forbidden = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
            self.assertFalse(flags & forbidden, "verifier attempted a write/open for mutation")
            return real_open(path, flags, *args, **kwargs)

        with patch.dict(os.environ, {}, clear=True), patch.object(os, "open", side_effect=read_only_open), \
                patch.object(Path, "write_bytes", side_effect=AssertionError("no writes")), \
                patch.object(Path, "write_text", side_effect=AssertionError("no writes")), \
                patch.object(Path, "mkdir", side_effect=AssertionError("no directories/locks")), \
                patch.object(os, "chmod", side_effect=AssertionError("no permission changes")):
            for snapshot in snapshots:
                history.verify_snapshot(snapshot)
        self.assertEqual(before, self.inventory(self.root))

    def test_cli_reports_json_and_refusal_without_mutation(self):
        snapshot = self.layout2()
        before = self.inventory(self.root)
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(0, history.main([str(snapshot), "--json", "--instance-id", "alpha"]))
        self.assertEqual("layout2", json.loads(output.getvalue())["format"])
        error = io.StringIO()
        with redirect_stderr(error):
            self.assertEqual(1, history.main([str(snapshot), "--instance-id", "beta"]))
        self.assertIn("identity mismatch", error.getvalue())
        self.assertEqual(before, self.inventory(self.root))

    def test_script_runs_standalone_without_core_imports(self):
        standalone = self.root / "standalone" / "legacy_backup.py"
        self.write(standalone, (ROOT / "scripts/legacy_backup.py").read_bytes())
        snapshot = self.layout3()
        result = subprocess.run([sys.executable, "-I", "-B", str(standalone), str(snapshot), "--json"],
                                cwd=self.root, capture_output=True, text=True, timeout=20)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("layout3", json.loads(result.stdout)["format"])
        self.assertEqual([standalone], list(standalone.parent.iterdir()))
        syntax = ast.parse(standalone.read_text(encoding="utf-8"))
        imports = {alias.name.split(".")[0] for node in ast.walk(syntax)
                   if isinstance(node, ast.Import) for alias in node.names}
        imports.update(node.module.split(".")[0] for node in ast.walk(syntax)
                       if isinstance(node, ast.ImportFrom) and node.module)
        self.assertLessEqual(imports, sys.stdlib_module_names)
        for path in (ROOT / "scripts").rglob("*.py"):
            if path.name == "legacy_backup.py":
                continue
            core = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(core):
                if isinstance(node, ast.Import):
                    self.assertFalse(any("legacy_backup" in name.name for name in node.names), str(path))
                elif isinstance(node, ast.ImportFrom):
                    self.assertNotIn("legacy_backup", node.module or "", str(path))

    def test_layout3_historical_policy_and_retired_sources_verify(self):
        for index, (generation, windows) in enumerate(((None, False), ("old-generation", True))):
            snapshot = self.layout3(str(index), generation=generation, windows=windows)
            report = history.verify_snapshot(snapshot, deployment_id=DEPLOYMENT, instance_id="alpha")
            self.assertEqual("layout3", report.format)
            self.assertTrue(any("no current retention/freshness credit" in note for note in report.notes))
            self.assertFalse((snapshot / "provenance/evidence").exists())

    def test_layout3_requires_empty_complete_and_timestamp_binding(self):
        snapshot = self.layout3()
        (snapshot / "COMPLETE").write_bytes(b"not historical layout3 completion")
        with self.assertRaisesRegex(history.LegacyBackupError, "empty"):
            history.verify_snapshot(snapshot)
        (snapshot / "COMPLETE").write_bytes(b"")
        self.rewrite_metadata(snapshot, created_at="20261128-101530-000000")
        with self.assertRaisesRegex(history.LegacyBackupError, "timestamp"):
            history.verify_snapshot(snapshot)
        # Older envelopes deliberately had neither of these requirements.
        older = self.layout2()
        (older / "COMPLETE").write_bytes(b"historical marker")
        self.assertEqual("layout2", history.verify_snapshot(older).format)

    def test_layout3_refuses_nil_identity_and_current_layout5(self):
        snapshot = self.layout3()
        self.rewrite_metadata(snapshot, deployment_id="00000000-0000-0000-0000-000000000000")
        with self.assertRaisesRegex(history.LegacyBackupError, "nonzero UUID"):
            history.verify_snapshot(snapshot)
        self.rewrite_metadata(snapshot, deployment_id=DEPLOYMENT, layout_version=5)
        with self.assertRaisesRegex(history.LegacyBackupError, "verify_backup.py"):
            history.verify_snapshot(snapshot)

    def test_layout3_rehashed_catalog_semantic_corruption_refuses(self):
        mutations = {
            "identity": lambda m: m.update(instance_id="beta"),
            "version": lambda m: m.update(schema_version=True),
            "extra": lambda m: m.update(control_dir="outside"),
            "missing": lambda m: m.pop("backup"),
            "instance": lambda m: m["instance"].update(java=None),
            "entry": lambda m: m["entry"].update(other="value"),
            "keep": lambda m: m["backup"].update(keep=True),
            "require": lambda m: m["backup"].update(require_all=1),
            "cold": lambda m: m["backup"]["cold_start"].update(min_interval_minutes=-1),
            "template": lambda m: m["backup"].update(targets=["${BACKUP}"]),
            "relative": lambda m: m.update(backup_resolved_targets=["relative"]),
            "traversal": lambda m: m.update(backup_resolved_targets=["/old/../backups"]),
            "unc": lambda m: m.update(backup_resolved_targets=["//host/share/backups"]),
            "device": lambda m: m.update(backup_resolved_targets=["Z:/NUL/backups"]),
            "alias": lambda m: m.update(backup_resolved_targets=["Z:/SHORT~1/backups"]),
            "count": lambda m: m.update(backup_resolved_targets=[]),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                snapshot = self.layout3(name)
                path = snapshot / "provenance/catalog.json"
                mapping = json.loads(path.read_bytes())
                mutate(mapping)
                path.write_bytes(json.dumps(mapping).encode())
                self.rehash_sources(snapshot)
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)

    def test_layout3_optional_entry_and_archived_base_overlap(self):
        snapshot = self.layout3()
        path = snapshot / "provenance/catalog.json"
        mapping = json.loads(path.read_bytes())
        mapping.pop("entry")
        path.write_bytes(json.dumps(mapping).encode())
        self.rehash_sources(snapshot)
        self.assertEqual("layout3", history.verify_snapshot(snapshot).format)
        mapping["backup"]["targets"].append("mirror")
        mapping["backup_resolved_targets"].append("/unmounted/backups/child")
        path.write_bytes(json.dumps(mapping).encode())
        self.rehash_sources(snapshot)
        with self.assertRaisesRegex(history.LegacyBackupError, "overlap"):
            history.verify_snapshot(snapshot)

    def test_layout3_inherits_corruption_exact_sources_and_unsafe_tree_checks(self):
        for name in ("corrupt", "extra", "missing-source", "hardlink"):
            with self.subTest(name=name):
                snapshot = self.layout3(name)
                if name == "corrupt":
                    (snapshot / "data/world/level.dat").write_bytes(b"corrupt")
                elif name == "extra":
                    self.write(snapshot / "provenance/config/extra.yml", b"unlisted")
                    self.rehash(snapshot)
                elif name == "missing-source":
                    sources = json.loads((snapshot / "snapshot.json").read_bytes())["source_sha256"]
                    sources.pop("admission.json")
                    self.rewrite_metadata(snapshot, source_sha256=sources)
                else:
                    try:
                        os.link(snapshot / "data/world/level.dat", self.root / "hardlink.dat")
                    except OSError as error:
                        self.skipTest(f"hardlinks unavailable: {error}")
                with self.assertRaises(history.LegacyBackupError):
                    history.verify_snapshot(snapshot)

    def test_snapshot_file_replacement_during_read_refuses(self):
        snapshot = self.layout3()
        path = snapshot / "data/world/level.dat"
        original_open = os.open
        swapped = False

        def swap_before_open(target, flags, *args, **kwargs):
            nonlocal swapped
            if Path(target) == path and not swapped:
                swapped = True
                replacement = self.root / "replacement.dat"
                replacement.write_bytes(path.read_bytes())
                os.replace(replacement, path)
            return original_open(target, flags, *args, **kwargs)

        with patch.object(os, "open", side_effect=swap_before_open):
            with self.assertRaisesRegex(history.LegacyBackupError, "changed before reading"):
                history.verify_snapshot(snapshot)

    @unittest.skipUnless(os.name == "nt", "Windows junction coverage")
    def test_windows_junction_refuses_with_real_file_metadata(self):
        snapshot = self.layout3()
        junction = snapshot / "data/junction"
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(snapshot / "data/world")],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(0, result.returncode, result.stderr)
        try:
            with self.assertRaisesRegex(history.LegacyBackupError, "links and junctions"):
                history.verify_snapshot(snapshot)
        finally:
            junction.rmdir()  # Remove only the junction, never its target tree.


if __name__ == "__main__":
    unittest.main()
