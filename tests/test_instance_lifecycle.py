"""Stateless preflight and direct-JVM handoff contracts."""

import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from dataclasses import replace as dataclass_replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from backup_policy import decode_backup_policy
from instance_lifecycle import Prepared, run_instance
from instance_process import Lease, LeaseBusy, root_lease_path
from verify_runtime import VerificationError

from tests import scratch
from tests.test_instance_context import backup_document, fixture

HELPER = Path(__file__).parent / "fixtures" / "instance_process_helper.py"
PYTHON = sys._base_executable


class FakeDeployment:
    def __init__(self, root):
        self.repository = root
        self.control_dir = root / "control"
        self.catalog_path = root / "settings/instances.json"
        self.deployment_id = "90364093-9ae5-4f52-99cd-acf656f347b4"
        self.backup_policy = decode_backup_policy(backup_document())
        self.backup_bases = (str(root / "backups/duplicacy"),)
        data = root / "a"
        data.mkdir()
        self.instances = {"a": SimpleNamespace(
            instance_id="a", data_dir=data, control_dir=self.control_dir,
            managed=True, repository=root, world="world",
            backup_policy=self.backup_policy, backup_bases=self.backup_bases,
        )}
        self.scripts = root / "scripts"
        self.scripts.mkdir()
        for relative in ("scripts/serverctl.py", "scripts/instance_backup.py",
                         "scripts/instance_context.py", "scripts/instance_lifecycle.py"):
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            (root / relative).write_text("# tooling fixture\n", encoding="utf-8")
        fixture(root, render_native=True)
        # Rebind to the real catalog so policy reload sees identical deployment
        # identity, control topology, backup policy and bases.
        from instance_context import load_deployment
        real = load_deployment(root)
        selected = real.select()
        self.instances["a"] = selected
        self.control_dir = real.control_dir
        self.catalog_path = real.catalog_path
        self.deployment_id = real.deployment_id
        self.backup_policy = real.backup_policy
        self.backup_bases = real.backup_bases

    def select(self, instance=None, for_start=True):
        base = self.instances[instance or "a"]
        return SimpleNamespace(**dict(vars(base), world="world", repository=self.repository))


class DirectLaunchTests(unittest.TestCase):
    def test_run_instance_executes_injected_executor_with_lease_held(self):
        with scratch.directory("direct-launch-") as root:
            deployment = FakeDeployment(root)
            observed = {}

            def executor(argv, cwd, leases):
                observed["argv"] = tuple(argv)
                observed["cwd"] = cwd
                observed["leases"] = tuple(lease.path for lease in leases)
                observed["held"] = tuple(lease.held for lease in leases)
                return 7

            with patch("instance_lifecycle.preflight") as preflight_mock:
                context = deployment.select()
                cold_disabled = dataclass_replace(context.backup_policy, cold_enabled=False)
                context = SimpleNamespace(**dict(vars(context), backup_policy=cold_disabled))
                preflight_mock.return_value = Prepared(context, ("java", "-jar", "paper-server.jar"),
                                                       None)
                real_loader = __import__("instance_context").load_deployment
                def loader(*args, **kwargs):
                    return deployment if len(args) == 1 and args[0] == root else real_loader(*args, **kwargs)
                with patch("instance_context.load_deployment", side_effect=loader), \
                        patch("instance_backup.create_snapshot") as snapshot:
                    snapshot.return_value = SimpleNamespace(success=True, failures=[], paths=[])
                    self.assertEqual(7, run_instance(deployment, executor=executor))
            self.assertEqual(("java", "-jar", "paper-server.jar"), observed["argv"])
            self.assertEqual(deployment.instances["a"].data_dir, observed["cwd"])
            self.assertEqual((deployment.control_dir / "deployment.lock",
                              root_lease_path(deployment.instances["a"].data_dir)), observed["leases"])
            self.assertEqual((True, True), observed["held"])

    def test_cold_snapshot_verification_failure_warns_and_launches(self):
        with scratch.directory("cold-failure-") as root:
            deployment = FakeDeployment(root)
            output = io.StringIO()

            def executor(argv, cwd, leases):
                self.assertIn("WARN: pre-start primary backup failed", output.getvalue())
                return 3

            with patch("instance_lifecycle.preflight") as preflight_mock, \
                    redirect_stdout(output):
                context = deployment.select()
                cold_enabled = dataclass_replace(context.backup_policy, cold_enabled=True)
                context = SimpleNamespace(**dict(vars(context), backup_policy=cold_enabled))
                preflight_mock.return_value = Prepared(context, ("java", "-jar", "paper-server.jar"),
                                                       None)
                real_loader = __import__("instance_context").load_deployment
                def loader(*args, **kwargs):
                    return deployment if len(args) == 1 and args[0] == root else real_loader(*args, **kwargs)
                with patch("instance_context.load_deployment", side_effect=loader), \
                        patch("instance_backup.create_snapshot", side_effect=VerificationError("unsafe source")):
                    self.assertEqual(3, run_instance(deployment, executor=executor))

    def test_primary_failure_warns_once_and_mirror_failure_warns_optionally(self):
        with scratch.directory("cold-split-") as root:
            deployment = FakeDeployment(root)
            output = io.StringIO()
            from instance_backup import SnapshotFailure, SnapshotResult

            def executor(argv, cwd, leases):
                text = output.getvalue()
                self.assertIn("WARN: pre-start primary backup failed: primary broke", text)
                self.assertIn("WARN: optional snapshot mirror: mirror broke", text)
                self.assertNotIn("optional snapshot mirror: primary broke", text)
                return 0

            with patch("instance_lifecycle.preflight") as preflight_mock, \
                    redirect_stdout(output):
                context = deployment.select()
                cold_enabled = dataclass_replace(context.backup_policy, cold_enabled=True)
                context = SimpleNamespace(**dict(vars(context), backup_policy=cold_enabled))
                preflight_mock.return_value = Prepared(context, ("java", "-jar", "paper-server.jar"),
                                                       None)
                real_loader = __import__("instance_context").load_deployment
                def loader(*args, **kwargs):
                    return deployment if len(args) == 1 and args[0] == root else real_loader(*args, **kwargs)
                with patch("instance_context.load_deployment", side_effect=loader), \
                        patch("instance_backup.create_snapshot") as snapshot:
                    snapshot.return_value = SnapshotResult(
                        ("primary@a@r2", "mirror@a@r2"),
                        (SnapshotFailure("mirror", "mirror broke"),), require_all=False)
                    # Simulate a primary prune failure: same failure list, primary_failed set.
                    snapshot.return_value = SnapshotResult(
                        ("primary@a@r2", "mirror@a@r2"),
                        (SnapshotFailure("mirror", "mirror broke"),
                         SnapshotFailure(str(deployment.backup_bases[0]), "primary broke")),
                        require_all=False, primary_failed=True)
                    self.assertEqual(0, run_instance(deployment, executor=executor))

    def test_disposable_linux_handoff_keeps_leases_until_jvm_exit(self):
        if os.name == "nt":
            self.skipTest("os.execv lease inheritance is POSIX-specific")
        import time

        from instance_process import deployment_lease_path

        with scratch.strict_directory("lease-handoff-") as root:
            holder = subprocess.Popen(
                [PYTHON, "-B", str(HELPER), "holder", str(root), "15"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            deployment_lock = deployment_lease_path(root / "control")
            instance_lock = root_lease_path(root / "data")
            try:
                deadline = time.monotonic() + 8
                while not (root / "helper-started.json").exists():
                    if holder.poll() is not None:
                        self.fail(holder.stderr.read().decode())
                    if time.monotonic() > deadline:
                        self.fail("lease holder did not become ready")
                    time.sleep(0.02)
                for lease in (deployment_lock, instance_lock):
                    with self.assertRaises(LeaseBusy):
                        Lease(lease).acquire()
                (root / "helper-exit").touch()
                self.assertEqual(0, holder.wait(8))
                for lease in (deployment_lock, instance_lock):
                    with Lease(lease):
                        pass
            finally:
                (root / "helper-exit").touch()
                if holder.poll() is None:
                    holder.kill()
                    holder.wait(8)
                holder.stdout.close()
                holder.stderr.close()


    def test_windows_console_inheritance_contract_is_explicit(self):
        import inspect

        import instance_lifecycle

        source = inspect.getsource(instance_lifecycle._exec_or_run)
        self.assertIn("subprocess.run(list(argv), cwd=cwd, check=False)", source)
        self.assertNotIn("stdin=", source)
        self.assertNotIn("stdout=", source)
        self.assertNotIn("stderr=", source)

    def _pack_fixture(self, root):
        """Instance with a resource_packs policy and a prepared native save."""
        from instance_context import load_deployment

        deployment = FakeDeployment(root)
        settings_path = root / "settings/minecraft-server.json"
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
        settings["resource_packs"] = {
            "default": {"url": "https://packs.example.com/base.zip",
                        "sha1": "0123456789abcdef0123456789abcdef01234567"},
            "worlds": {},
        }
        settings_path.write_text(json.dumps(settings), encoding="utf-8")
        # Rebind to a fresh selection so settings_document sees the pack policy.
        deployment.instances["a"] = load_deployment(root).select()
        return deployment

    def test_run_instance_writes_projection_with_packs_before_executor_handoff(self):
        """design.md §5.1.4: the mutating refresh writes the --config projection."""
        import instance_backup
        import instance_lifecycle
        from select_resource_pack import read_properties

        with scratch.directory("projection-") as root:
            deployment = self._pack_fixture(root)
            context = deployment.select()
            self.assertIn("resource_packs", context.settings_document)
            projection = context.generated_properties_path
            self.assertFalse(projection.exists())

            def executor(argv, cwd, leases):
                # The projection exists before the JVM handoff...
                self.assertTrue(projection.is_file())
                properties = read_properties(projection)
                self.assertEqual("world", properties["level-name"])
                self.assertEqual("https://packs.example.com/base.zip",
                                 properties["resource-pack"])
                self.assertEqual("0123456789abcdef0123456789abcdef01234567",
                                 properties["resource-pack-sha1"])
                # ...and --config points at it, matching preflight's argv.
                self.assertIn("--config", argv)
                self.assertEqual(str(projection), argv[argv.index("--config") + 1])
                return 0

            with patch.object(instance_lifecycle, "_runtime"), \
                    patch.object(instance_lifecycle, "_java"), \
                    patch.object(instance_backup, "validate_backup_targets"), \
                    patch.object(instance_backup, "create_snapshot") as snapshot:
                snapshot.return_value = SimpleNamespace(success=True, failures=[], paths=[])
                self.assertEqual(0, run_instance(deployment, executor=executor))

    def test_preflight_alone_writes_no_projection(self):
        import instance_backup
        import instance_lifecycle

        with scratch.directory("preflight-readonly-") as root:
            deployment = self._pack_fixture(root)
            context = deployment.select()
            self.assertIn("resource_packs", context.settings_document)
            projection = context.generated_properties_path
            self.assertFalse(projection.exists())
            # Read-only preflight leaves the projection unwritten even with packs.
            with patch.object(instance_lifecycle, "_runtime"), \
                    patch.object(instance_lifecycle, "_java"), \
                    patch.object(instance_backup, "validate_backup_targets"):
                instance_lifecycle.preflight(context)
            self.assertFalse(projection.exists())
