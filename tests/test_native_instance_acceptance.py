"""Candidate harness safety with copied fixtures and disposable Linux helpers."""

from dataclasses import replace
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import unittest
from unittest.mock import MagicMock, patch
import uuid

from tests import scratch
from tests.test_instance_context import fixture, write_json
from tests.test_instance_readiness import PEER, PAPER_DONE, GEYSER_DONE
from tests import native_instance_acceptance as harness
from instance_context import Endpoint, EntryContract
from instance_lifecycle import ControlServer, request
from instance_process import Lease, LeaseBusy, alive, deployment_lease_path, root_lease_path
from instance_readiness import Readiness
from paper_profile import validate_semantics
from verify_runtime import VerificationError


class NativeAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.base = self.enterContext(scratch.directory("native-candidate-"))
        self.source = self.base / "source"
        self.source.mkdir()
        self.scratch = self.base / "scratch"
        self.root = self.scratch / "deployment"
        self.root.mkdir(parents=True)
        self.catalog = fixture(self.root)
        self.catalog["deployment_id"] = str(uuid.uuid4())
        self.profile = self.root / "profiles/test"
        self.profile.mkdir(parents=True)
        shutil.copytree(self.root / "config", self.profile / "config")
        shutil.copyfile(self.root / "config.lock.json", self.profile / "config.lock.json")
        from instance_context import baseline_profile
        write_json(self.profile / "profile.json", baseline_profile())
        lock = json.loads((self.root / "runtime.lock.json").read_text(encoding="utf-8"))
        for artifact in lock["artifacts"]:
            path = self.root / "server" / artifact["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = ("fixture only: " + artifact["path"]).encode()
            path.write_bytes(payload)
            artifact["sha256"] = hashlib.sha256(payload).hexdigest()
        write_json(self.profile / "runtime.lock.json", lock)
        self.catalog["instances"]["legacy"]["profile"] = "profiles/test"
        self.catalog["timeouts"] = {"announce": 0, "stop": 2, "ready": 10}
        self.catalog["entry"].update({"java_target": "127.0.0.1:35565", "signalling_target": "127.0.0.1:29132",
                                       "media_target": "127.0.0.1:29132"})
        properties = self.root / "server/server.properties"
        properties.write_bytes(properties.read_bytes().replace(b"server-port=25565", b"server-port=35565"))
        geyser = self.root / "server/plugins/Geyser-Spigot/config.yml"
        geyser.write_bytes(geyser.read_bytes().replace(b"port: 19132", b"port: 29132"))
        self.save_catalog()

    def save_catalog(self):
        write_json(self.root / "settings/instances.json", self.catalog)

    def load(self, **kwargs):
        return harness.load_candidate(kwargs.get("root", self.root), kwargs.get("source", self.source),
                                      kwargs.get("scratch", self.scratch), authorized=kwargs.get("authorized", True))

    def arguments(self, *extra):
        return [str(self.root), "--source-root", str(self.source), "--scratch-root", str(self.scratch), *extra]

    def tree_bytes(self):
        return {str(path.relative_to(self.base)): path.read_bytes() for path in self.base.rglob("*") if path.is_file()}

    def test_explicit_authorization_required_before_read_or_launch(self):
        with patch.object(harness, "load_deployment") as decoder, patch.object(harness, "run_candidate") as run:
            with self.assertRaisesRegex(VerificationError, "authorize-native-runtime"):
                self.load(authorized=False)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(2, harness.main(self.arguments()))
            decoder.assert_not_called()
            run.assert_not_called()

    def test_check_uses_real_semantic_runtime_gates_without_writes_java_or_owner(self):
        before = self.tree_bytes()
        with patch.object(harness, "_java") as java, patch.object(harness, "AcceptanceOwner") as owner:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, harness.main(self.arguments("--authorize-native-runtime", "--check")))
            java.assert_not_called()
            owner.assert_not_called()
        self.assertEqual(before, self.tree_bytes())
        self.assertFalse((self.root / "var").exists())

    def test_production_semantic_entry_still_refuses_candidate_admission(self):
        context = self.load().select()
        self.assertIsNotNone(context.admission)
        self.assertEqual((), context.admission.platforms)
        with self.assertRaisesRegex(VerificationError, "admission"):
            validate_semantics(context)
        self.assertFalse(context.admission_path.exists())

    def test_same_or_nested_source_scratch_refuses(self):
        for source, scratch_root in ((self.root, self.scratch), (self.scratch, self.scratch),
                                     (self.source, self.base)):
            with self.subTest(source=source), self.assertRaisesRegex(VerificationError, "overlaps"):
                self.load(source=source, scratch=scratch_root)

    def test_deployment_outside_explicit_scratch_refuses(self):
        other = self.base / "other"
        other.mkdir()
        with self.assertRaisesRegex(VerificationError, "inside scratch"):
            self.load(scratch=other)

    def test_cloned_source_uuid_refuses(self):
        from instance_context import load_deployment
        self.catalog["deployment_id"] = load_deployment(self.source).deployment_id
        self.save_catalog()
        with self.assertRaisesRegex(VerificationError, "independent deployment UUID"):
            self.load()

    def test_source_default_or_custom_listener_ports_refuse(self):
        self.catalog["entry"]["java_target"] = "127.0.0.1:25565"
        self.save_catalog()
        with self.assertRaisesRegex(VerificationError, "listener ports"):
            self.load()
        self.catalog["entry"]["java_target"] = "127.0.0.1:35565"
        self.save_catalog()
        properties = self.source / "server/server.properties"
        properties.parent.mkdir()
        properties.write_text("server-port=35565\n")
        with self.assertRaisesRegex(VerificationError, "listener ports"):
            self.load()

    def test_external_data_control_settings_and_backup_refuse_before_owner(self):
        for field in ("directory", "control_dir", "settings", "backup"):
            with self.subTest(field=field):
                original_catalog = json.loads(json.dumps(self.catalog))
                settings_path = self.root / "settings/minecraft-server.json"
                original_settings = settings_path.read_bytes()
                if field == "control_dir":
                    self.catalog[field] = str(self.source / "control")
                elif field == "backup":
                    document = json.loads(original_settings)
                    document["backup"]["targets"] = [str(self.source / "backups")]
                    write_json(settings_path, document)
                elif field == "settings":
                    outside = self.source / "host.json"
                    outside.write_bytes(original_settings)
                    self.catalog["instances"]["legacy"][field] = str(outside)
                else:
                    outside = self.source / "data"
                    outside.mkdir(exist_ok=True)
                    self.catalog["instances"]["legacy"][field] = str(outside)
                self.save_catalog()
                with patch.object(harness, "AcceptanceOwner") as owner, self.assertRaises(VerificationError):
                    self.load()
                owner.assert_not_called()
                self.catalog = original_catalog
                self.save_catalog()
                settings_path.write_bytes(original_settings)

    def test_source_external_backup_overlap_refuses(self):
        write_json(self.source / "settings/minecraft-server.json", {
            "schema_version": 1, "values": {}, "backup": {"targets": [str(self.scratch)]}})
        with self.assertRaisesRegex(VerificationError, "overlaps source"):
            self.load()

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux alias fixture")
    def test_symlink_and_hardlink_copies_refuse(self):
        original = self.source / "player.dat"
        original.write_bytes(b"do not touch")
        linked = self.root / "server/world/player.dat"
        for link in (os.symlink, os.link):
            with self.subTest(link=link.__name__):
                link(original, linked)
                with self.assertRaises(VerificationError):
                    self.load()
                linked.unlink()
        self.assertEqual(b"do not touch", original.read_bytes())

    def test_copied_identity_launch_or_admission_records_refuse(self):
        for relative in ("server/.instance-control/identity.json", "server/.instance-control/launch.json",
                         "profiles/test/admission.json"):
            path = self.root / relative
            write_json(path, {})
            with self.subTest(relative=relative), self.assertRaises(VerificationError):
                self.load()
            path.unlink()

    def test_native_marker_or_runtime_or_semantic_failure_precedes_java_launch(self):
        targets = [self.root / "server/world/level.dat", self.root / "server/paper-server.jar",
                   self.root / "server/server.properties"]
        for index, path in enumerate(targets):
            original = path.read_bytes()
            if index == 0:
                path.unlink()
            elif index == 1:
                path.write_bytes(b"drift")
            else:
                path.write_bytes(original + b"\nonline-mode=true\n")
            with self.subTest(path=path), patch.object(harness, "_java") as java, patch.object(harness, "AcceptanceOwner") as owner:
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(2, harness.main(self.arguments("--authorize-native-runtime")))
                java.assert_not_called()
                owner.assert_not_called()
            path.write_bytes(original)

    def test_foreign_process_and_listener_checks_precede_owner_launch(self):
        for gate in ("assert_no_foreign_game", "assert_endpoints_available"):
            with self.subTest(gate=gate), patch.object(harness, gate, side_effect=VerificationError("foreign")), \
                    patch.object(harness, "_java"), patch.object(harness, "AcceptanceOwner") as owner:
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(2, harness.main(self.arguments("--authorize-native-runtime")))
                owner.assert_not_called()

    def test_candidate_snapshot_is_separate_and_contains_no_admission(self):
        deployment = self.load()
        services = harness.CandidateServices(deployment)
        prepared = services.prepare(deployment, None, None, execute_java=False)
        with self.assertRaisesRegex(VerificationError, "held root lease"):
            services.snapshot(prepared, Lease(root_lease_path(prepared.context.data_dir)), required=True)
        with Lease(root_lease_path(prepared.context.data_dir)) as lease:
            paths = services.snapshot(prepared, lease, required=True)
        snapshot = Path(paths[0])
        self.assertTrue((snapshot / "data/world/level.dat").is_file())
        self.assertTrue((snapshot / "COMPLETE").is_file())
        metadata = json.loads((snapshot / "candidate-snapshot.json").read_text())
        self.assertFalse(metadata["production_snapshot"])
        self.assertFalse(list(self.scratch.rglob("admission.json")))
        self.assertEqual(harness.LABEL, json.loads((snapshot / "provenance/candidate.json").read_text())["kind"])
        self.load()  # This tool can resume its own non-admitted output tree.

    def test_exception_with_stop_timeout_retains_owner_and_ipc_until_exit(self):
        deployment = self.load()
        owner = MagicMock()
        owner.acquire.return_value = owner
        owner.child.poll.return_value = None
        owner.execute.side_effect = [RuntimeError("unexpected fixture error"), {"code": 1, "message": "stop timeout"}]
        server = MagicMock()
        observations = []

        def monitor():
            self.assertFalse(owner.close.called)
            self.assertFalse(server.shutdown.called)
            observations.append("owner-retained-after-timeout")
            owner.child = None  # Disposable model of eventual confirmed exit.

        owner.monitor.side_effect = monitor
        with patch.object(harness, "CandidateServices"), patch.object(harness, "AcceptanceOwner", return_value=owner), \
                patch.object(harness, "ControlServer", return_value=server), patch.object(harness.threading, "Thread"), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(RuntimeError, "unexpected fixture"):
            harness.run_candidate(deployment)
        self.assertEqual(["owner-retained-after-timeout"], observations)
        owner.close.assert_called_once()
        server.shutdown.assert_called_once()

    def test_capture_drift_refuses_revalidation(self):
        deployment = self.load()
        services = harness.CandidateServices(deployment)
        prepared = services.prepare(deployment, None, None, execute_java=False)
        path = self.root / "settings/minecraft-server.json"
        document = json.loads(path.read_text())
        document["resource_packs"]["worlds"]["unused"] = None
        write_json(path, document)
        with patch.object(harness, "_java"), self.assertRaisesRegex(VerificationError, "changed"):
            services.revalidate(prepared)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux owned listener integration")
    def test_real_owner_lease_readiness_ipc_stop_and_pending_evidence(self):
        shutil.copytree(self.root / "server", self.root / "instances/second")
        shutil.copyfile(self.root / "settings/minecraft-server.json", self.root / "settings/second.json")
        self.catalog["instances"]["second"] = dict(self.catalog["instances"]["legacy"],
                                                    directory="instances/second", settings="settings/second.json")
        self.save_catalog()
        deployment = self.load()
        services = harness.CandidateServices(deployment)
        original_spawn = services.spawn
        original_readiness = services.readiness
        # Disposable peer selects ephemeral ports, then exports them on its first
        # stdout line. The real Readiness instance checks its actual owned sockets.
        peer = PEER.replace('if line.strip() == "quit":', 'if line.strip() == "stop":')
        peer = peer.replace("for line in sys.stdin:",
                            f"print({PAPER_DONE!r}, flush=True)\nprint({GEYSER_DONE!r}, flush=True)\nfor line in sys.stdin:")

        def spawn(prepared, leases):
            prepared = replace(prepared, argv=(sys._base_executable, "-B", "-u", "-c", peer, "127.0.0.1", "valid"))
            return original_spawn(prepared, leases)

        def readiness(context, child):
            ports = json.loads(child.stdout.readline())
            context = replace(context, entry=EntryContract(Endpoint("127.0.0.1", ports["java"]),
                              Endpoint("127.0.0.1", ports["signal"]), Endpoint("127.0.0.1", ports["media"]),
                              "test.invalid:19132"))
            result = original_readiness(context, child)
            self.assertIsInstance(result, Readiness)
            return result

        services.spawn = spawn
        services.readiness = readiness
        with patch.object(harness, "_java"):
            owner = harness.AcceptanceOwner(deployment, services).acquire()
            server = ControlServer(owner)
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                started = owner.execute("run")
                self.assertEqual(0, started["code"], started)
                identity = owner.child.identity
                self.assertTrue(alive(identity))
                with self.assertRaises(LeaseBusy):
                    Lease(deployment_lease_path(deployment.control_dir)).acquire()
                with self.assertRaises(LeaseBusy):
                    Lease(root_lease_path(deployment.instances["legacy"].data_dir)).acquire()
                self.load()  # Own live evidence must not block the IPC client.
                self.assertEqual("RUNNING", request(deployment, "status")["status"]["phase"])
                for target in ("second", "legacy"):
                    switched = request(deployment, "switch", target)
                    self.assertEqual(0, switched["code"], switched)
                    self.assertFalse(alive(identity))
                    identity = owner.child.identity
                    self.assertTrue(alive(identity))
                # Native/source drift must never prevent reaching our authenticated
                # owner to inspect and shut it down normally.
                (self.source / "settings").mkdir(exist_ok=True)
                (self.source / "settings/instances.json").write_text("broken")
                (self.root / "server/paper-server.jar").write_bytes(b"drift")
                os.symlink(self.source, self.root / "server/unsafe-link")
                original_atomic = harness.atomic_json

                def fail_observations(path, value):
                    if Path(path).name == "native-observations.json":
                        raise OSError("fixture observation disk failure")
                    return original_atomic(path, value)

                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(0, harness.main(self.arguments("--authorize-native-runtime", "--action", "status")))
                    with patch.object(harness, "atomic_json", side_effect=fail_observations):
                        self.assertEqual(0, harness.main(self.arguments("--authorize-native-runtime", "--action", "stop")))
                self.assertTrue(owner.observation_failed)
                owner._publish()  # Recovered evidence output retains the failure flag.
                self.assertFalse(alive(identity))
            finally:
                if owner.child is not None:
                    owner.execute("stop")
                server.shutdown()
                server.server_close()
                owner.close()
        record = json.loads((deployment.control_dir / "native-observations.json").read_text())
        self.assertFalse(record["production_admission"])
        self.assertTrue(record["observation_failed"])
        self.assertIn("java_login", record["pending"])
        self.assertIn("sidecar_lifetime", record["pending"])
        phases = [item["phase"] for item in record["observations"]]
        self.assertEqual(2, phases.count("SNAPSHOTTING"))
        for index, phase in enumerate(phases):
            if phase == "SNAPSHOTTING":
                self.assertEqual("STOPPED", phases[index - 1])
                self.assertEqual("STARTING", phases[index + 1])
        self.assertFalse(list(self.scratch.rglob("admission.json")))


if __name__ == "__main__":
    unittest.main()
