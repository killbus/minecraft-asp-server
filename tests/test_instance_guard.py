"""Raw paths cannot bypass the same declared root lease used by lifecycle."""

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
from instance_guard import offline_writer, validate_selected_paths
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

    def test_declared_context_binds_selected_paths_and_rejects_mismatch(self):
        with offline_writer(self.context.data_dir, runtime_lock=self.context.runtime_lock_path,
                            repository=self.root):
            pass
        validate_selected_paths(self.context, runtime_lock=self.context.runtime_lock_path)
        with self.assertRaisesRegex(VerificationError, "selected runtime lock"):
            with offline_writer(self.context.data_dir, runtime_lock=self.root / "other.lock.json",
                                repository=self.root):
                self.fail("conflicting lock admitted")

    def test_nested_raw_root_cannot_bypass_declared_parent(self):
        nested = self.context.data_dir / "plugins" / "nested"
        nested.mkdir(parents=True)
        with self.assertRaisesRegex(VerificationError, "inside a declared instance"):
            with offline_writer(nested, repository=self.root):
                self.fail("nested writer bypassed the parent lease")
        self.assertFalse((nested / ".instance-control").exists())

    def test_catalog_apply_requires_explicit_selected_settings(self):
        selected = load_deployment(self.root).select(for_start=False)
        with self.assertRaisesRegex(VerificationError, "selected settings"):
            with offline_writer(selected.data_dir, config_dir=selected.config_dir,
                                config_lock=selected.config_lock_path, repository=self.root):
                self.fail("managed config used environment/default settings")
        with offline_writer(selected.data_dir, config_dir=selected.config_dir,
                            config_lock=selected.config_lock_path, settings=selected.settings_path,
                            repository=self.root):
            pass

    def test_pack_projection_cli_cannot_write_while_instance_is_owned(self):
        import select_resource_pack as selection
        selected = load_deployment(self.root).select(for_start=False)
        with patch.object(selection, "REPOSITORY", self.root), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with Lease(root_lease_path(selected.data_dir)):
                self.assertEqual(3, selection.main(["--instance", "legacy"]))
                self.assertEqual(0, selection.main(["--instance", "legacy", "--check"]))
                self.assertFalse(selected.generated_properties_path.exists())
            self.assertEqual(0, selection.main(["--instance", "legacy"]))
        self.assertTrue(selected.generated_properties_path.is_file())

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
