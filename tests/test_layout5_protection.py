"""Complete layout5 recovery and frozen selected pack/admission boundaries."""

from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

from tests import scratch
from tests.test_backup_recovery import fixture, encoded, DEPLOYMENT
from tests.test_instance_context import fixture as root_fixture, write_admission, write_json
import admission_observation
import backup_recovery
import instance_backup
import instance_context
from backup_policy import decode_backup_policy
from resource_pack_assets import capture_assets, derive_slots
from verify_runtime import VerificationError


class Layout5ProtectionTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("layout5-"))
        self.original = self.root / "original"
        self.sources, self.mapping, self.tooling = fixture(self.original)
        self.server = self.original / "instances/alpha"
        self.store = self.original / "public/packs"
        self.store.mkdir(parents=True)

    def descriptor(self, name, payload):
        (self.store / name).write_bytes(payload)
        return {"asset": name, "url": "https://assets.example.invalid/packs/" + name,
                "sha1": hashlib.sha1(payload).hexdigest()}

    def capture(self, *, policy=None, native=b"", admission="valid", generation="generation-a"):
        sources = dict(self.sources)
        settings = json.loads(sources["settings.json"])
        if policy is not None:
            settings["resource_packs"] = policy
        sources["settings.json"] = encoded(settings)
        (self.original / "settings/alpha.json").write_bytes(sources["settings.json"])
        self.server.joinpath("server.properties").write_bytes(native)
        inventory = capture_assets(self.original, settings, native)
        sources["packs.json"] = encoded(inventory.document)
        recovery = json.loads(sources["recovery.json"])
        recovery["external_assets"] = backup_recovery.external_assets(inventory.document)
        sources["recovery.json"] = encoded(recovery)
        if admission != "valid":
            for name in list(sources):
                if name == "admission.json" or name.startswith("evidence/"):
                    del sources[name]
            raw = None if admission == "absent" else b"malformed retained raw\xff"
            if raw is not None:
                sources["admission.json"] = raw
            sources["admission-observation.json"] = encoded(admission_observation.evaluate_observation(
                raw, {}, sources, platform="windows" if os.name == "nt" else "linux"))
        captured = instance_backup.capture_provenance(sources=sources, generation=generation,
            effective_save="world", argv=("java",), implementation_revision=self.tooling.revision,
            catalog_mapping=self.mapping, offline_verifier=lambda: True,
            packs=inventory, native_properties=native)
        request = instance_backup.SnapshotRequest(DEPLOYMENT, "alpha", self.server,
            (self.original / "backups",), (self.server, self.store), captured,
            decode_backup_policy(self.mapping["backup"]))
        return captured, request

    def test_source_loss_restores_all_selected_local_slots_original_names_and_unadmitted_state(self):
        a, b = b"pack A original", b"pack B inactive"
        policy = {"default": self.descriptor("a.zip", a), "worlds": {
            "inactive": self.descriptor("b.zip", b),
            "shared": self.descriptor("a.zip", a),
            "external": {"url": "https://remote.example.invalid/private.zip?token=private", "sha1": "0" * 40}}}
        self.descriptor("unreferenced.zip", b"not selected")
        # Another instance references a file which the selected backup must not read.
        write_json(self.original / "settings/beta.json", {"schema_version": 1, "values": {},
            "resource_packs": {"default": self.descriptor("other.zip", b"other instance"), "worlds": {}}})
        captured, request = self.capture(policy=policy, admission="absent", generation=None)
        result = instance_backup.create_snapshot(request)
        self.assertTrue(result.success, result.failures)
        snapshot = result.paths[0]
        retained = self.root / "retained" / snapshot.name
        shutil.copytree(snapshot, retained)
        source = self.original.resolve()
        self.assertTrue(source.is_relative_to(self.root.resolve()))
        shutil.rmtree(source)
        self.assertFalse(self.original.exists())
        metadata = instance_backup.verify_snapshot(retained)
        self.assertEqual(5, metadata["layout_version"])
        files = {name: (retained / "provenance" / name).read_bytes() for name in metadata["source_sha256"]}
        summary = backup_recovery.validate_provenance(files, metadata["implementation_revision"])
        self.assertEqual("absent", summary["admission_status"])
        self.assertEqual(2, summary["local_pack_asset_count"])
        self.assertEqual(1, summary["external_pack_slot_count"])
        restore = self.root / "restored"
        profile = restore / "profiles/paper"
        for name in ("profile.json", "runtime.lock.json", "config.lock.json", "config/server.properties"):
            destination = profile / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(files[name])
        write_json(restore / "settings/alpha.json", json.loads(files["settings.json"]))
        (restore / "settings/alpha.json").write_bytes(files["settings.json"])
        working = json.loads(files["deployment.json"])
        working["instances"] = {"alpha": working["instances"]["alpha"]}
        working["default_instance"] = "alpha"
        write_json(restore / "settings/instances.json", working)
        shutil.copytree(retained / "data", restore / "instances/alpha")
        published = restore / "public/packs"
        published.mkdir(parents=True)
        for row in json.loads(files["packs.json"])["assets"]:
            shutil.copyfile(retained / row["payload"], published / row["asset"])
        self.assertEqual({"a.zip": a, "b.zip": b}, {path.name: path.read_bytes() for path in published.iterdir()})
        self.assertFalse((profile / "admission.json").exists())
        selected = instance_context.load_deployment(restore).select(for_start=False)
        with self.assertRaises(VerificationError):
            instance_context.validate_admission(selected)
        self.assertEqual(files["settings.json"], (restore / "settings/alpha.json").read_bytes())

    def test_frozen_pack_rejects_replacement_but_ignores_other_publications_and_settings_edits(self):
        policy = {"default": self.descriptor("a.zip", b"original"), "worlds": {}}
        captured, request = self.capture(policy=policy)
        self.descriptor("future.zip", b"future selection")
        (self.original / "settings/alpha.json").write_bytes(b"later settings")
        first = instance_backup.create_snapshot(request)
        self.assertTrue(first.success, first.failures)
        self.assertEqual(dict(captured.files)["settings.json"], (first.paths[0] / "provenance/settings.json").read_bytes())
        (self.store / "a.zip").write_bytes(b"replaced")
        with self.assertRaisesRegex(VerificationError, "frozen pack"):
            instance_backup.create_snapshot(request)

    def test_native_pair_preserves_empty_hash_and_ignores_unrelated_shutdown_rewrites(self):
        native = b"resource-pack=https://legacy.example.invalid/a.zip\nresource-pack-sha1=\nlevel-name=before\n"
        _, request = self.capture(native=native)
        self.server.joinpath("server.properties").write_bytes(native.replace(b"before", b"after"))
        result = instance_backup.create_snapshot(request)
        self.assertTrue(result.success, result.failures)
        instance_backup.verify_snapshot(result.paths[0])
        self.server.joinpath("server.properties").write_bytes(native.replace(b"a.zip", b"b.zip"))
        with self.assertRaisesRegex(VerificationError, "pack slots"):
            instance_backup.create_snapshot(request)

    def test_missing_required_pack_and_surplus_archive_payload_refuse(self):
        policy = {"default": self.descriptor("a.zip", b"original"), "worlds": {}}
        _, request = self.capture(policy=policy)
        result = instance_backup.create_snapshot(request)
        self.assertTrue(result.success, result.failures)
        snapshot = result.paths[0]
        extra = snapshot / "assets/packs" / ("0" * 64 + ".zip")
        extra.write_bytes(b"extra")
        # Recompute envelope hashes: semantic coverage must still refuse.
        manifest = "".join(f"{instance_backup.fingerprint(path)}  {name}\n"
                           for name, path in sorted(instance_backup._payload_files(snapshot).items()))
        snapshot.joinpath("manifest.sha256").write_text(manifest)
        with self.assertRaisesRegex(VerificationError, "coverage"):
            instance_backup.verify_snapshot(snapshot)
        (self.store / "a.zip").unlink()
        with self.assertRaises((VerificationError, FileNotFoundError)):
            self.capture(policy=policy)

    def test_generation_preserves_absent_or_raw_invalid_admission(self):
        for status in ("absent", "invalid"):
            with self.subTest(status=status):
                captured, request = self.capture(admission=status)
                result = instance_backup.create_snapshot(request)
                self.assertTrue(result.success, result.failures)
                metadata = instance_backup.verify_snapshot(result.paths[0])
                self.assertEqual("generation", metadata["provenance_source"])
                self.assertEqual(status, json.loads(dict(captured.files)["admission-observation.json"])["status"])

    def test_raw_invalid_admission_archive_is_verified_and_retains_exact_bytes(self):
        captured, request = self.capture(admission="invalid", generation=None)
        result = instance_backup.create_snapshot(request)
        self.assertTrue(result.success, result.failures)
        snapshot = result.paths[0]
        self.original.joinpath("profiles/paper/admission.json").unlink()
        instance_backup.verify_snapshot(snapshot)
        self.assertEqual(b"malformed retained raw\xff", snapshot.joinpath("provenance/admission.json").read_bytes())
        self.assertEqual("invalid", json.loads(dict(captured.files)["admission-observation.json"])["status"])

    def test_real_context_offline_missing_admission_and_negative_race(self):
        root = self.root / "root-adapter"
        root.mkdir()
        root_fixture(root)
        selected = replace(instance_context.load_deployment(root).select(for_start=False), world="world")
        selected.data_dir.joinpath("paper-server.jar").write_bytes(b"synthetic runtime")
        with patch.object(instance_backup, "verify", return_value=[]):
            captured = instance_backup.capture_context_provenance(selected, generation=None, argv=("java",))
        self.assertEqual("absent", json.loads(dict(captured.files)["admission-observation.json"])["status"])
        original = instance_backup.capture_provenance
        def appear(**kwargs):
            value = original(**kwargs)
            write_admission(root)
            return value
        with patch.object(instance_backup, "verify", return_value=[]), \
                patch.object(instance_backup, "capture_provenance", side_effect=appear), \
                self.assertRaisesRegex(VerificationError, "presence or bytes"):
            instance_backup.capture_context_provenance(selected, generation=None, argv=("java",))


if __name__ == "__main__":
    unittest.main()
