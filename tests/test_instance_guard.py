"""Raw paths cannot bypass the same lease and identity used by lifecycle."""

from dataclasses import replace
import os
import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from tests import scratch
from tests.test_instance_context import fixture
from instance_context import load_deployment
from instance_guard import adopt_context, bind_identity, offline_writer, registered_context
from instance_inspect import assert_no_foreign_game
from instance_private import private_directory, protect
from instance_process import Lease, LeaseBusy, ProcessSafetyError, root_lease_path
from verify_runtime import VerificationError


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("instance-guard-"))
        fixture(self.root)
        self.context = load_deployment(self.root).select(for_start=False)

    def test_unmarked_writer_takes_same_root_lease(self):
        with Lease(root_lease_path(self.context.data_dir)):
            with self.assertRaises(LeaseBusy):
                with offline_writer(self.context.data_dir, repository=self.root):
                    self.fail("writer entered a live root")

    def test_marker_resolves_original_checkout_and_rejects_mismatch(self):
        with Lease(root_lease_path(self.context.data_dir)):
            bind_identity(self.context)
        self.assertEqual(self.context.deployment_id, registered_context(self.context.data_dir).deployment_id)
        with offline_writer(self.context.data_dir, runtime_lock=self.context.runtime_lock_path):
            pass
        with self.assertRaisesRegex(VerificationError, "selected runtime lock"):
            with offline_writer(self.context.data_dir, runtime_lock=self.root / "other.lock.json"):
                self.fail("conflicting lock admitted")

    def test_incomplete_launch_blocks_raw_writer_after_owner_loss(self):
        with Lease(root_lease_path(self.context.data_dir)):
            bind_identity(self.context)
        (self.context.data_dir / ".instance-control/launch.json").write_text("{}")
        with self.assertRaises(ProcessSafetyError):
            with offline_writer(self.context.data_dir, repository=self.root):
                self.fail("unknown launch evidence ignored")

    def test_nested_raw_root_cannot_bypass_registered_parent_or_adopt_another_identity(self):
        with Lease(root_lease_path(self.context.data_dir)):
            bind_identity(self.context)
        nested = self.context.data_dir / "plugins" / "nested"
        nested.mkdir(parents=True)
        for action in (lambda: registered_context(nested),
                       lambda: adopt_context(replace(self.context, data_dir=nested,
                                                     catalog_path=self.root / "settings/instances.json"))):
            with self.assertRaisesRegex(VerificationError, "inside a registered instance"):
                action()
        with self.assertRaisesRegex(VerificationError, "inside a registered instance"):
            with offline_writer(nested):
                self.fail("nested writer bypassed the parent lease")
        self.assertFalse((nested / ".instance-control").exists())

    def test_unmarked_launch_evidence_still_blocks_raw_writer(self):
        control = self.context.data_dir / ".instance-control"
        control.mkdir()
        (control / "launch.json").write_text("{}")
        with self.assertRaises(ProcessSafetyError):
            with offline_writer(self.context.data_dir, repository=self.root):
                self.fail("removing the identity marker bypassed durable launch evidence")

    def test_catalog_apply_requires_explicit_selected_settings(self):
        from tests.test_instance_context import fixture
        selected = load_deployment(self.root).select(for_start=False)
        adopt_context(selected)
        with self.assertRaisesRegex(VerificationError, "selected settings"):
            with offline_writer(selected.data_dir, config_dir=selected.config_dir,
                                config_lock=selected.config_lock_path):
                self.fail("managed config used environment/default settings")
        with offline_writer(selected.data_dir, config_dir=selected.config_dir,
                            config_lock=selected.config_lock_path, settings=selected.settings_path):
            pass

    def test_pack_projection_cli_cannot_write_while_instance_is_owned(self):
        import select_resource_pack as selection
        from tests.test_instance_context import fixture
        selected = load_deployment(self.root).select(for_start=False)
        adopt_context(selected)
        with patch.object(selection, "REPOSITORY", self.root), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with Lease(root_lease_path(selected.data_dir)):
                self.assertEqual(3, selection.main(["--instance", "legacy"]))
                self.assertEqual(0, selection.main(["--instance", "legacy", "--check"]))
                self.assertFalse(selected.generated_properties_path.exists())
            self.assertEqual(0, selection.main(["--instance", "legacy"]))
        self.assertTrue(selected.generated_properties_path.is_file())

    def test_foreign_java_pid_reuse_and_inaccessible_evidence(self):
        identity = {"pid": 100, "created": "one", "platform": "windows" if os.name == "nt" else "linux"}
        with patch("instance_inspect._java_commands", return_value=[(100, "java -jar paper-server.jar")]), \
                patch("instance_inspect.process_identity", return_value=identity):
            with self.assertRaisesRegex(ProcessSafetyError, "unowned Paper"):
                assert_no_foreign_game(owned={**identity, "created": "old"})
            assert_no_foreign_game(owned=identity)
        with patch("instance_inspect._java_commands", return_value=[(100, None)]), \
                patch("instance_inspect.process_identity", return_value=identity):
            with self.assertRaisesRegex(ProcessSafetyError, "cannot inspect"):
                assert_no_foreign_game()

    def test_private_directory_and_token_remain_readable_by_owner(self):
        directory = private_directory(self.root / "control")
        token = directory / "token"
        token.write_text("private")
        protect(token)
        self.assertEqual("private", token.read_text())
        if os.name != "nt":
            self.assertEqual(0o700, directory.stat().st_mode & 0o777)
            self.assertEqual(0o600, token.stat().st_mode & 0o777)


if __name__ == "__main__":
    unittest.main()
