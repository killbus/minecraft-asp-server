"""Lifecycle serialization and IPC with disposable real OS child processes."""

from dataclasses import replace
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from instance_lifecycle import ControlServer, Owner, Prepared, RuntimeFailure, Services, request
from instance_process import Lease, LeaseBusy, ProcessSafetyError, alive, launch, root_lease_path
from backup_policy import decode_backup_policy
from tests.test_instance_context import backup_document
from tests import scratch
from verify_runtime import VerificationError

HELPER = Path(__file__).parent / "fixtures" / "instance_process_helper.py"


class Ready:
    def __init__(self, child):
        self.child = child
        self.event = threading.Event()

    def feed(self, line):
        if line == "READY":
            self.event.set()

    def ready(self):
        return self.event.is_set() and self.child.poll() is None


class FakeDeployment:
    def __init__(self, root):
        self.repository = root
        self.control_dir = root / "control"
        self.catalog_path = root / "catalog.json"
        self.deployment_id = "90364093-9ae5-4f52-99cd-acf656f347b4"
        self.backup_policy = decode_backup_policy(backup_document())
        self.backup_bases = (root / "backups",)
        self.timeouts = SimpleNamespace(announce=0, stop=10, ready=15)
        self.instances = {}
        for name in ("a", "b"):
            data = root / name
            data.mkdir()
            self.instances[name] = SimpleNamespace(
                instance_id=name, data_dir=data, control_dir=self.control_dir,
                timeouts=self.timeouts, managed=True, repository=root, world="world",
                backup_policy=self.backup_policy, backup_bases=self.backup_bases,
            )

    def select(self, instance=None, world=None, for_start=True):
        base = self.instances[instance or "a"]
        return SimpleNamespace(**dict(vars(base), world=world or "world"))


class HelperServices:
    def cold_backup_enabled(self, context):
        return context.backup_policy.cold_enabled

    def __init__(self):
        self.events = []
        self.children = []
        self.preflight_failure = None
        self.snapshot_failure = False
        self.fail_starts = set()
        self.drift = set()
        self.block_snapshot = None
        self.snapshot_preflight_failure = False

    def prepare(self, deployment, instance, world, owned=None):
        context = deployment.select(instance, world)
        self.events.append(("preflight", context.instance_id))
        if self.preflight_failure == context.instance_id:
            raise VerificationError("target preflight failed")
        return Prepared(context, (sys._base_executable, "-B", str(HELPER), "child", str(context.data_dir)),
                        str(uuid.uuid4()), "critical", None, None)

    def revalidate(self, prepared, owned=None):
        if prepared.context.instance_id in self.drift:
            raise VerificationError("captured inputs changed")

    def endpoints_free(self, context):
        if any(alive(child.identity) for child in self.children):
            raise AssertionError("overlapping helper children")

    def bind(self, context):
        pass

    def spawn(self, prepared, leases):
        name = prepared.context.instance_id
        self.events.append(("launch", name))
        if name in self.fail_starts:
            raise RuntimeFailure("injected target startup failure")
        child = launch(prepared.argv, prepared.context.data_dir, leases,
                       prepared.context.control_dir / "launch.json",
                       evidence_paths=[prepared.context.data_dir / ".instance-control/launch.json"])
        self.children.append(child)
        return child

    def readiness(self, context, child):
        return Ready(child)

    def snapshot(self, prepared, lease, required=False, cold=False):
        if cold:
            self.events.append(("cold-backup", prepared.context.instance_id))
            return []
        if any(alive(child.identity) for child in self.children):
            raise AssertionError("snapshot while outgoing child alive")
        self.events.append(("snapshot", prepared.context.instance_id))
        if self.block_snapshot is not None:
            self.block_snapshot.wait(5)
        if self.snapshot_failure:
            raise RuntimeFailure("injected required snapshot failure")
        return ["isolated-snapshot"]

    def validate_snapshot(self, prepared):
        if self.snapshot_preflight_failure:
            raise VerificationError("outgoing snapshot namespace is unsafe")


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.strict_directory("instance-lifecycle-"))
        self.deployment = FakeDeployment(self.root)
        self.services = HelperServices()
        self.owner = Owner(self.deployment, self.services).acquire()
        self.addCleanup(self.cleanup_owner)

    def cleanup_owner(self):
        for context in self.deployment.instances.values():
            (context.data_dir / "helper-exit").touch()
        if self.owner.child is not None:
            self.owner.child.wait(8)
        if self.owner.reader is not None:
            self.owner.reader.join(2)
            self.assertFalse(self.owner.reader.is_alive(), "fixture output reader survived child exit")
        self.owner.close()
        for child in self.services.children:
            self.assertFalse(alive(child.identity), "fixture child survived owner cleanup")

    def start(self):
        result = self.owner.execute("run", "a")
        self.assertEqual(0, result["code"], result)
        return self.owner.child.identity

    def test_real_child_start_console_stop_and_exit_publication(self):
        identity = self.start()
        generation = self.owner.prepared.generation
        self.assertTrue(self.owner.console("say console", generation))
        self.assertFalse(self.owner.console("say stale", "stale-generation"))
        self.assertEqual(0, self.owner.execute("stop")["code"])
        self.assertFalse(alive(identity))
        self.assertTrue(self.owner.finished.is_set())

    def test_concurrent_controller_refused_by_deployment_os_lease(self):
        self.start()
        with self.assertRaises(LeaseBusy):
            Owner(self.deployment, HelperServices()).acquire()

    def test_spontaneous_exit_propagates_without_new_child(self):
        identity = self.start()
        (self.deployment.instances["a"].data_dir / "helper-exit").touch()
        self.owner.child.wait(8)
        self.owner.monitor()
        self.assertFalse(alive(identity))
        self.assertTrue(self.owner.finished.is_set())
        self.assertEqual(0, self.owner.exit_code)

    def test_authenticated_ipc_rejects_console_and_invalid_token(self):
        self.start()
        server = ControlServer(self.owner)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.assertEqual("RUNNING", request(self.deployment, "status")["status"]["phase"])
        for action, token in (("console", server.token), ("stop", "wrong")):
            with socket.create_connection(server.server_address) as connection:
                connection.sendall((json.dumps({"token": token, "action": action, "instance": None,
                                                "world": None, "operation_id": str(uuid.uuid4())}) + "\n").encode())
                response = json.loads(connection.makefile("rb").readline())
                self.assertEqual(2, response["code"])
        self.assertTrue(alive(self.owner.child.identity))
        self.assertEqual(0, request(self.deployment, "stop")["code"])

    def test_operation_retry_does_not_launch_again(self):
        operation = str(uuid.uuid4())
        first = self.owner.execute("run", "a", operation_id=operation)
        retry = self.owner.execute("run", "a", operation_id=operation)
        self.assertEqual(first, retry)
        self.assertEqual(1, len(self.services.children))
        conflicting = self.owner.execute("stop", operation_id=operation)
        self.assertEqual(2, conflicting["code"])
        self.assertTrue(alive(self.owner.child.identity))

    def test_real_foreground_controller_stops_over_ipc_with_open_console_pipe(self):
        separate = self.root / "foreground"
        separate.mkdir()
        with (separate / "console.log").open("wb") as log:
            controller = subprocess.Popen([sys._base_executable, "-B", str(HELPER), "lifecycle", str(separate)],
                                          stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    state_path = separate / "control/state.json"
                    if state_path.exists() and json.loads(state_path.read_text())["phase"] == "RUNNING":
                        break
                    if controller.poll() is not None:
                        self.fail((separate / "console.log").read_text())
                    time.sleep(0.05)
                else:
                    self.fail("foreground owner did not become ready")
                declaration = SimpleNamespace(control_dir=separate / "control", timeouts=self.deployment.timeouts,
                                              deployment_id=self.deployment.deployment_id)
                # RUNNING is durably published before the initial transaction
                # releases its mutation lock; a concurrent caller may get busy.
                deadline = time.monotonic() + 5
                while True:
                    stopped = request(declaration, "stop")
                    if stopped["code"] != 3 or time.monotonic() >= deadline:
                        break
                    time.sleep(0.02)
                self.assertEqual(0, stopped["code"], stopped)
                self.assertEqual(0, controller.wait(10), (separate / "console.log").read_text())
            finally:
                if controller.poll() is None:
                    controller.kill()
                    controller.wait(8)
                controller.stdin.close()

    def test_stop_timeout_keeps_child_and_both_leases(self):
        identity = self.start()
        with patch.object(self.owner.child, "send"), patch.object(self.owner.child, "wait",
                side_effect=__import__("subprocess").TimeoutExpired("helper", 1)):
            result = self.owner.execute("stop")
        self.assertEqual(1, result["code"])
        self.assertEqual("RECOVERY_REQUIRED", self.owner.phase)
        self.assertTrue(alive(identity))
        self.assertFalse(self.owner.finished.is_set())
        with self.assertRaises(LeaseBusy):
            Lease(root_lease_path(self.deployment.instances["a"].data_dir)).acquire()

    def test_cold_disabled_does_not_remove_required_switch_snapshot(self):
        self.deployment.backup_policy = replace(self.deployment.backup_policy, cold_enabled=False)
        for context in self.deployment.instances.values():
            context.backup_policy = self.deployment.backup_policy
        outgoing = self.start()
        self.assertNotIn(("cold-backup", "a"), self.services.events)
        self.assertEqual(0, self.owner.execute("switch", "b")["code"])
        self.assertFalse(alive(outgoing))
        self.assertIn(("snapshot", "a"), self.services.events)


class RecoveryPackTests(unittest.TestCase):
    def test_switch_snapshot_rejects_retired_environment_before_copy(self):
        context = SimpleNamespace(managed=True, data_dir=Path("/fixture"), backup_policy=decode_backup_policy(backup_document()))
        prepared = Prepared(context, (), "generation", None, "captured", None)
        snapshot = SimpleNamespace(success=True, failures=[], paths=[])
        with patch.dict(os.environ, {"BACKUP_MIN_INTERVAL": "invalid"}), \
                patch("instance_backup.snapshot_request", return_value="request"), \
                patch("instance_backup.create_snapshot", return_value=snapshot) as create:
            with self.assertRaisesRegex(VerificationError, "BACKUP_MIN_INTERVAL|environment"):
                Services().snapshot(prepared, SimpleNamespace(held=True, path=root_lease_path(context.data_dir)), required=True)
        create.assert_not_called()

    def test_captured_default_world_controls_recovery_pack_after_native_level_name_changes(self):
        from tests import scratch
        from tests.test_instance_context import fixture, write_json
        from instance_context import load_deployment
        from select_resource_pack import read_properties
        with scratch.directory("recovery-pack-") as root:
            fixture(root)
            settings_path = root / "settings/minecraft-server.json"
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
            settings["resource_packs"] = {"default": None, "worlds": {
                "world": {"url": "https://assets.example.com/original.zip", "sha1": "a" * 40},
                "other": {"url": "https://assets.example.com/other.zip", "sha1": "b" * 40},
            }}
            write_json(settings_path, settings)
            context = replace(load_deployment(root).select(for_start=False), world="world", explicit_world=False)
            # A failed intervening launch may persist its native level-name. The
            # recovered generation must select the captured original save's pack.
            (context.data_dir / "server.properties").write_text("level-name=other\n", encoding="utf-8")
            prepared = Prepared(context, ("never-executed",), str(uuid.uuid4()), None, None, None)
            with patch("instance_lifecycle.launch", return_value="owned helper") as spawn:
                self.assertEqual("owned helper", Services().spawn(prepared, []))
            spawn.assert_called_once()
            self.assertEqual("https://assets.example.com/original.zip",
                             read_properties(context.generated_properties_path)["resource-pack"])


if __name__ == "__main__":
    unittest.main()
