"""Deployment policy, dispatch and capture boundaries with disposable fixtures."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import FrozenInstanceError, replace
import io
import json
import os
import shutil
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tests import scratch
from tests.test_instance_context import fixture, write_admission, write_json, backup_document

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import backup_instance as gateway
import backup_policy as policy
import instance_backup as snapshots
import instance_context as contexts
import instance_lifecycle as lifecycle
import instance_guard as guards
import serverctl
from host_settings import read_host_settings
from instance_process import Lease, LeaseBusy, ProcessSafetyError, deployment_lease_path, root_lease_path
from verify_runtime import VerificationError

RETIRED = ("KEEP", "BACKUP_REQUIRE_ALL", "BACKUP_MIN_INTERVAL", "ASP_SKIP_BACKUP",
           "ALLOW_ONLINE", "SETTINGS_DIR", "BACKUP_ROOT", "BACKUP_TARGETS")


class PolicyTests(unittest.TestCase):
    def test_decoder_is_pure_immutable_and_preserves_target_order(self):
        document = backup_document(targets=["missing local disk", "E:/Unavailable"])
        with patch.object(Path, "resolve", side_effect=AssertionError("disk lookup")), \
                patch.object(Path, "exists", side_effect=AssertionError("disk lookup")):
            decoded = policy.decode_backup_policy(document)
            self.assertEqual(document, policy.policy_document(decoded))
        document["targets"].append("later")
        self.assertEqual(("missing local disk", "E:/Unavailable"), decoded.targets)
        with self.assertRaises(FrozenInstanceError):
            decoded.keep = 1
        self.assertNotEqual(policy.policy_fingerprint(decoded, ("/a", "/b")),
                            policy.policy_fingerprint(decoded, ("/b", "/a")))

    def test_all_leaf_fields_and_native_types_are_required(self):
        good = backup_document()
        cases = [None, [], {}, {**good, "extra": True}]
        cases += [{key: value for key, value in good.items() if key != missing} for missing in good]
        for keep in (True, 0, -1, 1.0, "5"):
            cases.append({**good, "keep": keep})
        for targets in ([], "backups", [""], [" "], [1], ["env:TARGET"], ["${TARGET}"], ["bad\npath"]):
            cases.append({**good, "targets": targets})
        for value in (0, "false", None):
            cases.extend(({**good, "require_all": value},
                          {**good, "cold_start": {"enabled": value, "min_interval_minutes": 0}}))
        for interval in (True, -1, 0.1, "60"):
            cases.append({**good, "cold_start": {"enabled": True, "min_interval_minutes": interval}})
        cases.extend({**good, "cold_start": value} for value in ({}, {"enabled": True},
                     {"min_interval_minutes": 0}, {"enabled": True, "min_interval_minutes": 0, "extra": 1}))
        for document in cases:
            with self.subTest(document=document), self.assertRaises(VerificationError):
                policy.decode_backup_policy(document)

    def test_retired_environment_rejects_zero_but_empty_is_inert(self):
        with patch.dict(os.environ, {}, clear=True):
            for name in RETIRED:
                for value in ("0", "1"):
                    with patch.dict(os.environ, {name: value}), self.assertRaisesRegex(VerificationError, name):
                        policy.reject_backup_environment()
                with patch.dict(os.environ, {name: ""}):
                    policy.reject_backup_environment()

    def test_only_cold_operation_uses_interval_and_switch_is_mandatory(self):
        decoded = policy.decode_backup_policy(backup_document(cold_start={"enabled": False, "min_interval_minutes": 999}))
        for operation in ("manual", "switch"):
            options = policy.snapshot_options(decoded, operation)
            self.assertEqual(0, options["min_interval"])
            self.assertEqual(operation == "switch", options["required"])
        self.assertEqual(999, policy.snapshot_options(decoded, "cold")["min_interval"])


class DeploymentPolicyTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("deployment-policy-"))
        self.catalog = fixture(self.root)
        self.enterContext(patch.dict(os.environ))
        for name in RETIRED:
            os.environ.pop(name, None)

    def save(self):
        write_json(self.root / "settings/instances.json", self.catalog)

    def select(self):
        return contexts.load_deployment(self.root).select(for_start=False)

    def register(self, selected):
        with Lease(root_lease_path(selected.data_dir)):
            guards.bind_identity(selected)

    def test_v1_missing_policy_and_duplicate_policy_fields_refuse(self):
        for document in ({**self.catalog, "schema_version": 1},
                         {key: value for key, value in self.catalog.items() if key != "backup"}):
            write_json(self.root / "settings/instances.json", document)
            with self.assertRaisesRegex(VerificationError, "version|backup|migrat|catalog"):
                contexts.load_deployment(self.root)
        text = json.dumps(self.catalog).replace('"keep": 5', '"keep": 5, "keep": 5')
        (self.root / "settings/instances.json").write_text(text)
        with self.assertRaises(VerificationError):
            contexts.load_deployment(self.root)
        self.assertFalse((self.root / "var").exists())

    def test_instance_settings_backup_is_not_a_second_policy(self):
        path = self.root / "settings/minecraft-server.json"
        document = json.loads(path.read_text())
        document["backup"] = {"targets": ["backups"]}
        write_json(path, document)
        with self.assertRaisesRegex(VerificationError, "backup|migrat"):
            read_host_settings(path)
        with self.assertRaises(VerificationError):
            contexts.load_deployment(self.root)

    def test_instances_share_one_frozen_policy_and_distinct_namespaces(self):
        profile = self.root / "profiles/other"
        write_json(profile / "profile.json", contexts.baseline_profile())
        write_json(self.root / "settings/other.json", {"schema_version": 1, "values": {}})
        self.catalog["instances"]["other"] = {"profile": "profiles/other", "directory": "instances/other",
            "settings": "settings/other.json", "java": "java"}
        self.save()
        deployment = contexts.load_deployment(self.root)
        for selected in deployment.instances.values():
            self.assertIs(deployment.backup_policy, selected.backup_policy)
            self.assertEqual(deployment.backup_bases, selected.backup_bases)
            self.assertEqual((self.root / "backups" / selected.instance_id,), selected.backup_targets)

    def test_every_policy_field_drifts_before_real_preflight_or_same_selection(self):
        write_admission(self.root)
        old = contexts.load_deployment(self.root)
        prepared = lifecycle.Prepared(old.select(), (), "generation", None, None, None)
        changes = [{"targets": ["other-backups"]}, {"keep": 1}, {"require_all": True},
                   {"cold_start": {"enabled": False, "min_interval_minutes": 60}},
                   {"cold_start": {"enabled": True, "min_interval_minutes": 0}}]
        for change in changes:
            self.catalog["backup"] = backup_document(**change)
            self.save()
            with self.subTest(change=change), patch.object(lifecycle, "preflight") as preflight:
                with self.assertRaisesRegex(VerificationError, "changed|restart"):
                    lifecycle.Services().prepare(old, "legacy", None)
                with self.assertRaisesRegex(VerificationError, "changed|restart"):
                    lifecycle.Services().revalidate(prepared)
                preflight.assert_not_called()
            with self.assertRaisesRegex(VerificationError, "changed"):
                contexts.validate_sources(old.instances["legacy"])

    def test_captured_snapshot_permits_policy_only_drift_but_not_topology_reuse(self):
        selected = self.select()
        self.catalog["backup"]["targets"] = ["new-backups"]
        self.catalog["backup"]["keep"] = 1
        self.save()
        self.assertEqual(selected.data_dir, contexts.validate_snapshot_layout(selected).data_dir)
        self.catalog["control_dir"] = "backups/control"
        self.save()
        with self.assertRaisesRegex(VerificationError, "topology|protected"):
            contexts.validate_snapshot_layout(selected)
        self.assertFalse((self.root / "backups").exists())

    def test_actual_cli_status_stop_ignore_broken_policy_settings_and_environment(self):
        self.catalog["backup"] = {"invalid": True}
        self.save()
        (self.root / "settings/minecraft-server.json").write_text("broken settings")
        received = []
        def status(reference):
            received.append(reference)
            return {"code": 0, "status": {"phase": "STOPPED"}}
        def request(reference, action, *args):
            received.append(reference)
            self.assertEqual("stop", action)
            return {"code": 0}
        with patch.object(serverctl, "REPOSITORY", self.root), patch.object(serverctl, "_status", side_effect=status), \
                patch.object(serverctl, "request", side_effect=request), patch.object(serverctl, "load_deployment", side_effect=AssertionError("full loader")), \
                patch.dict(os.environ, {name: "invalid" for name in RETIRED}), redirect_stdout(io.StringIO()):
            self.assertEqual(0, serverctl.main(["status"]))
            self.assertEqual(0, serverctl.main(["stop"]))
        self.assertEqual(2, len(received))
        for reference in received:
            self.assertEqual(self.root / self.catalog["control_dir"], reference.control_dir)
            self.assertEqual(self.catalog["deployment_id"], reference.deployment_id)
        for version in (1, None):
            path = self.root / "settings/instances.json"
            if version is None:
                path.unlink()
            else:
                write_json(path, {**self.catalog, "schema_version": version})
            with self.assertRaises(VerificationError):
                contexts.load_control_reference(self.root)

    def test_manual_fresh_context_observes_consistent_settings_but_refuses_binding_drift(self):
        selected = self.select()
        self.register(selected)
        path = selected.settings_path
        settings = json.loads(path.read_text())
        settings["resource_packs"]["worlds"]["trials"] = None
        write_json(path, settings)
        current = gateway._fresh_manual_context(selected)
        self.assertIn("trials", current.settings_document["resource_packs"]["worlds"])
        self.assertNotIn("trials", selected.settings_document["resource_packs"]["worlds"])
        self.catalog["instances"]["legacy"]["java"] = str(self.root / "different-java")
        self.save()
        with self.assertRaisesRegex(VerificationError, "declaration|restart"):
            gateway._fresh_manual_context(selected)

    def test_status_refuses_live_ipc_when_owner_state_is_missing(self):
        control = contexts.load_control_reference(self.root)
        owner = {"pid": 123, "created": "fixture", "platform": "linux"}
        write_json(control.control_dir / "ipc.json", {"schema_version": 1, "port": 12345,
                   "token": "fixture", "owner": owner, "owner_generation": "generation"})
        self.catalog["backup"] = {"broken": True}
        self.save()
        output, error = io.StringIO(), io.StringIO()
        with patch.object(serverctl, "REPOSITORY", self.root), \
                patch.object(gateway, "alive", return_value=True), \
                patch.object(serverctl, "request") as request, \
                redirect_stdout(output), redirect_stderr(error):
            self.assertEqual(2, serverctl.main(["status"]))
        request.assert_not_called()
        self.assertIn("incomplete or inconsistent", error.getvalue())
        self.assertNotIn("STOPPED", output.getvalue())

    def test_status_refuses_surviving_child_when_owner_and_launch_record_are_absent(self):
        control = contexts.load_control_reference(self.root)
        owner = {"pid": 123, "created": "old-owner", "platform": "linux"}
        child = {"pid": 456, "created": "live-child", "platform": "linux"}
        write_json(control.control_dir / "state.json", {"owner": owner,
                   "owner_generation": "generation", "deployment_id": control.deployment_id,
                   "phase": "RUNNING", "child": child})
        output, error = io.StringIO(), io.StringIO()
        with patch.object(serverctl, "REPOSITORY", self.root), \
                patch.object(gateway, "alive", side_effect=lambda identity: identity == child), \
                redirect_stdout(output), redirect_stderr(error):
            self.assertEqual(2, serverctl.main(["status"]))
        self.assertIn("child remains alive", error.getvalue())
        self.assertNotIn("STOPPED", output.getvalue())

    def test_dispatch_live_owner_uses_ipc_before_any_root_or_deployment_lease(self):
        selected = self.select()
        response = {"code": 2, "message": "policy changed"}
        with patch.object(gateway, "_live_owner", return_value=True), \
                patch.object(lifecycle, "request", return_value=response) as request, \
                patch.object(gateway, "Lease", side_effect=AssertionError("client lease before IPC")), \
                patch.object(gateway, "perform_offline_backup") as copy:
            self.assertIs(response, gateway.dispatch_backup(selected))
            request.assert_called_once_with(selected, "backup", "legacy")
            copy.assert_not_called()
        with patch.object(gateway, "_live_owner", return_value=True), \
                patch.object(lifecycle, "request", side_effect=OSError("unreachable")), \
                patch.object(gateway, "perform_offline_backup") as copy:
            with self.assertRaisesRegex(OSError, "unreachable"):
                gateway.dispatch_backup(selected)
            copy.assert_not_called()

    def test_offline_dispatch_holds_deployment_then_root_through_copy(self):
        selected = self.select()
        order = []
        real_lease = Lease
        def reserve(path):
            order.append(path)
            return real_lease(path)
        def copy(context, root_lease, deployment_lease, *, tooling):
            self.assertTrue(root_lease.held and deployment_lease.held)
            self.assertIsNotNone(tooling)
            for path in (deployment_lease_path(context.control_dir), root_lease_path(context.data_dir)):
                with self.assertRaises(LeaseBusy):
                    real_lease(path).acquire()
            return SimpleNamespace(success=True, paths=(), failures=())
        with patch.object(gateway, "Lease", side_effect=reserve), patch.object(gateway, "perform_offline_backup", side_effect=copy):
            self.assertEqual(0, gateway.dispatch_backup(selected)["code"])
        self.assertEqual([deployment_lease_path(selected.control_dir), root_lease_path(selected.data_dir)], order)
        with Lease(deployment_lease_path(selected.control_dir)), patch.object(gateway, "perform_offline_backup") as copy:
            with self.assertRaises(LeaseBusy):
                gateway.dispatch_backup(selected)
            copy.assert_not_called()

    def test_incomplete_owner_evidence_refuses_instead_of_direct_copy(self):
        selected = self.select()
        owner = {"pid": 123, "created": "fixture", "platform": "linux"}
        write_json(selected.control_dir / "state.json", {"owner": owner, "owner_generation": "g", "child": None})
        with patch.object(gateway, "alive", return_value=True), patch.object(gateway, "perform_offline_backup") as copy:
            with self.assertRaisesRegex(ProcessSafetyError, "incomplete|inconsistent"):
                gateway.dispatch_backup(selected)
            copy.assert_not_called()
        write_json(selected.control_dir / "ipc.json", {"owner": owner, "owner_generation": "different"})
        with patch.object(gateway, "alive", return_value=True), self.assertRaises(ProcessSafetyError):
            gateway.dispatch_backup(selected)

    def test_all_manual_entrypoints_share_dispatch_and_reject_client_env(self):
        calls = []
        def dispatch(context):
            calls.append(context)
            return {"code": 0, "message": []}
        with patch.object(gateway, "dispatch_backup", side_effect=dispatch), \
                patch.object(gateway, "REPOSITORY", self.root), patch.object(serverctl, "REPOSITORY", self.root), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(0, gateway.main(["--instance", "legacy"]))
            self.assertEqual(0, gateway.main([str(self.root / "server")]))
            self.assertEqual(0, serverctl.main(["backup", "legacy"]))
            with patch.dict(os.environ, {"KEEP": "0"}):
                self.assertNotEqual(0, gateway.main(["--instance", "legacy"]))
                self.assertNotEqual(0, serverctl.main(["backup", "legacy"]))
        self.assertEqual(3, len(calls))
        self.assertTrue(all(context == calls[0] for context in calls))

    def test_direct_manual_copy_requires_both_held_canonical_leases(self):
        selected = self.select()
        with self.assertRaisesRegex(VerificationError, "held deployment"):
            gateway.perform_offline_backup(selected, Lease(root_lease_path(selected.data_dir)),
                                            Lease(deployment_lease_path(selected.control_dir)))
        self.assertFalse((self.root / "backups").exists())

    def test_unregistered_manual_backup_refuses_before_source_capture(self):
        selected = self.select()
        self.assertIsNone(guards.registered_context(selected.data_dir))
        with patch.object(snapshots, "capture_context_provenance") as capture, \
                self.assertRaisesRegex(VerificationError, "adopted offline"):
            gateway.dispatch_backup(selected)
        capture.assert_not_called()
        self.assertFalse((self.root / "backups").exists())

    def test_manual_backup_captures_fresh_stopped_settings_as_one_observation(self):
        selected = self.select()
        self.register(selected)
        write_admission(self.root)
        (selected.data_dir / "paper-server.jar").write_bytes(b"disposable runtime")
        document = json.loads(selected.settings_path.read_text())
        document["resource_packs"]["worlds"]["new-world"] = None
        write_json(selected.settings_path, document)
        with Lease(deployment_lease_path(selected.control_dir)) as deployment_lease, \
                Lease(root_lease_path(selected.data_dir)) as root_lease, \
                patch.object(snapshots, "verify", return_value=[]):
            result = gateway.perform_offline_backup(selected, root_lease, deployment_lease)
        self.assertTrue(result.success, result.failures)
        metadata = snapshots.verify_snapshot(result.paths[0])
        self.assertEqual("offline-observed", metadata["provenance_source"])
        copied = json.loads((result.paths[0] / "provenance/settings.json").read_text())
        self.assertEqual(document, copied)

    def test_manual_source_edit_during_capture_cannot_publish_complete(self):
        selected = self.select()
        self.register(selected)
        write_admission(self.root)
        (selected.data_dir / "paper-server.jar").write_bytes(b"disposable runtime")
        original = snapshots.capture_context_provenance
        captures = []
        def capture(context, **kwargs):
            result = original(context, **kwargs)
            captures.append(result)
            if len(captures) == 1:
                document = json.loads(context.settings_path.read_text())
                document["resource_packs"]["worlds"]["changed-during-capture"] = None
                write_json(context.settings_path, document)
            return result
        with Lease(deployment_lease_path(selected.control_dir)) as deployment_lease, \
                Lease(root_lease_path(selected.data_dir)) as root_lease, \
                patch.object(snapshots, "verify", return_value=[]), \
                patch.object(snapshots, "capture_context_provenance", side_effect=capture):
            with self.assertRaisesRegex(VerificationError, "changed"):
                gateway.perform_offline_backup(selected, root_lease, deployment_lease)
        self.assertEqual(1, len(captures))
        self.assertFalse((self.root / "backups").exists())

    def test_real_snapshot_after_safe_policy_edit_uses_capture_then_revalidation_refuses(self):
        write_admission(self.root)
        selected = contexts.load_deployment(self.root).select()
        (selected.data_dir / "paper-server.jar").write_bytes(b"disposable runtime")
        captured = snapshots.capture_context_provenance(selected, generation="running-a",
                    argv=(selected.java, "-jar", "paper-server.jar"), implementation_revision="fixture")
        prepared = lifecycle.Prepared(selected, captured.argv, "running-a", None, captured, None)
        original_sources = dict(captured.files)
        (self.root / "reports/fixture.md").write_bytes(b"later report must not relabel the generation")
        (self.root / "scripts/serverctl.py").write_bytes(b"# later tools must not relabel the generation")
        self.catalog["backup"] = backup_document(targets=["different-backups"], keep=1)
        self.save()
        with Lease(root_lease_path(selected.data_dir)) as root_lease:
            result = lifecycle.Services().snapshot(prepared, root_lease, required=True)
        self.assertEqual(1, len(result))
        self.assertEqual(self.root / "backups/legacy", Path(result[0]).parent)
        mapping = json.loads((Path(result[0]) / "provenance/catalog.json").read_text())
        self.assertEqual(5, mapping["backup"]["keep"])
        for name in ("deployment.json", "tooling.json", "admission.json",
                     *(name for name in original_sources if name.startswith("evidence/"))):
            self.assertEqual(original_sources[name], (Path(result[0]) / "provenance" / name).read_bytes())
        metadata = snapshots.verify_snapshot(Path(result[0]))
        self.assertEqual(captured.implementation_revision, metadata["implementation_revision"])
        self.assertFalse((self.root / "different-backups").exists())
        with patch.object(lifecycle, "preflight") as preflight, self.assertRaisesRegex(VerificationError, "changed|restart"):
            lifecycle.Services().revalidate(prepared)
        preflight.assert_not_called()

    def test_real_owner_same_selection_policy_edit_does_not_stop_live_helper(self):
        from tests.test_instance_lifecycle import HelperServices, HELPER
        from instance_process import alive
        write_admission(self.root)
        deployment = contexts.load_deployment(self.root)
        class Services(HelperServices):
            initialize_tooling = lifecycle.Services.initialize_tooling
            prepare = lifecycle.Services.prepare
            revalidate = lifecycle.Services.revalidate
        services = Services()
        def prepare(context, owned=None, *, tooling=None):
            return lifecycle.Prepared(context, (sys._base_executable, "-B", str(HELPER), "child", str(context.data_dir)),
                                      str(uuid.uuid4()), "fixture", None, None)
        with patch.object(lifecycle, "preflight", side_effect=prepare):
            owner = lifecycle.Owner(deployment, services).acquire()
            try:
                result = owner.execute("run", "legacy")
                self.assertEqual(0, result["code"], result)
                child = owner.child.identity
                self.catalog["backup"]["keep"] = 1
                self.save()
                result = owner.execute("switch", "legacy")
                self.assertEqual(2, result["code"], result)
                self.assertTrue(alive(child))
                self.assertEqual("RUNNING", owner.phase)
                self.assertNotIn(("snapshot", "legacy"), services.events)
            finally:
                owner.execute("stop")
                owner.close()

    def test_stopped_b_backup_uses_live_a_owner_and_broken_policy_still_stops_via_cli(self):
        from tests.test_instance_lifecycle import HelperServices
        from instance_process import alive
        write_admission(self.root)
        profile = self.root / "profiles/second"
        shutil.copytree(self.root / "config", profile / "config")
        for name in ("runtime.lock.json", "config.lock.json"):
            shutil.copyfile(self.root / name, profile / name)
        write_json(profile / "profile.json", contexts.baseline_profile())
        shutil.copytree(self.root / "server", self.root / "instances/second")
        shutil.copyfile(self.root / "settings/minecraft-server.json", self.root / "settings/second.json")
        self.catalog["instances"]["second"] = {"profile": "profiles/second", "directory": "instances/second",
            "settings": "settings/second.json", "java": str(self.root / "jdk/bin/java")}
        self.save()
        deployment = contexts.load_deployment(self.root)
        second = deployment.instances["second"]
        self.register(second)
        admission = json.loads(deployment.instances["legacy"].admission_path.read_text())
        admission["profile_sha256"] = second.profile_sha256
        write_json(second.admission_path, admission)
        (second.data_dir / "paper-server.jar").write_bytes(b"disposable runtime")
        class Services(HelperServices):
            initialize_tooling = lifecycle.Services.initialize_tooling
            def prepare(self, *args, **kwargs):
                prepared = super().prepare(*args, **kwargs)
                # Full offline capture/rechecks exceed the normal helper's 30s
                # lifetime on Windows. Keep this actual child bounded while the
                # test, not its wall clock, drives graceful owner shutdown.
                return replace(prepared, argv=(*prepared.argv, "180"))
        owner = lifecycle.Owner(deployment, Services()).acquire()
        server = lifecycle.ControlServer(owner)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            started = owner.execute("run", "legacy")
            self.assertEqual(0, started["code"], started)
            identity = owner.child.identity
            with patch.object(gateway, "REPOSITORY", self.root), patch.object(serverctl, "REPOSITORY", self.root), \
                    patch.object(snapshots, "verify", return_value=[]), redirect_stdout(io.StringIO()):
                self.assertEqual(0, gateway.main([str(second.data_dir)]))
                self.assertTrue(alive(identity))
                self.assertEqual(1, len(list((self.root / "backups/second").glob("*/COMPLETE"))))
                source = self.root / "scripts/serverctl.py"
                original = source.read_bytes()
                source.write_bytes(b"# tooling changed after owner initialization")
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(2, gateway.main(["--instance", "second"]))
                self.assertTrue(alive(identity))
                self.assertEqual(1, len(list((self.root / "backups/second").glob("*/COMPLETE"))))
                source.write_bytes(original)
                self.catalog["backup"]["keep"] = 1
                self.save()
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(2, gateway.main(["--instance", "second"]))
                    self.assertEqual(2, serverctl.main(["backup", "second"]))
                self.assertTrue(alive(identity))
                self.assertEqual(1, len(list((self.root / "backups/second").glob("*/COMPLETE"))))
                self.catalog["backup"] = {"broken": True}
                self.save()
                second.settings_path.write_text("broken settings")
                with patch.dict(os.environ, {"KEEP": "0"}):
                    self.assertEqual(0, serverctl.main(["status"]))
                    self.assertEqual(0, serverctl.main(["stop"]))
                self.assertFalse(alive(identity))
        finally:
            if owner.child is not None:
                owner.execute("stop")
            server.shutdown()
            server.server_close()
            thread.join(5)
            owner.close()

    def test_undeclared_and_nested_raw_writers_refuse_before_new_lease(self):
        for root in (self.root / "undeclared", self.root / "server/plugins/nested"):
            with self.subTest(root=root), self.assertRaisesRegex(VerificationError, "declared|nested"):
                with guards.offline_writer(root, repository=self.root):
                    self.fail("unregistered writer entered")
            self.assertFalse((root / ".instance-control").exists())

    def test_explicit_adoption_preserves_old_root_data_without_granting_admission(self):
        selected = self.select()
        before = (selected.data_dir / "world/level.dat").read_bytes()
        implicit = guards.identity_for(selected)
        implicit.update(deployment_id=str(uuid.uuid5(uuid.NAMESPACE_URL, self.root.as_posix().casefold())),
                        catalog_path=None, control_dir=str(self.root / "var/instance-control"))
        write_json(guards.marker_path(selected.data_dir), implicit)
        guards.adopt_context(selected)
        self.assertEqual(guards.identity_for(selected), json.loads(guards.marker_path(selected.data_dir).read_text()))
        self.assertEqual(before, (selected.data_dir / "world/level.dat").read_bytes())
        self.assertFalse(selected.admission_path.exists())
        self.assertEqual("world", contexts.load_deployment(self.root).select().world)
        with self.assertRaisesRegex(VerificationError, "admission"):
            contexts.validate_admission(selected)


if __name__ == "__main__":
    unittest.main()
