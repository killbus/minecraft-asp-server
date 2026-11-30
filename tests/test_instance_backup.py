"""Thin native snapshot layout, policy handling and read-only verification."""

from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from tests import scratch
from tests.test_instance_context import fixture, fixture_plan
import instance_backup as backup
import instance_context as contexts


class InstanceBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("instance-backup-"))
        fixture(self.root, render_native=False)
        self.context = self.prepare_fixture()
        self.base = self.root / "backups"
        self.snapshot = self.backup(operation="cold")

    def prepare_fixture(self):
        selected = contexts.load_deployment(self.root).select(for_start=False)
        for _, _, destination, payload in fixture_plan(selected):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        return contexts.load_deployment(self.root).select()

    def backup(self, operation="manual", **options):
        result = backup.create_snapshot(self.context, operation=operation, **options)
        self.assertTrue(result.success, result.failures)
        self.assertEqual(1, len(result.paths))
        return result.paths[0]

    def fixture_backup(self):
        self.context = self.prepare_fixture()
        return self.backup(operation="cold")

    def members(self, snapshot=None):
        return sorted(str(path.relative_to(snapshot or self.snapshot)) for path in (snapshot or self.snapshot).rglob("*"))

    def test_snapshot_uses_complete_last_layout_and_excludes_control_scratch(self):
        expected_count = sum(1 for path in self.context.data_dir.rglob("*") if path.is_file())
        members = self.members()
        self.assertIn("COMPLETE", members)
        self.assertIn("manifest.sha256", members)
        self.assertIn("data/plugins/Geyser-Spigot.jar".replace("/", os.sep), members)
        self.assertIn("data/server.properties".replace("/", os.sep), members)
        self.assertIn("data/world/level.dat".replace("/", os.sep), members)
        self.assertEqual(expected_count, backup.verify_snapshot(self.snapshot)["file_count"])
        self.assertEqual(0, (self.snapshot / "COMPLETE").stat().st_size)
        self.assertNotIn(".instance-control", members)
        self.assertNotIn(".tmp", members)

    def test_verify_backup_cli_reports_json_and_exact_membership(self):
        valid = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/verify_backup.py"),
                                str(self.snapshot), "--json"], capture_output=True, text=True)
        self.assertEqual(0, valid.returncode, valid.stderr)
        self.assertIs(True, json.loads(valid.stdout)["verified"])
        (self.snapshot / "data/extra").write_bytes(b"tampered")
        invalid = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/verify_backup.py"),
                                  str(self.snapshot), "--json"], capture_output=True, text=True)
        self.assertEqual(1, invalid.returncode)
        self.assertIn("exact data files", json.loads(invalid.stdout)["error"])

    def test_cold_interval_skips_but_manual_copies_and_retention_prunes_only_complete(self):
        first = self.backup(operation="manual")
        second = backup.create_snapshot(self.context, operation="cold")
        self.assertTrue(second.skipped)
        self.assertEqual((), second.paths)
        manual = self.backup(operation="manual")
        self.assertTrue(manual.exists())
        namespace = self.base / self.context.instance_id
        unknown = namespace / "notes"
        unknown.mkdir()
        (unknown / "evidence").write_bytes(b"unknown")
        historical = namespace / "20000101-000000-000000"
        historical.mkdir()
        (historical / "COMPLETE").write_bytes(b"historical marker")
        retention_context = replace(self.context, backup_policy=replace(
            self.context.backup_policy, keep=1))
        result = backup.create_snapshot(retention_context, operation="manual")
        self.assertTrue(result.success, result.failures)
        latest = result.paths[0]
        self.assertTrue(unknown.exists())
        self.assertFalse(historical.exists())
        self.assertFalse(manual.exists())
        self.assertTrue(latest.exists())

    def test_primary_failure_stops_and_all_mirror_failure_is_fatal(self):
        bad = self.root / "bad"
        self.context = replace(self.context, backup_bases=(bad, self.base),
                               backup_targets=(bad / self.context.instance_id, self.base / self.context.instance_id))
        original = backup._copy_snapshot
        with patch.object(backup, "_copy_snapshot", side_effect=OSError("primary failed")):
            primary = backup.create_snapshot(self.context)
        self.assertFalse(primary.success)
        self.assertEqual([bad], [failure.target for failure in primary.failures])
        self.assertFalse((bad / self.context.instance_id).exists())

        def fail_second(context, target, stamp):
            if target == self.base:
                raise OSError("mirror failed")
            return original(context, target, stamp)
        with patch.object(backup, "_copy_snapshot", side_effect=fail_second):
            optional = backup.create_snapshot(self.context)
        self.assertTrue(optional.success)
        self.assertEqual(1, len(optional.failures))
        self.assertEqual(1, len(optional.paths))
        required_context = replace(self.context, backup_policy=replace(
            self.context.backup_policy, require_all=True))
        with patch.object(backup, "_copy_snapshot", side_effect=fail_second):
            required = backup.create_snapshot(required_context)
        self.assertFalse(required.success)
        self.assertEqual(1, len(required.failures))

    def test_partial_failure_cleans_only_current_staging_directory(self):
        old = self.backup()
        (self.context.data_dir / "world/level.dat").write_bytes(b"changed")
        writer = backup._write_exclusive
        def staging_failure(path, payload=b""):
            if path.name == "COMPLETE":
                raise OSError("controlled staging failure")
            return writer(path, payload)
        with patch.object(backup, "_write_exclusive", side_effect=staging_failure):
            result = backup.create_snapshot(self.context)
        self.assertFalse(result.success)
        self.assertEqual({self.snapshot, old},
                         set(path for path in (self.base / self.context.instance_id).iterdir()))
        self.assertEqual([], [path for path in (self.base / self.context.instance_id).glob("*.partial-*")])

    def test_links_hardlinks_and_special_sources_refuse_before_publication(self):
        source = self.context.data_dir / "world/level.dat"
        source.unlink()
        source.write_bytes(b"linked")
        try:
            source.symlink_to(self.context.data_dir / "outside", target_is_directory=False)
        except OSError:
            self.skipTest("symlink creation unavailable")
        (self.context.data_dir / "outside").write_bytes(b"outside")
        result = backup.create_snapshot(self.context)
        self.assertFalse(result.success)
        self.assertEqual([self.base], [failure.target for failure in result.failures])
        self.assertIn("snapshot source must be a regular file", result.failures[0].message)
        self.assertFalse((self.base / self.context.instance_id).exists())
