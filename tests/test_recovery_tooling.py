"""Safe source reading and operational tooling identity, without Java."""

import os
import stat
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests import scratch
from tests.test_instance_context import fixture, tooling_fixture

import safe_paths
import backup_instance
import instance_context
import instance_lifecycle
from instance_process import Lease, deployment_lease_path, root_lease_path
import tooling_provenance as tooling
from verify_runtime import VerificationError


class ToolingRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("recovery-tooling-"))
        tooling_fixture(self.root)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True, check=True,
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)

    def init_git(self):
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.git("add", "scripts", "requirements.txt")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")

    def test_export_exact_dependencies_inventory_and_immutable_document(self):
        requirements = b"\xef\xbb\xbf# fixture\r\nPyYAML==6.0.3\r\n"
        (self.root / "requirements.txt").write_bytes(requirements)
        (self.root / "scripts/scenes").mkdir()
        (self.root / "scripts/scenes/example.sh").write_bytes(b"#!/bin/sh\n")
        result = tooling.capture_tooling(self.root)
        doc = result.document()
        self.assertEqual("unavailable", doc["git_match"])
        self.assertIsNone(doc["git_revision"])
        self.assertEqual(requirements, doc["requirements_text"].encode("utf-8"))
        self.assertIn("scripts/scenes/example.sh", result.files)
        doc["files"].clear()
        self.assertTrue(result.files)
        self.assertEqual("sha256:" + result.document()["manifest_sha256"], result.revision)

    def test_cmd_inventory_accepts_filename_inferred_execute_bits_without_losing_mode_drift_check(self):
        command = self.root / "scripts/entry.cmd"
        command.write_bytes(b"@echo off\r\n")
        captured = tooling.capture_tooling(self.root)
        self.assertIn("scripts/entry.cmd", captured.files)
        self.assertEqual(command.read_bytes(), safe_paths.read_regular_bytes(command))
        # FD metadata changes must still refuse, even though Windows infers
        # executable bits only from the path-side filename.
        original = safe_paths.os.fstat
        observations = []
        def changed(fd):
            observed = original(fd)
            observations.append(observed)
            if len(observations) == 1:
                return observed
            fields = {name: getattr(observed, name) for name in dir(observed) if name.startswith("st_")}
            fields["st_mode"] ^= stat.S_IWUSR
            return SimpleNamespace(**fields)
        with patch.object(safe_paths.os, "fstat", side_effect=changed), self.assertRaisesRegex(VerificationError, "changed"):
            safe_paths.read_regular_bytes(command)

    def test_matching_git_ignores_unrelated_docs_but_extra_or_changed_tools_modify(self):
        self.init_git()
        captured = tooling.capture_tooling(self.root)
        self.assertEqual("matched", captured.document()["git_match"])
        (self.root / "notes.md").write_bytes(b"untracked unrelated notes")
        self.assertEqual(captured.payload, tooling.capture_tooling(self.root).payload)
        (self.root / "scripts/extra.py").write_bytes(b"# additional implementation")
        self.assertEqual("modified", tooling.capture_tooling(self.root).document()["git_match"])
        with self.assertRaisesRegex(VerificationError, "changed"):
            tooling.validate_tooling_current(self.root, captured)
        (self.root / "scripts/extra.py").unlink()
        (self.root / "scripts/serverctl.py").write_bytes(b"# changed implementation")
        modified = tooling.capture_tooling(self.root)
        self.assertEqual("modified", modified.document()["git_match"])
        self.assertNotEqual(captured.revision, modified.revision)

    def test_git_only_commit_change_preserves_frozen_files(self):
        self.init_git()
        captured = tooling.capture_tooling(self.root)
        (self.root / "notes.md").write_bytes(b"unrelated notes")
        self.git("add", "notes.md")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "docs")
        self.assertEqual(captured, tooling.validate_tooling_current(self.root, captured))
        self.assertNotEqual(captured.revision, tooling.capture_tooling(self.root).revision)

    def test_file_hardlinks_and_directory_links_refuse(self):
        os.link(self.root / "scripts/serverctl.py", self.root / "aliased.py")
        with self.assertRaisesRegex(VerificationError, "hard links"):
            tooling.capture_tooling(self.root)
        (self.root / "aliased.py").unlink()
        try:
            (self.root / "scripts/linked").symlink_to(self.root / "scripts", target_is_directory=True)
        except OSError:
            self.skipTest("OS does not permit directory links")
        with self.assertRaisesRegex(VerificationError, "links|junctions"):
            tooling.capture_tooling(self.root)

    def test_unreadable_walk_and_membership_race_refuse(self):
        def bad_walk(*args, **kwargs):
            kwargs["onerror"](PermissionError("fixture"))
            return iter(())
        with patch.object(tooling.os, "walk", side_effect=bad_walk), self.assertRaisesRegex(VerificationError, "traversal"):
            tooling.capture_tooling(self.root)
        original = tooling._git_match
        def change(root, files):
            (root / "scripts/added.py").write_bytes(b"# raced source")
            return original(root, files)
        with patch.object(tooling, "_git_match", side_effect=change), self.assertRaisesRegex(VerificationError, "changed"):
            tooling.capture_tooling(self.root)

    def test_schema_requirements_and_git_relation_tampering_refuse(self):
        document = tooling.capture_tooling(self.root).document()
        for mutation in ({"requirements_text": "changed"}, {"git_match": "matched"},
                         {"git_revision": "a" * 40}, {"manifest_sha256": "a" * 64}):
            with self.subTest(mutation=mutation), self.assertRaises(VerificationError):
                tooling.validate_tooling({**document, **mutation})

    def test_owner_fresh_prepare_and_stopped_manual_reject_source_drift(self):
        # Build real context but stop before any lifecycle/native runtime effects.
        self.root = self.enterContext(scratch.directory("recovery-owner-tooling-"))
        fixture(self.root)
        deployment = instance_context.load_deployment(self.root)
        owner = instance_lifecycle.Owner(deployment)
        captured = owner.tooling
        (self.root / "scripts/serverctl.py").write_bytes(b"# changed after owner initialization")
        with self.assertRaisesRegex(VerificationError, "tooling changed"):
            owner.services.prepare(deployment, "legacy", None)
        selected = deployment.select(for_start=False)
        with Lease(deployment_lease_path(selected.control_dir)) as deploy_lease, Lease(root_lease_path(selected.data_dir)) as root_lease:
            with self.assertRaisesRegex(VerificationError, "tooling changed"):
                backup_instance.perform_offline_backup(selected, root_lease, deploy_lease, tooling=captured)
        self.assertEqual(0, owner.execute("status")["code"])
        owner.close()


if __name__ == "__main__":
    unittest.main()
