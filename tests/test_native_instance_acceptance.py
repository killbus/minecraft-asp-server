"""Candidate harness safety with copied fixtures and disposable Linux helpers."""

from dataclasses import replace
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import threading
import unittest
from unittest.mock import MagicMock, patch
import uuid

from tests import scratch
from tests.test_instance_context import fixture, fixture_plan, write_json
from tests.test_instance_readiness import PEER, PAPER_DONE, GEYSER_DONE
from tests import native_instance_acceptance as harness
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
        self.source_catalog = fixture(self.source)
        self.scratch = self.base / "scratch"
        self.root = self.scratch / "deployment"
        self.root.mkdir(parents=True)
        self.catalog = fixture(self.root, render_native=False)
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
                                       "media_target": "127.0.0.1:29132",
                                       "geyser_advertise_address": "candidate.example.com:34004"})
        self.save_catalog()
        self.prepare_fixture()

    def prepare_fixture(self, *, authorized=True):
        """Explicit test setup, separate from the read-only runtime harness."""
        deployment = self.load(authorized=authorized)
        selected = deployment.select(for_start=False)
        plan = fixture_plan(selected)
        # Check the complete output set before the first fixture write. This is
        # intentionally not an operator command or a production writer bypass.
        for _, _, destination, _ in plan:
            harness._within(destination, deployment.scratch_root)
            if not destination.is_relative_to(selected.data_dir):
                raise VerificationError("fixture output must stay inside the selected scratch instance")
        deployment.reload()
        for _, _, destination, payload in plan:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)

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

    def test_fixture_generation_requires_authorized_isolation_before_builder_or_writes(self):
        before = self.tree_bytes()
        source_key = str(Path("source/server/server.properties"))
        with patch(__name__ + ".fixture_plan") as builder:
            with self.assertRaisesRegex(VerificationError, "authorize-native-runtime"):
                self.prepare_fixture(authorized=False)
            builder.assert_not_called()
            self.assertEqual(before, self.tree_bytes())
            self.catalog["entry"]["java_target"] = "127.0.0.1:25565"
            self.save_catalog()
            changed = self.tree_bytes()
            with self.assertRaisesRegex(VerificationError, "listener ports"):
                self.prepare_fixture()
            builder.assert_not_called()
        self.assertEqual(changed, self.tree_bytes())
        self.assertEqual(before[source_key], self.tree_bytes()[source_key])

    def test_candidate_entry_generation_preserves_sources_and_runtime_check_never_renders(self):
        from select_resource_pack import read_properties
        from paper_profile import read_yaml
        source_before = {path.relative_to(self.source): path.read_bytes()
                         for path in self.source.rglob("*") if path.is_file()}
        self.catalog["entry"]["media_target"] = "127.0.0.1:29133"
        self.save_catalog()
        self.prepare_fixture()
        properties = read_properties(self.root / "server/server.properties")
        bedrock = read_yaml(self.root / "server/plugins/Geyser-Spigot/config.yml")["bedrock"]
        self.assertEqual("35565", properties["server-port"])
        self.assertEqual(29132, bedrock["port"])
        self.assertEqual(29133, bedrock["webrtc-port"])
        self.assertEqual(["candidate.example.com:34004"], bedrock["signaling"]["advertise-addresses"])
        self.assertEqual(source_before, {path.relative_to(self.source): path.read_bytes()
                                        for path in self.source.rglob("*") if path.is_file()})
        before = self.tree_bytes()
        with patch("apply_config.build_selected_plan", side_effect=AssertionError("implicit rendering")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, harness.main(self.arguments("--authorize-native-runtime", "--check")))
        self.assertEqual(before, self.tree_bytes())
        # Installed drift must refuse; the check path must not silently repair it.
        path = self.root / "server/server.properties"
        path.write_bytes(path.read_bytes() + b"\nserver-port=25565\n")
        drifted = self.tree_bytes()
        with patch("apply_config.build_selected_plan", side_effect=AssertionError("implicit rendering")), \
                patch.object(harness, "_java") as java, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(2, harness.main(self.arguments("--authorize-native-runtime", "--check")))
            java.assert_not_called()
        self.assertEqual(drifted, self.tree_bytes())

    def test_candidate_uses_shared_semantics_without_synthetic_admission(self):
        context = self.load().select()
        self.assertFalse(hasattr(context, "admission"))
        self.assertEqual("paper-geyser-nethernet-v1", validate_semantics(context).readiness_adapter)
        self.assertFalse(context.admission_path.exists())

    def test_same_or_nested_source_scratch_refuses(self):
        for source, scratch_root in ((self.root, self.scratch), (self.scratch, self.scratch),
                                     (self.source, self.base)):
            with self.subTest(source=source), self.assertRaises(VerificationError):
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
        self.source_catalog["entry"]["java_target"] = "127.0.0.1:35565"
        write_json(self.source / "settings/instances.json", self.source_catalog)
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
                    self.catalog["backup"]["targets"] = [str(self.source / "backups")]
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
        self.source_catalog["backup"]["targets"] = [str(self.scratch)]
        write_json(self.source / "settings/instances.json", self.source_catalog)
        with self.assertRaisesRegex(VerificationError, "overlaps source"):
            self.load()

    def test_source_and_candidate_require_v2_without_scratch_writes(self):
        for root, catalog in ((self.source, self.source_catalog), (self.root, self.catalog)):
            path = root / "settings/instances.json"
            original = path.read_bytes()
            for version in (None, 1):
                if version is None:
                    path.unlink()
                else:
                    write_json(path, {**catalog, "schema_version": version})
                before = self.tree_bytes()
                with self.subTest(root=root, version=version), self.assertRaisesRegex(VerificationError, "migrat|version|catalog"):
                    self.load()
                self.assertEqual(before, self.tree_bytes())
                path.write_bytes(original)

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
        from tooling_provenance import validate_tooling, validate_tooling_current
        tooling = validate_tooling(json.loads((snapshot / "provenance/tooling.json").read_bytes()))
        validate_tooling_current(harness.TOOLING_REPOSITORY, tooling)
        self.assertEqual(tooling.revision, metadata["implementation_revision"])
        catalog = json.loads((snapshot / "provenance/catalog.json").read_text())
        self.assertEqual(self.catalog["entry"], catalog["entry"])
        settings = json.loads((snapshot / "provenance/settings.json").read_text())
        self.assertEqual("env:UNSET_INSTANCE_TEST_SECRET", settings["values"]["MANAGEMENT_SERVER_SECRET"])
        self.assertNotIn("GEYSER_ADVERTISE_ADDRESS", settings["values"])
        self.load()  # This tool can resume its own non-admitted output tree.

    def test_candidate_always_fresh_without_retention_and_discloses_unapplied_policy(self):
        self.catalog["backup"].update(keep=1, cold_start={"enabled": False, "min_interval_minutes": 999})
        self.save_catalog()
        deployment = self.load()
        services = harness.CandidateServices(deployment)
        prepared = services.prepare(deployment, None, None, execute_java=False)
        self.assertTrue(services.cold_backup_enabled(prepared.context))
        with Lease(root_lease_path(prepared.context.data_dir)) as lease:
            first = services.snapshot(prepared, lease, cold=True)
            second = services.snapshot(prepared, lease, cold=True)
        self.assertNotEqual(first, second)
        for raw in first + second:
            snapshot = Path(raw)
            self.assertTrue((snapshot / "COMPLETE").exists())
            metadata = json.loads((snapshot / "candidate-snapshot.json").read_text())
            self.assertEqual(self.catalog["backup"], metadata["declared_backup_policy"])
            self.assertEqual({"always_fresh": True, "retention_applied": False,
                              "cold_start_applied": False}, metadata["policy_application"])

    def test_candidate_optional_required_and_primary_mirror_outcomes(self):
        self.catalog["backup"]["targets"] = ["backups", "mirror"]
        self.save_catalog()
        for required, failed_index in ((False, 1), (True, 1), (False, 0)):
            self.catalog["backup"]["require_all"] = required
            self.save_catalog()
            deployment = self.load()
            services = harness.CandidateServices(deployment)
            prepared = services.prepare(deployment, None, None, execute_java=False)
            original = services._copy_snapshot
            def copy(prepared, base, files, directories):
                if base == prepared.context.backup_bases[failed_index]:
                    raise OSError("injected mirror failure")
                return original(prepared, base, files, directories)
            with self.subTest(required=required, failed_index=failed_index), \
                    Lease(root_lease_path(prepared.context.data_dir)) as lease, \
                    patch.object(services, "_copy_snapshot", side_effect=copy), contextlib.redirect_stderr(io.StringIO()):
                if required or failed_index == 0:
                    with self.assertRaisesRegex(VerificationError, "candidate snapshot failed"):
                        services.snapshot(prepared, lease, required=True)
                else:
                    paths = services.snapshot(prepared, lease, required=True)
                    self.assertEqual(1, len(paths))
                    self.assertTrue((Path(paths[0]) / "COMPLETE").exists())

    def test_candidate_outgoing_copy_keeps_captured_policy_and_refuses_later_launch(self):
        deployment = self.load()
        services = harness.CandidateServices(deployment)
        prepared = services.prepare(deployment, None, None, execute_java=False)
        self.catalog["backup"]["targets"] = ["new-backups"]
        self.save_catalog()
        with Lease(root_lease_path(prepared.context.data_dir)) as lease:
            paths = services.snapshot(prepared, lease, required=True)
        self.assertEqual(prepared.context.backup_bases[0] / "legacy", Path(paths[0]).parent)
        self.assertFalse((self.root / "new-backups").exists())
        with self.assertRaisesRegex(VerificationError, "changed"):
            services.revalidate(prepared)
        self.catalog["control_dir"] = "backups/control"
        self.save_catalog()
        with self.assertRaisesRegex(VerificationError, "topology|protected"):
            services.validate_snapshot(prepared)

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

    def test_actual_harness_owner_record_round_trips_reviewed_publication(self):
        """Real owner/state output with a helper workload; never native admission."""
        import admission
        from instance_guard import bind_identity
        from tests.test_instance_lifecycle import HELPER, Ready

        deployment = self.load()
        services = harness.CandidateServices(deployment)
        original_spawn = services.spawn
        def spawn(prepared, leases):
            workload = replace(prepared, argv=(sys._base_executable, "-B", str(HELPER),
                                              "child", str(prepared.context.data_dir)))
            return original_spawn(workload, leases)
        services.spawn = spawn
        services.readiness = lambda context, child: Ready(child)
        with patch.object(harness, "_java"), patch("instance_inspect.assert_no_foreign_game"):
            owner = harness.AcceptanceOwner(deployment, services).acquire()
            try:
                self.assertEqual(0, owner.execute("run")["code"])
                generation = owner.prepared.generation
                identity = owner.child.identity
                self.assertEqual(0, owner.execute("stop")["code"])
                self.assertFalse(alive(identity))
            finally:
                if owner.child is not None:
                    owner.execute("stop")
                owner.close()
            observation_path = deployment.control_dir / "native-observations.json"
            record = json.loads(observation_path.read_bytes())
            self.assertEqual("STOPPED", record["observations"][-1]["phase"])
            self.assertEqual(generation, record["observations"][-1]["generation"])
            self.assertEqual(record["candidate"]["instance_id"], record["observations"][-1]["instance"])
            self.assertFalse(record["observation_failed"])
            # Copy this complete synthetic candidate's exact profile into a separate
            # stopped registered target; real deployments must use reviewed gameplay.
            target = self.base / "publication-target"
            target.mkdir()
            catalog = fixture(target, render_native=False)
            shutil.copytree(self.profile, target / "profiles/test")
            catalog["instances"]["legacy"]["profile"] = "profiles/test"
            write_json(target / "settings/instances.json", catalog)
            selected = harness.load_deployment(target).select(for_start=False)
            with Lease(root_lease_path(selected.data_dir)):
                bind_identity(selected)
            original_report = self.base / "original-review.md"
            original_report.write_bytes(b"Synthetic lifecycle integration; no gameplay evidence.\n")
            staged = selected.profile_dir / "evidence/test.md"
            staged.parent.mkdir()
            staged.write_bytes(original_report.read_bytes())
            ref = lambda path: {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            review = {"schema_version": 1, "instance_id": "legacy",
                      "reviewer_statement": "Synthetic helper test only; settings/entry differ in isolated fixture.",
                      "evidence": {category: {"path": staged.relative_to(target).as_posix(),
                                              "sha256": ref(staged)["sha256"]}
                                   for category in harness.EVIDENCE_CATEGORIES},
                      "platforms": [{"platform": record["platform"], "observation": ref(observation_path),
                                     "reports": {category: ref(original_report)
                                                 for category in harness.EVIDENCE_CATEGORIES}}]}
            review_path = self.base / "input.json"
            write_json(review_path, review)
            bundle = self.base / "publication-review"
            prepared = admission.prepare(target, "legacy", review_path, bundle)
            self.assertFalse(selected.admission_path.exists())
            result = admission.publish(target, "legacy", bundle, prepared["reviewed_sha256"])
            self.assertEqual("published", result["status"])

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux owned listener integration")
    def test_real_owner_lease_readiness_ipc_stop_and_pending_evidence(self):
        with contextlib.ExitStack() as stack:
            for name, kind in (("java_target", socket.SOCK_STREAM), ("signalling_target", socket.SOCK_STREAM),
                               ("media_target", socket.SOCK_DGRAM)):
                channel = stack.enter_context(socket.socket(socket.AF_INET, kind))
                channel.bind(("127.0.0.1", 0))
                self.catalog["entry"][name] = f"127.0.0.1:{channel.getsockname()[1]}"
        self.save_catalog()
        self.prepare_fixture()
        shutil.copytree(self.root / "server", self.root / "instances/second")
        shutil.copyfile(self.root / "settings/minecraft-server.json", self.root / "settings/second.json")
        self.catalog["instances"]["second"] = dict(self.catalog["instances"]["legacy"],
                                                    directory="instances/second", settings="settings/second.json")
        self.save_catalog()
        deployment = self.load()
        services = harness.CandidateServices(deployment)
        original_spawn = services.spawn
        original_readiness = services.readiness
        # Configure the scratch instance before launching. Real Readiness checks
        # both those installed semantics and the peer's actual owned sockets.
        peer = PEER.replace('if line.strip() == "quit":', 'if line.strip() == "stop":')
        peer = peer.replace("host, mode = sys.argv[1:]", "host, mode = sys.argv[1:3]")
        peer = peer.replace("for channel in (java, signal, media):\n    channel.bind((host, 0))",
                            "for channel, port in zip((java, signal, media), map(int, sys.argv[3:])):\n"
                            "    channel.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
                            "    channel.bind((host, port))")
        peer = peer.replace("for line in sys.stdin:",
                            f"print({PAPER_DONE!r}, flush=True)\nprint({GEYSER_DONE!r}, flush=True)\nfor line in sys.stdin:")

        def spawn(prepared, leases):
            entry = prepared.context.entry
            ports = tuple(str(endpoint.port) for endpoint in
                          (entry.java_target, entry.signalling_target, entry.media_target))
            prepared = replace(prepared, argv=(sys._base_executable, "-B", "-u", "-c", peer,
                                              "127.0.0.1", "valid", *ports))
            return original_spawn(prepared, leases)

        def readiness(context, child):
            ports = json.loads(child.stdout.readline())
            self.assertEqual((context.entry.java_target.port, context.entry.signalling_target.port,
                              context.entry.media_target.port), (ports["java"], ports["signal"], ports["media"]))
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
        self.assertEqual(1, record["schema_version"])
        self.assertEqual("windows" if os.name == "nt" else sys.platform, record["platform"])
        self.assertEqual(1, record["candidate"]["schema_version"])
        self.assertEqual(record["platform"], record["candidate"]["platform"])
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
