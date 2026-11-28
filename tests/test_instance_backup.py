"""Catalog backup contracts exercised against disposable filesystem trees."""

from dataclasses import replace
import json
import hashlib
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests import scratch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import instance_backup as backup
from instance_process import Lease, LeaseBusy, ProcessSafetyError
from instance_context import Endpoint, EntryContract
from backup_policy import decode_backup_policy, policy_document
from tests.test_instance_context import backup_document
from verify_runtime import VerificationError


DEPLOYMENT = "48d4bd9e-bb81-4904-865b-1c255cb26a28"
OTHER_DEPLOYMENT = "88d4bd9e-bb81-4904-865b-1c255cb26a28"


class InstanceBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("instance-backup-"))
        self.server = self.root / "instances/alpha"
        self.settings = self.root / "settings/alpha.json"
        self.profile = self.root / "profiles/paper"
        self.base = self.root / "backups"
        self.mirror = self.root / "mirror disk"
        self.other = self.root / "instances/beta"
        self.other.mkdir(parents=True)
        self.write(self.server / "paper-server.jar", b"runtime excluded")
        self.write(self.server / "world/level.dat", b"native marker")
        self.write(self.server / "world/playerdata/player.dat", b"player alpha")
        self.write(self.settings, b'{"schema_version":1,"values":{"SECRET":"env:UNRESOLVED"}}')
        for name in backup.REQUIRED_SOURCES - {"settings.json"}:
            self.write(self.profile / name, ("source " + name).encode())
        self.write(self.profile / "config/server.properties", b"source template")
        self.sources = {name: self.profile / name for name in backup.REQUIRED_SOURCES}
        self.sources["settings.json"] = self.settings
        self.sources["config/server.properties"] = self.profile / "config/server.properties"
        self.policy = decode_backup_policy(backup_document())
        self.mapping = {"schema_version": 2, "backup": policy_document(self.policy),
                        "backup_resolved_targets": [str(self.base)], "deployment_id": DEPLOYMENT, "instance_id": "alpha",
                        "instance": {"profile": "profiles/paper", "directory": "instances/alpha",
                                     "settings": "settings/alpha.json", "java": "java"}}
        self.provenance = self.capture()
        self.request = backup.SnapshotRequest(
            DEPLOYMENT, "alpha", self.server, (self.base,),
            (self.other, self.settings.parent, self.profile, self.root / "control",
             self.root / "settings/instances.json"), self.provenance, self.policy)
        self.enterContext(patch.dict(os.environ))
        for name in ("ALLOW_ONLINE", "SETTINGS_DIR", "BACKUP_ROOT", "BACKUP_TARGETS"):
            os.environ.pop(name, None)

    def write(self, path, payload):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)

    def capture(self, **overrides):
        arguments = dict(sources=self.sources, generation="generation-a", effective_save="world",
                         argv=("java", "-jar", "paper-server.jar", "--world", "world"),
                         implementation_revision="reviewed-revision", catalog_mapping=self.mapping)
        arguments.update(overrides)
        return backup.capture_provenance(**arguments)

    def configured(self, request=None, **options):
        request = request or self.request
        policy = replace(request.policy, targets=tuple(str(base) for base in request.backup_bases),
                         keep=options.get("keep", request.policy.keep),
                         require_all=options.get("require_all", request.policy.require_all),
                         cold_min_interval_minutes=options.get("min_interval", request.policy.cold_min_interval_minutes))
        operation = "switch" if options.get("required") else "cold" if options.get("min_interval") else "manual"
        mapping = json.loads(dict(request.provenance.files)["catalog.json"])
        mapping.update(backup=policy_document(policy), backup_resolved_targets=[str(base) for base in request.backup_bases])
        files = tuple((name, json.dumps(mapping).encode() if name == "catalog.json" else payload)
                      for name, payload in request.provenance.files)
        return replace(request, policy=policy, operation=operation,
                       provenance=replace(request.provenance, files=files))

    def create(self, request=None, **options):
        return backup.create_snapshot(self.configured(request, **options))

    def run_backup(self, request=None, **options):
        result = self.create(request, **options)
        self.assertTrue(result.success, result.failures)
        return result

    def test_envelope_copies_all_native_saves_plugin_state_and_exact_exclusions(self):
        for name, content in {
            "provenance/level.dat": b"save named provenance",
            "provenance/stats/player.json": b"stats",
            "trial/level.dat": b"inactive save",
            "trial/datapacks/custom.zip": b"save datapack",
            "trial/DIM-1/region/r.0.0.mca": b"nether",
            "trial/session.lock": b"excluded lock",
            "trial/nested/level.dat_old": b"excluded old level",
            "config/paper-global.yml": b"native config",
            "plugins/Geyser-Spigot/config.yml": b"Geyser config",
            "plugins/Geyser-Spigot/cache/skin.bin": b"excluded skin",
            "plugins/SkinsRestorer/cache/skin.bin": b"excluded skin",
            "plugins/Other/cache/state.db": b"nonregenerable database",
            "plugins/Other/nested/runtime.jar": b"excluded jar",
            "plugins/floodgate/key.pem": b"identity key",
            "plugins/plugin.yml": b"root plugin config",
            "plugins/plugin.jar": b"excluded jar",
            "server.properties": b"native shutdown state",
            "ops.json": b"operator state",
            "packs/external.zip": b"excluded pack",
            ".instance-control/state.json": b"excluded IPC token",
        }.items():
            self.write(self.server / name, content)
        snapshot = self.run_backup().paths[0]
        metadata = backup.verify_snapshot(snapshot, deployment_id=DEPLOYMENT, instance_id="alpha")
        self.assertEqual(3, metadata["layout_version"])
        self.assertEqual(b"save named provenance", (snapshot / "data/provenance/level.dat").read_bytes())
        self.assertEqual(b"nonregenerable database", (snapshot / "data/plugins/Other/cache/state.db").read_bytes())
        self.assertEqual(b"identity key", (snapshot / "data/plugins/floodgate/key.pem").read_bytes())
        self.assertEqual(b"native shutdown state", (snapshot / "data/server.properties").read_bytes())
        self.assertTrue((snapshot / "data/trial/datapacks/custom.zip").exists())
        self.assertTrue((snapshot / "data/trial/DIM-1/region/r.0.0.mca").exists())
        for relative in ("paper-server.jar", "trial/session.lock", "trial/nested/level.dat_old",
                         "plugins/Geyser-Spigot/cache", "plugins/SkinsRestorer/cache",
                         "plugins/Other/nested/runtime.jar", "plugins/plugin.jar", "packs", ".instance-control"):
            self.assertFalse((snapshot / "data" / relative).exists(), relative)
        self.assertEqual("env:UNRESOLVED", json.loads((snapshot / "provenance/settings.json").read_text())["values"]["SECRET"])

    def test_generation_provenance_is_frozen_before_git_or_settings_changes(self):
        self.settings.write_text("later settings", encoding="utf-8")
        (self.profile / "config/server.properties").write_text("later template", encoding="utf-8")
        snapshot = self.run_backup(required=True).paths[0]
        metadata = backup.verify_snapshot(snapshot)
        self.assertEqual("generation", metadata["provenance_source"])
        self.assertEqual("generation-a", metadata["generation"])
        self.assertEqual(b"source template", (snapshot / "provenance/config/server.properties").read_bytes())
        self.assertIn(b"env:UNRESOLVED", (snapshot / "provenance/settings.json").read_bytes())
        self.assertEqual({"alpha"}, {json.loads((snapshot / "provenance/catalog.json").read_text())["instance_id"]})

    def test_old_layout3_retired_entry_settings_remain_captured_evidence(self):
        from host_settings import read_host_settings
        retained = {"schema_version": 1, "values": {
            "GEYSER_ADVERTISE_ADDRESS": "old.example.com:34003",
            "MANAGEMENT_SERVER_SECRET": "env:UNRESOLVED_OLD_SECRET"}}
        self.settings.write_text(json.dumps(retained), encoding="utf-8")
        with self.assertRaisesRegex(VerificationError, "GEYSER_ADVERTISE_ADDRESS"):
            read_host_settings(self.settings)
        # Capture/verify the historical envelope without reinterpreting archived
        # source documents as currently usable instance settings.
        old = replace(self.request, provenance=self.capture())
        snapshot = self.run_backup(old).paths[0]
        before = {path.relative_to(snapshot): path.read_bytes()
                  for path in snapshot.rglob("*") if path.is_file()}
        metadata = backup.verify_snapshot(snapshot, deployment_id=DEPLOYMENT, instance_id="alpha")
        self.assertEqual(3, metadata["layout_version"])
        self.assertEqual(retained, json.loads((snapshot / "provenance/settings.json").read_text(encoding="utf-8")))
        self.assertEqual(before, {path.relative_to(snapshot): path.read_bytes()
                                  for path in snapshot.rglob("*") if path.is_file()})

    def test_offline_observation_requires_installed_verification_and_labels_truthfully(self):
        with self.assertRaisesRegex(VerificationError, "requires installed-lock"):
            self.capture(generation=None)
        with self.assertRaisesRegex(VerificationError, "verification failed"):
            self.capture(generation=None, offline_verifier=lambda: False)
        calls = []
        provenance = self.capture(generation=None, offline_verifier=lambda: calls.append("checked"))
        snapshot = self.run_backup(replace(self.request, provenance=provenance)).paths[0]
        metadata = backup.verify_snapshot(snapshot)
        self.assertEqual(["checked"], calls)
        self.assertIsNone(metadata["generation"])
        self.assertEqual("offline-observed", metadata["provenance_source"])

    def test_same_world_name_and_retention_stay_in_selected_instance_namespace(self):
        first = self.run_backup().paths[0]
        self.write(self.other / "paper-server.jar", b"beta runtime")
        self.write(self.other / "world/level.dat", b"beta marker")
        self.write(self.other / "world/playerdata/player.dat", b"player beta")
        mapping = {**self.mapping, "instance_id": "beta"}
        other = replace(self.request, instance_id="beta", server_dir=self.other,
                        protected_paths=(self.server, self.settings.parent, self.profile),
                        provenance=self.capture(catalog_mapping=mapping))
        beta = self.run_backup(other).paths[0]
        latest = self.run_backup(keep=1, required=True).paths[0]
        self.assertFalse(first.exists())
        self.assertTrue(beta.exists())
        self.assertEqual(b"player alpha", (latest / "data/world/playerdata/player.dat").read_bytes())
        self.assertEqual(b"player beta", (beta / "data/world/playerdata/player.dat").read_bytes())

    def test_namespace_claim_is_not_inferred_from_name_and_old_flat_history_survives(self):
        legacy = self.base / "20000101-000000/COMPLETE"
        self.write(legacy, b"historical flat")
        namespace = self.base / "alpha"
        self.write(namespace / "notes.txt", b"unowned")
        with self.assertRaisesRegex(VerificationError, "nonempty unmarked"):
            self.create(self.request)
        self.assertEqual(b"unowned", (namespace / "notes.txt").read_bytes())
        (namespace / "notes.txt").unlink()
        first = self.run_backup().paths[0]
        self.write(namespace / "20000101-000000/COMPLETE", b"flat inside namespace")
        self.write(namespace / "20000101-000000-000000/unknown", b"unknown timestamp")
        self.run_backup(keep=1, required=True)
        self.assertFalse(first.exists())
        self.assertTrue(legacy.exists())
        self.assertTrue((namespace / "20000101-000000/COMPLETE").exists())
        self.assertTrue((namespace / "20000101-000000-000000/unknown").exists())

    def test_other_deployment_and_malformed_owner_refuse_before_freshness(self):
        first = self.run_backup().paths[0]
        marker = self.base / "alpha/OWNER.json"
        for payload in ({"schema_version": 1, "deployment_id": OTHER_DEPLOYMENT, "instance_id": "alpha"},
                        {"schema_version": 1, "deployment_id": DEPLOYMENT, "instance_id": "alpha", "extra": True}):
            marker.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(VerificationError, "belongs to another"):
                self.create(self.request, min_interval=60)
        self.assertTrue(first.exists())

    def test_namespace_os_lock_refuses_even_when_a_recent_snapshot_would_skip(self):
        first = self.run_backup().paths[0]
        with Lease(backup.namespace_lock_path(first.parent)):
            with self.assertRaises(LeaseBusy):
                self.create(self.request, min_interval=60)
        self.assertEqual([first], list(first.parent.glob("*-*-*")))

    def test_switch_is_fresh_and_environment_cannot_override_policy(self):
        first = self.run_backup().paths[0]
        skipped = self.run_backup(min_interval=60)
        self.assertTrue(skipped.skipped)
        self.write(self.server / "world/playerdata/player.dat", b"saved just now")
        fresh = self.run_backup(required=True).paths[0]
        self.assertNotEqual(first, fresh)
        self.assertEqual(b"saved just now", (fresh / "data/world/playerdata/player.dat").read_bytes())
        for name in ("ASP_SKIP_BACKUP", "BACKUP_MIN_INTERVAL", "KEEP", "BACKUP_REQUIRE_ALL"):
            with patch.dict(os.environ, {name: "0"}), self.assertRaisesRegex(VerificationError, name):
                self.create(required=True)

    def test_mirrors_are_independent_and_primary_or_required_failure_is_fatal(self):
        request = replace(self.request, backup_bases=(self.base, self.mirror))
        original = backup._copy_target

        def fail(namespace_to_fail):
            def copy(request, namespace, *arguments):
                if namespace == namespace_to_fail:
                    raise OSError("simulated disk copy failure")
                return original(request, namespace, *arguments)
            return copy

        with patch.object(backup, "_copy_target", side_effect=fail(self.mirror / "alpha")):
            optional = self.create(request, required=True)
            mandatory = self.create(request, required=True, require_all=True)
        self.assertTrue(optional.success)
        self.assertFalse(mandatory.success)
        self.assertEqual(1, len(optional.failures))
        with patch.object(backup, "_copy_target", side_effect=fail(self.base / "alpha")):
            primary_failed = self.create(request)
        self.assertFalse(primary_failed.success)
        self.assertEqual(self.mirror / "alpha", primary_failed.paths[0].parent)
        for result in (optional, mandatory, primary_failed):
            for snapshot in result.paths:
                backup.verify_snapshot(snapshot)

    def test_missing_mirror_forces_copy_despite_recent_primary(self):
        self.run_backup()
        result = self.run_backup(replace(self.request, backup_bases=(self.base, self.mirror)), min_interval=60)
        self.assertFalse(result.skipped)
        self.assertEqual(2, len(result.paths))

    def test_copy_corruption_removes_partial_and_never_prunes_previous_complete(self):
        old = self.run_backup().paths[0]

        def corrupt(source, destination):
            Path(destination).write_bytes(b"incomplete")

        with patch.object(backup.shutil, "copyfile", side_effect=corrupt):
            result = self.create(self.request, keep=1, required=True)
        self.assertFalse(result.success)
        self.assertEqual([old], list(old.parent.glob("*-*-*")))
        backup.verify_snapshot(old)

    def test_complete_marker_is_last_and_manifest_rejects_tampering_extra_or_missing_files(self):
        observed = []
        original = backup._write_new

        def write(path, payload):
            if path.name == "COMPLETE":
                self.assertFalse(path.exists())
                backup.verify_snapshot(path.parent, require_complete=False)
                observed.append("verified-before-complete")
            return original(path, payload)

        with patch.object(backup, "_write_new", side_effect=write):
            snapshot = self.run_backup().paths[0]
        self.assertEqual(["verified-before-complete"], observed)
        player = snapshot / "data/world/playerdata/player.dat"
        player.write_bytes(b"tampered")
        with self.assertRaisesRegex(VerificationError, "checksum mismatch"):
            backup.verify_snapshot(snapshot)
        player.write_bytes(b"player alpha")
        self.write(snapshot / "data/unlisted", b"unlisted")
        with self.assertRaisesRegex(VerificationError, "exact payload"):
            backup.verify_snapshot(snapshot)
        (snapshot / "data/unlisted").unlink()
        (snapshot / "provenance/profile.json").unlink()
        with self.assertRaisesRegex(VerificationError, "exact payload"):
            backup.verify_snapshot(snapshot)

    def test_all_registered_sources_and_control_paths_are_protected_before_any_writes(self):
        for destination in (self.other / "backups", self.settings.parent / "backups",
                            self.profile / "backups", self.root / "control/backups", self.root,
                            self.server / "nested"):
            with self.subTest(destination=destination):
                request = replace(self.request, backup_bases=(self.base, destination))
                with self.assertRaisesRegex(VerificationError, "overlaps protected|recorded backup targets overlap"):
                    self.create(request)
                self.assertFalse(self.base.exists())
        for targets in ((self.base, self.base / "nested"), (self.base, self.base)):
            with self.assertRaisesRegex(VerificationError, "duplicate|recorded backup targets overlap"):
                self.create(replace(self.request, backup_bases=targets))
        self.assertFalse(self.base.exists())

    def test_native_reserved_collisions_and_override_bypasses_refuse_before_writes(self):
        for reserved in ("config", "plugins", "settings", ".instance-control"):
            marker = self.server / reserved / "level.dat"
            self.write(marker, b"native save")
            with self.assertRaisesRegex(VerificationError, "collides"):
                self.create(self.request)
            marker.unlink()
            self.assertFalse(self.base.exists())
        for name in ("ALLOW_ONLINE", "SETTINGS_DIR", "BACKUP_ROOT", "BACKUP_TARGETS"):
            with patch.dict(os.environ, {name: "1"}):
                with self.assertRaisesRegex(VerificationError, "refuse|retired"):
                    self.create(self.request, required=True)
                self.assertFalse(self.base.exists())

    def test_paths_and_source_names_cannot_traverse_or_inject_metadata(self):
        for name in ("../escape", "config/../../escape", "/absolute", "config/CON", "config/a\nline"):
            sources = {**self.sources, name: b"bad"}
            with self.subTest(name=name), self.assertRaises(VerificationError):
                self.capture(sources=sources)
        with self.assertRaisesRegex(VerificationError, "selected catalog"):
            self.capture(catalog_mapping={**self.mapping, "ipc_token": "must not copy"})
        with self.assertRaisesRegex(VerificationError, "different instance"):
            self.create(replace(self.request, instance_id="beta"))
        for instance in ("../escape", "CON", "A", "alpha/other"):
            with self.assertRaises(VerificationError):
                self.create(replace(self.request, instance_id=instance))
        self.assertFalse(self.base.exists())

    def symlink(self, path, destination, directory=True):
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            path.symlink_to(destination, target_is_directory=directory)
        except OSError as error:
            self.skipTest(f"symlinks unavailable: {error}")

    def test_links_in_source_destination_and_lexical_parent_are_refused(self):
        outside = self.root / "outside"
        self.write(outside / "keep", b"keep")
        link = self.root / "linked"
        self.symlink(link, outside)
        for base in (link / "backup", link / ".." / "backup"):
            with self.assertRaisesRegex(VerificationError, "links or junctions|canonical absolute"):
                self.create(replace(self.request, backup_bases=(base,)))
        self.symlink(self.server / "world/foreign", outside)
        with self.assertRaisesRegex(VerificationError, "links or junctions"):
            self.create(self.request)
        self.assertEqual(b"keep", (outside / "keep").read_bytes())
        self.assertFalse(self.base.exists())

    def test_retention_refuses_linked_timestamp_and_leaves_outside_tree_untouched(self):
        first = self.run_backup().paths[0]
        outside = self.root / "outside"
        self.write(outside / "keep", b"keep")
        self.symlink(first.parent / "20000101-000000-000000", outside)
        with self.assertRaisesRegex(VerificationError, "links or junctions"):
            self.create(self.request, keep=1, required=True)
        self.assertTrue(first.exists())
        self.assertEqual(b"keep", (outside / "keep").read_bytes())

    def test_old_partial_history_is_untouched_and_current_cleanup_is_confined(self):
        old = self.run_backup().paths[0]
        partial = old.parent / "20000101-000000-000000"
        self.write(partial / "snapshot.json", json.dumps({"layout_version": 2,
                   "deployment_id": DEPLOYMENT, "instance_id": "alpha"}).encode())
        self.write(partial / "data/unfinished", b"partial")
        self.run_backup(keep=1)
        self.assertTrue(partial.exists())
        with self.assertRaises(VerificationError):
            backup._remove_snapshot(old.parent, self.other, self.request)
        flat = self.root / "flat"
        self.write(flat / "COMPLETE", b"")
        self.write(flat / "snapshot.json", b'{"layout_version":1}')
        with self.assertRaisesRegex(VerificationError, "unknown snapshot layout|layout 3|layout3"):
            backup.verify_snapshot(flat)

    def test_context_adapter_uses_bases_once_and_refuses_implicit_legacy(self):
        context = SimpleNamespace(catalog_path=self.root / "settings/instances.json", world="world",
                                  deployment_id=DEPLOYMENT, instance_id="alpha", data_dir=self.server,
                                  backup_bases=(self.base,), backup_targets=(self.base / "alpha",),
                                  protected_paths=self.request.protected_paths, backup_policy=self.policy)
        request = backup.snapshot_request(context, self.provenance)
        self.assertEqual((self.base,), request.backup_bases)
        self.assertIs(self.policy, request.policy)
        context.catalog_path = None
        with self.assertRaisesRegex(VerificationError, "explicitly adopted"):
            backup.snapshot_request(context, self.provenance)

    def test_context_capture_filters_catalog_and_checks_actual_offline_runtime(self):
        runtime = {"schema_version": 1, "datapack_directories": [], "artifacts": [{
            "id": "paper", "kind": "server", "path": "paper-server.jar", "version": "test",
            "source": "https://example.invalid/paper", "sha256": hashlib.sha256(b"runtime excluded").hexdigest()}]}
        (self.profile / "runtime.lock.json").write_text(json.dumps(runtime), encoding="utf-8")
        context = SimpleNamespace(catalog_path=self.root / "settings/instances.json", world="world",
                                  deployment_id=DEPLOYMENT, instance_id="alpha", data_dir=self.server,
                                  profile_bytes=b"synthesized descriptor", admission_path=self.profile / "admission.json",
                                  runtime_lock_path=self.profile / "runtime.lock.json",
                                  config_lock_path=self.profile / "config.lock.json",
                                  config_dir=self.profile / "config", settings_path=self.settings,
                                  catalog_instance=self.mapping["instance"], backup_policy=self.policy, backup_bases=(self.base,),
                                  entry=EntryContract(Endpoint("127.0.0.1", 25565), Endpoint("::1", 19132),
                                                      Endpoint("127.0.0.1", 19132), "bedrock.example.com:34003"))
        with patch("instance_context.validate_sources"), patch("instance_context.validate_profile_bundle"), patch("instance_context.validate_admission"):
            captured = backup.capture_context_provenance(context, generation=None,
                                                    argv=("java",), implementation_revision="revision")
        documents = dict(captured.files)
        self.assertEqual(b"synthesized descriptor", documents["profile.json"])
        mapping = json.loads(documents["catalog.json"])
        self.assertEqual("[::1]:19132", mapping["entry"]["signalling_target"])
        self.assertNotIn("instances", mapping)
        (self.server / "paper-server.jar").write_bytes(b"drifted runtime")
        with patch("instance_context.validate_sources"), patch("instance_context.validate_profile_bundle"), patch("instance_context.validate_admission"), self.assertRaisesRegex(VerificationError, "differs from its lock"):
            backup.capture_context_provenance(context, generation=None,
                                             argv=("java",), implementation_revision="revision")

    def test_unavailable_mirror_lease_is_reported_without_losing_primary_copy(self):
        request = replace(self.request, backup_bases=(self.base, self.mirror))

        def lease(path):
            if path.parent == self.mirror:
                raise OSError("mirror unavailable")
            return Lease(path)

        with patch.object(backup, "Lease", side_effect=lease):
            result = self.create(request)
        self.assertTrue(result.success)
        self.assertEqual(1, len(result.paths))
        self.assertIn("mirror unavailable", result.failures[0].message)

    def test_permission_failure_never_publishes_complete_or_prunes_good_snapshot(self):
        previous = self.run_backup().paths[0]
        original = backup.protect

        def protect(path):
            if path.name == "player.dat":
                raise ProcessSafetyError("operator-only ACL unavailable")
            return original(path)

        with patch.object(backup, "protect", side_effect=protect):
            result = self.create(self.request, keep=1, required=True)
        self.assertFalse(result.success)
        self.assertIn("operator-only ACL", result.failures[0].message)
        self.assertEqual([previous], list(previous.parent.glob("*-*-*")))

    @unittest.skipIf(os.name == "nt", "POSIX permission mode proof")
    def test_namespace_and_sensitive_payloads_are_operator_only(self):
        snapshot = self.run_backup().paths[0]
        for directory in (snapshot.parent, snapshot, snapshot / "data", snapshot / "provenance"):
            self.assertEqual(0o700, directory.stat().st_mode & 0o777)
        for path in (snapshot.parent / "OWNER.json", snapshot / "snapshot.json",
                     snapshot / "data/world/playerdata/player.dat", snapshot / "provenance/settings.json"):
            self.assertEqual(0o600, path.stat().st_mode & 0o777)

    def test_direct_copy_options_and_hashed_policy_must_match_capture(self):
        for options in ({"keep": 1}, {"require_all": True}, {"min_interval": 60}, {"required": True}):
            with self.subTest(options=options), self.assertRaisesRegex(VerificationError, "differs"):
                backup.create_snapshot(self.request, **options)
            self.assertFalse(self.base.exists())
        with self.assertRaisesRegex(VerificationError, "policy|targets"):
            backup.create_snapshot(replace(self.request, policy=replace(self.policy, keep=1)))
        self.assertFalse(self.base.exists())

    def rewrite_evidence(self, snapshot, *, mapping=None, metadata=None):
        document = json.loads((snapshot / "snapshot.json").read_text())
        if mapping is not None:
            payload = json.dumps(mapping).encode()
            (snapshot / "provenance/catalog.json").write_bytes(payload)
            document["source_sha256"]["catalog.json"] = hashlib.sha256(payload).hexdigest()
        document.update(metadata or {})
        (snapshot / "snapshot.json").write_text(json.dumps(document))
        manifest = "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {name}\n"
                           for name, path in sorted(backup._payload_files(snapshot).items()))
        (snapshot / "manifest.sha256").write_text(manifest)

    def test_archived_policy_verification_does_not_probe_recorded_windows_or_missing_disks(self):
        snapshot = self.run_backup().paths[0]
        mapping = json.loads((snapshot / "provenance/catalog.json").read_text())
        for target in ("Z:/Unavailable/Backups", "/unavailable/disconnected/backups"):
            mapping["backup_resolved_targets"] = [target]
            self.rewrite_evidence(snapshot, mapping=mapping)
            backup.verify_snapshot(snapshot)
        mapping["backup"]["keep"] = True
        self.rewrite_evidence(snapshot, mapping=mapping)
        with self.assertRaisesRegex(VerificationError, "keep"):
            backup.verify_snapshot(snapshot)

    def test_old_unknown_and_foreign_history_has_no_freshness_or_retention_credit(self):
        old = self.run_backup().paths[0]
        self.rewrite_evidence(old, metadata={"layout_version": 2})
        namespace = old.parent
        unknown = namespace / "20000101-000000-000000"
        self.write(unknown / "snapshot.json", b"not identifiable JSON")
        self.write(unknown / "COMPLETE", b"")
        fresh = self.run_backup(min_interval=60, keep=1)
        self.assertFalse(fresh.skipped)
        self.assertTrue(old.exists())
        foreign = fresh.paths[0]
        self.rewrite_evidence(foreign, metadata={"deployment_id": OTHER_DEPLOYMENT})
        latest = self.run_backup(min_interval=60, keep=1)
        self.assertFalse(latest.skipped)
        self.assertTrue(old.exists() and foreign.exists() and unknown.exists())
        another = self.run_backup(keep=1)
        self.assertFalse(latest.paths[0].exists())
        self.assertTrue(old.exists() and foreign.exists() and unknown.exists())
        backup.verify_snapshot(another.paths[0])

    def test_invalid_recognized_current_snapshot_refuses_before_pruning_or_copying(self):
        old = self.run_backup().paths[0]
        (old / "data/world/level.dat").write_bytes(b"corrupted")
        before = set(old.parent.iterdir())
        with self.assertRaisesRegex(VerificationError, "checksum"):
            self.create(keep=1)
        self.assertEqual(before, set(old.parent.iterdir()))


if __name__ == "__main__":
    unittest.main()
