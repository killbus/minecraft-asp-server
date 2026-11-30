"""Deployment policy, dispatch and capture boundaries with disposable fixtures."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import FrozenInstanceError, replace
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tests import scratch
from tests.test_instance_context import fixture, write_json, backup_document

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

    def test_undeclared_and_nested_raw_writers_refuse_before_new_lease(self):
        for root in (self.root / "undeclared", self.root / "server/plugins/nested"):
            with self.subTest(root=root), self.assertRaisesRegex(VerificationError, "declared|nested"):
                with guards.offline_writer(root, repository=self.root):
                    self.fail("unregistered writer entered")
            self.assertFalse((root / ".instance-control").exists())

    def test_explicit_adoption_preserves_old_root_data(self):
        selected = self.select()
        before = (selected.data_dir / "world/level.dat").read_bytes()
        implicit = guards.identity_for(selected)
        implicit.update(deployment_id=str(uuid.uuid5(uuid.NAMESPACE_URL, self.root.as_posix().casefold())),
                        catalog_path=None, control_dir=str(self.root / "var/instance-control"))
        write_json(guards.marker_path(selected.data_dir), implicit)
        guards.adopt_context(selected)
        self.assertEqual(guards.identity_for(selected), json.loads(guards.marker_path(selected.data_dir).read_text()))
        self.assertEqual(before, (selected.data_dir / "world/level.dat").read_bytes())
        self.assertEqual("world", contexts.load_deployment(self.root).select().world)


if __name__ == "__main__":
    unittest.main()
