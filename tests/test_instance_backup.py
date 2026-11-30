"""Duplicacy snapshot orchestration and read-only storage verification contracts."""

from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from tests import scratch
from tests.test_instance_context import backup_document, fixture, fixture_plan
import backup_policy
import instance_backup as backup
import instance_context as contexts
from verify_runtime import VerificationError


class InstanceBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("instance-backup-"))
        fixture(self.root, render_native=False)
        self.context = self.prepare_fixture()
        self.base = self.root / "backups/duplicacy"

    def prepare_fixture(self):
        selected = contexts.load_deployment(self.root).select(for_start=False)
        for _, _, destination, payload in fixture_plan(selected):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        return contexts.load_deployment(self.root).select()

    def run_calls(self, side_effects=None):
        calls = []
        original = backup._run
        def runner(binary, arguments, *, cwd, environment):
            calls.append(arguments)
            if side_effects:
                effect = side_effects(arguments)
                if effect is not None:
                    raise effect
            return original(binary, arguments, cwd=cwd, environment=environment)
        return runner, calls

    def test_resolve_duplicacy_binary_prefers_policy(self):
        binary = self.root / "duplicacy.exe"
        binary.write_bytes(b"binary")
        if os.name != "nt":
            os.chmod(binary, 0o700)
        self.assertEqual(str(self.root / "duplicacy.exe"), backup.resolve_duplicacy_binary(
            self.context.backup_policy, str(self.root / "duplicacy.exe")))
        self.assertEqual(str(self.root / "duplicacy.exe"), backup.resolve_duplicacy_binary(
            self.context.backup_policy, str(self.root / "duplicacy.exe")))
        with patch.object(backup.shutil, "which", return_value=None), self.assertRaisesRegex(
                VerificationError, "duplicacy CLI not found"):
            backup.resolve_duplicacy_binary()

    def test_filters_preferences_and_externalized_repository(self):
        def runner(binary, arguments, *, cwd, environment):
            if arguments[:2] == ["list", "-id"]:
                return ""
            if arguments[:2] == ["backup", "-storage"]:
                return "Backup for main at revision 7 completed"
            if arguments[0] == "prune":
                self.assertEqual(arguments[-2:], ["-keep", "1:7"])
                return ""
            if arguments[0] == "init":
                self.assertNotIn(".duplicacy", str(backup.Path(arguments[arguments.index("-repository") + 1])))
            return ""
        with patch.object(backup, "_run", side_effect=runner), \
                patch.object(backup, "_write_filters") as write_filters, \
                patch.object(backup, "_write_preferences") as write_preferences:
            result = backup.create_snapshot(self.context, operation="manual")
        self.assertTrue(result.success)
        self.assertEqual((f"{self.base}#legacy@r7",), result.paths)
        self.assertEqual(7, result.revision)
        self.assertTrue(write_filters.called)
        self.assertFalse(write_preferences.called)

    def test_cold_freshness_uses_utc_metadata_and_manual_ignores_interval(self):
        now = backup.datetime.now(backup.timezone.utc).timestamp() - 10
        def runner(binary, arguments, *, cwd, environment):
            if arguments[:2] == ["list", "-id"]:
                return "Snapshot legacy revision 3 created at 2026-01-01 00:00\n"
            if arguments[0] == "cat":
                return 'Repository set to x\nStorage set to y\n{"end_time": %d}\n' % int(now)
            return ""
        runner_no_freshness = runner
        def manual_runner(binary, arguments, *, cwd, environment):
            if arguments[:2] == ["list", "-id"]:
                return ""
            if arguments[:2] == ["backup", "-storage"]:
                return "Backup for legacy at revision 4 completed"
            return runner_no_freshness(binary, arguments, cwd=cwd, environment=environment)
        with patch.object(backup, "_run", side_effect=runner), \
                patch.object(backup, "_write_filters"), \
                patch.object(backup, "_write_preferences"):
            cold = backup.create_snapshot(self.context, operation="cold")
        self.assertTrue(cold.skipped)
        self.assertEqual(3, cold.revision)
        with patch.object(backup, "_run", side_effect=manual_runner), \
                patch.object(backup, "_write_filters"), \
                patch.object(backup, "_write_preferences"):
            manual = backup.create_snapshot(self.context, operation="manual")
        self.assertTrue(manual.success)
        self.assertEqual(4, manual.revision)

    def test_mirror_copy_prunes_and_honors_require_all(self):
        mirror = self.root / "backups/mirror"
        self.context = replace(self.context, backup_bases=(str(self.base), str(mirror)),
                               backup_targets=(str(self.base), str(mirror)))
        def runner(binary, arguments, *, cwd, environment):
            if arguments[:2] == ["list", "-id"]:
                return ""
            if arguments[0] == "backup":
                return "Backup for main at revision 9 completed"
            if arguments[0] == "add":
                self.assertIn("-bit-identical", arguments)
            if arguments[0] == "copy":
                self.assertEqual(["-from", "default", "-to", "mirror_1"], arguments[1:5])
            if arguments[0] == "prune" and "-storage" in arguments and arguments[arguments.index("-storage") + 1] == "mirror_1":
                raise OSError("mirror failed")
            return ""
        with patch.object(backup, "_run", side_effect=runner):
            optional = backup.create_snapshot(self.context)
        self.assertTrue(optional.success)
        self.assertEqual(1, len(optional.failures))
        self.assertEqual((f"{self.base}#legacy@r9",), optional.paths)
        required = replace(self.context, backup_policy=replace(self.context.backup_policy, require_all=True))
        with patch.object(backup, "_run", side_effect=runner):
            fatal = backup.create_snapshot(required)
        self.assertFalse(fatal.success)

    def test_source_safety_rejects_links_and_special_files_before_backup(self):
        source = self.context.data_dir / "world/level.dat"
        hardlink = self.context.data_dir / "world/level-alias.dat"
        os.link(source, hardlink)
        with patch.object(backup, "_run") as run:
            result = backup.create_snapshot(self.context)
        run.assert_not_called()
        self.assertFalse(result.success)
        self.assertIn("regular file without links", result.failures[0].message)
        hardlink.unlink()

        target = self.context.data_dir / "outside"
        target.write_bytes(b"outside")
        source.unlink()
        try:
            source.symlink_to(target, target_is_directory=False)
        except OSError:
            return
        with patch.object(backup, "_run") as run:
            sym_result = backup.create_snapshot(self.context)
        run.assert_not_called()
        self.assertFalse(sym_result.success)
        self.assertIn("links or junctions", sym_result.failures[0].message)

    def test_primary_failure_aborts_before_mirrors(self):
        mirror = self.root / "backups/mirror"
        context = replace(self.context, backup_bases=(str(self.base), str(mirror)),
                          backup_targets=(str(self.base), str(mirror)))
        with patch.object(backup, "_run", side_effect=OSError("primary failed")):
            result = backup.create_snapshot(context)
        self.assertFalse(result.success)
        self.assertEqual((str(self.base),), (result.failures[0].target,))

    def test_verify_storage_requires_initialized_nonempty_storage(self):
        storage = self.root / "verify-store"
        storage.mkdir()
        outputs = {
            "info": "The storage has not been initialized",
            "check": "1 snapshots and 2 revisions",
        }
        def runner(binary, arguments, *, cwd, environment):
            if arguments[0] == "info":
                return outputs["info"]
            return outputs["check"]
        with patch.object(backup, "_run", side_effect=runner):
            with self.assertRaisesRegex(VerificationError, "not initialized"):
                backup.verify_storage(str(storage), "main")
        outputs["info"] = "Compression level: zstd"
        outputs["check"] = "1 snapshots and 2 revisions"
        with patch.object(backup, "_run", side_effect=runner):
            result = backup.verify_storage(str(storage), "main", revision=3, chunks=True)
        self.assertTrue(result["verified"])
        self.assertEqual(2, result["revisions"])
        self.assertTrue(result["chunks_verified"])


@unittest.skipUnless(shutil.which("duplicacy"), "duplicacy CLI not installed")
class LiveDuplicacyBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("live-duplicacy-"))
        fixture(self.root, render_native=False)
        selected = contexts.load_deployment(self.root).select(for_start=False)
        for _, _, destination, payload in fixture_plan(selected):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        self.context = contexts.load_deployment(self.root).select()
        data = self.context.data_dir
        for relative, payload in (
            (".instance-control/lease.lock", b""),
            (".tmp/scratch.txt", b"tmp"),
            ("logs/latest.log", b"log"),
            ("crash-reports/crash.txt", b"crash"),
            ("cache/mojang.bin", b"cache"),
            ("libraries/lib.jar", b"lib"),
            ("versions/paper.jar", b"ver"),
            ("paper-server.jar", b"paper"),
            ("world/datapacks/sleep.zip", b"datapack"),
            ("plugins/CoreProtect/database.db", b"sqlite"),
        ):
            path = data / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)

    def test_end_to_end_filters_cold_interval_mirror_encryption_and_verify_cli(self):
        historical = self.root / "backups/20261031-172930"
        historical.mkdir(parents=True)
        (historical / "marker.txt").write_text("historical", encoding="utf-8")

        mirror = self.root / "backups/mirror"
        primary = self.root / "backups/duplicacy"
        encrypted_policy = backup_policy.decode_backup_policy(
            backup_document(targets=[str(primary), str(mirror)], password="env:TEST_DUP_SECRET")
        )
        context = replace(self.context, backup_policy=encrypted_policy,
                          backup_bases=(str(primary), str(mirror)),
                          backup_targets=(str(primary), str(mirror)))

        with patch.dict(os.environ, {"TEST_DUP_SECRET": "test-passphrase-2026"}):
            first = backup.create_snapshot(context, operation="cold")
            self.assertTrue(first.success, first.failures)
            self.assertEqual(1, first.revision)
            self.assertEqual(2, len(first.paths))

            pref_root = context.control_dir / "duplicacy" / context.instance_id
            prefs_text = (pref_root / ".duplicacy/preferences").read_text(encoding="utf-8")
            self.assertNotIn("test-passphrase-2026", prefs_text)
            self.assertFalse((context.data_dir / ".duplicacy").exists())
            prefs = json.loads(prefs_text)
            self.assertTrue(all(entry.get("no_save_password") is True for entry in prefs))

            # Cold backup within interval skips cleanly using real multi-line duplicacy cat JSON.
            skipped = backup.create_snapshot(context, operation="cold")
            self.assertTrue(skipped.skipped)
            self.assertEqual(1, skipped.revision)

            # Manual backup ignores interval and mirrors revision 2 idempotently.
            (context.data_dir / "world/level.dat").write_bytes(b"updated-save-bytes")
            second = backup.create_snapshot(context, operation="manual")
            self.assertTrue(second.success, second.failures)
            self.assertEqual(2, second.revision)

            # Inspect exact backed-up files via real duplicacy list -files.
            env = {**os.environ, "DUPLICACY_PASSWORD": "test-passphrase-2026"}
            listed = subprocess.run([shutil.which("duplicacy"), "list", "-id", context.instance_id, "-r", "1", "-files"],
                                    cwd=pref_root, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
            for expected in ("world/level.dat", "world/datapacks/sleep.zip", "plugins/CoreProtect/database.db", "server.properties"):
                self.assertIn(expected, listed.stdout)
            for excluded in (".instance-control/", ".tmp/", "logs/", "crash-reports/", "cache/",
                             "libraries/", "versions/", "paper-server.jar", "plugins/Geyser-Spigot.jar"):
                self.assertNotIn(excluded, listed.stdout)

            # Real verify_backup.py CLI: valid, bad args (exit 2), uninitialized (exit 1), tampered chunk (exit 1).
            valid = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/verify_backup.py"),
                 str(primary), "--id", context.instance_id, "--chunks", "--password-env", "TEST_DUP_SECRET", "--json"],
                env=os.environ.copy(), capture_output=True, text=True,
            )
            self.assertEqual(0, valid.returncode, valid.stdout + valid.stderr)
            payload = json.loads(valid.stdout)
            self.assertTrue(payload["verified"])
            self.assertEqual(2, payload["revisions"])

            bad_args = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/verify_backup.py"), str(primary), "--json"],
                env=os.environ.copy(), capture_output=True, text=True,
            )
            self.assertEqual(2, bad_args.returncode, bad_args.stdout + bad_args.stderr)

            empty_dir = self.root / "empty-storage"
            empty_dir.mkdir()
            uninit = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/verify_backup.py"),
                 str(empty_dir), "--id", context.instance_id, "--json"],
                env=os.environ.copy(), capture_output=True, text=True,
            )
            self.assertEqual(1, uninit.returncode, uninit.stdout + uninit.stderr)
            self.assertEqual([], list(empty_dir.iterdir()))

            # Tamper one chunk on mirror and verify --chunks catches it.
            chunks = [p for p in (mirror / "chunks").rglob("*") if p.is_file()]
            self.assertTrue(chunks)
            chunks[0].write_bytes(b"corrupted-chunk")
            corrupted = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/verify_backup.py"),
                 str(mirror), "--id", context.instance_id, "--chunks", "--password-env", "TEST_DUP_SECRET", "--json"],
                env=os.environ.copy(), capture_output=True, text=True,
            )
            self.assertEqual(1, corrupted.returncode, corrupted.stdout + corrupted.stderr)

        self.assertTrue((historical / "marker.txt").is_file())


if __name__ == "__main__":
    unittest.main()
