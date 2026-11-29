"""Explicit local pack ownership, immutable publication and streamed protection."""

import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from tests import scratch
from tests.test_instance_context import declare, write_json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import resource_pack_assets as packs
import publish_pack
from host_settings import read_host_settings
from instance_context import load_deployment, freeze
from instance_process import Lease, LeaseBusy, deployment_lease_path
from verify_runtime import VerificationError


class PackAssetTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("owned-packs-"))
        self.catalog = declare(self.root)
        self.store = self.root / "public/packs"
        self.store.mkdir(parents=True)
        self.settings_path = self.root / "settings/minecraft-server.json"
        self.payload = b"PK\x03\x04pack fixture"
        self.source = self.root / "input.zip"
        self.source.write_bytes(self.payload)
        self.sha1 = hashlib.sha1(self.payload).hexdigest()
        self.sha256 = hashlib.sha256(self.payload).hexdigest()
        self.descriptor = {"url": "https://example.com/packs/a.zip", "sha1": self.sha1, "asset": "a.zip"}
        self.settings = {"schema_version": 1, "values": {}, "resource_packs": {
            "default": dict(self.descriptor), "worlds": {}}}

    def write_settings(self):
        write_json(self.settings_path, self.settings)

    def test_local_asset_grammar_url_relation_and_conflicting_references(self):
        bad_names = ("../a.zip", "a..zip", "NUL.zip", "con.more.zip", "a/b.zip", "a\\b.zip",
                     "a%2e.zip", "a.ZIP", "a.zip ", ".a.zip", "中.zip", "a" * 125 + ".zip")
        for name in bad_names:
            with self.subTest(name=name), self.assertRaises(VerificationError):
                packs.asset_name(name)
        for url in ("https://example.com/other/a.zip", "https://example.com/packs/b.zip",
                    "https://example.com/packs/%61.zip", "https://example.com/packs/a.zip?",
                    "https://example.com/packs/a.zip#", "https://example.com/packs/a.zip?secret=x"):
            with self.subTest(url=url), self.assertRaises(VerificationError):
                packs.validate_local_descriptor(dict(self.descriptor, url=url))
        for descriptor in (dict(self.descriptor, sha1="0" * 40),
                           dict(self.descriptor, asset="A.zip", url="https://example.com/packs/A.zip")):
            self.settings["resource_packs"]["worlds"] = {"other": descriptor}
            self.write_settings()
            with self.assertRaises(VerificationError):
                read_host_settings(self.settings_path)

    def test_inventory_covers_default_and_inactive_worlds_deduplicates_content(self):
        for name in ("a.zip", "b.zip", "unreferenced.zip"):
            (self.store / name).write_bytes(self.payload)
        remote = {"url": "https://remote.example.com/a.zip?private=x", "sha1": "1" * 40}
        self.settings["resource_packs"]["worlds"] = {
            "same": dict(self.descriptor), "disabled": None, "remote": remote,
            "inactive": dict(self.descriptor, asset="b.zip", url="https://example.com/packs/b.zip")}
        self.write_settings()
        inventory = packs.capture_assets(self.root, freeze(self.settings), b"")
        self.assertEqual(["a.zip", "b.zip"], [row["asset"] for row in inventory.document["assets"]])
        self.assertEqual(5, len(inventory.document["slots"]))
        output = self.root / "snapshot"
        output.mkdir()
        with patch.object(Path, "read_bytes", side_effect=AssertionError("ZIP must stream")):
            packs.copy_assets(inventory, output)
            packs.verify_pack_payloads(output, inventory.document)
        self.assertEqual([self.sha256 + ".zip"], [path.name for path in (output / "assets/packs").iterdir()])
        packs.validate_pack_manifest(inventory.document, self.settings, b"")
        altered = inventory.document
        altered["assets"] = []
        with self.assertRaises(VerificationError):
            packs.validate_pack_manifest(altered, self.settings, b"")
        (output / "assets/packs/extra.zip").write_bytes(b"extra")
        with self.assertRaises(VerificationError):
            packs.verify_pack_payloads(output, inventory.document)
        self.assertEqual(2, len(inventory.document["assets"]), "document mutation cannot change frozen metadata")

    def test_native_fallback_preserves_last_value_empty_hash_and_decoded_strings(self):
        native = b"resource-pack=old\nresource-pack=https\\://foreign/p.zip?token=x\nresource-pack-sha1=\n"
        slots = packs.derive_slots({"values": {"PACK_URL": "env:NOT_READ"}}, native)
        self.assertEqual([{"kind": "native", "name": None, "mode": "external", "asset": None,
                           "url": "https://foreign/p.zip?token=x", "sha1": ""}], slots)
        slots = packs.derive_slots({}, b"resource-pack-sha1=residual\nresource-pack=\n")
        self.assertEqual(("disabled", "", "residual"), (slots[0]["mode"], slots[0]["url"], slots[0]["sha1"]))

    def test_a_url_looking_local_does_not_imply_owned_bytes(self):
        del self.settings["resource_packs"]["default"]["asset"]
        inventory = packs.capture_assets(self.root, self.settings, b"")
        self.assertEqual([], inventory.document["assets"])
        self.assertEqual("external", inventory.document["slots"][0]["mode"])

    def test_missing_corrupt_and_replaced_frozen_assets_refuse(self):
        with self.assertRaises((OSError, VerificationError)):
            packs.capture_assets(self.root, self.settings, b"")
        (self.store / "a.zip").write_bytes(b"wrong")
        with self.assertRaises(VerificationError):
            packs.capture_assets(self.root, self.settings, b"")
        (self.store / "a.zip").write_bytes(self.payload)
        inventory = packs.capture_assets(self.root, self.settings, b"")
        (self.store / "new.zip").write_bytes(b"another publication")
        packs.recheck_assets(inventory)
        (self.store / "a.zip").unlink()
        (self.store / "a.zip").write_bytes(self.payload)
        with self.assertRaises(VerificationError):
            packs.recheck_assets(inventory)

    def test_linked_local_asset_is_refused(self):
        os.link(self.source, self.store / "a.zip")
        with self.assertRaises(VerificationError):
            packs.capture_assets(self.root, self.settings, b"")

    def test_reserved_store_cannot_overlap_catalog_paths_or_backup(self):
        for member, value in (("directory", "public/packs/private"), ("settings", "public/packs/settings.json")):
            altered = json.loads(json.dumps(self.catalog))
            altered["instances"]["legacy"][member] = value
            if member == "settings":
                write_json(self.root / value, {"schema_version": 1, "values": {}})
            write_json(self.root / "settings/instances.json", altered)
            with self.assertRaises(VerificationError):
                load_deployment(self.root)
        altered = json.loads(json.dumps(self.catalog))
        altered["backup"]["targets"] = ["public"]
        write_json(self.root / "settings/instances.json", altered)
        with self.assertRaises(VerificationError):
            load_deployment(self.root)

    def test_owned_store_default_equality_assertion_and_redirect_refusal(self):
        self.assertEqual(self.store, packs.validate_store(self.root))
        self.assertEqual(self.store, packs.validate_store(self.root, "public/packs"))
        with self.assertRaises(VerificationError):
            packs.validate_store(self.root, self.root / "elsewhere")

    def test_source_change_during_stream_is_detected(self):
        with self.assertRaises(VerificationError):
            with packs.open_regular(self.source) as (stream, _):
                stream.read(1)
                self.source.write_bytes(b"changed")

    def test_publisher_default_immutable_name_and_idempotent_explicit_name(self):
        original = Path.read_bytes
        def read_non_pack(path):
            if path.suffix == ".zip":
                raise AssertionError("ZIP must stream")
            return original(path)
        with patch.object(Path, "read_bytes", read_non_pack):
            first = publish_pack.publish(self.root, self.source)
            second = publish_pack.publish(self.root, self.source)
            named = publish_pack.publish(self.root, self.source, "legacy.zip")
        self.assertEqual(("published", "unchanged", "legacy.zip"), (first["status"], second["status"], named["asset"]))
        self.assertEqual(self.sha256 + ".zip", first["asset"])
        self.assertEqual(self.payload, (self.store / "legacy.zip").read_bytes())
        self.source.write_bytes(b"changed")
        with self.assertRaises(VerificationError):
            publish_pack.publish(self.root, self.source, "legacy.zip")
        self.assertEqual(self.payload, (self.store / "legacy.zip").read_bytes())
        self.assertEqual([], list(self.store.parent.glob(".pack-publication-*")))

    def test_publisher_refuses_deployment_lease_contention(self):
        selected = load_deployment(self.root)
        with Lease(deployment_lease_path(selected.control_dir)):
            with self.assertRaises(LeaseBusy):
                publish_pack.publish(self.root, self.source)
        self.assertEqual([], list(self.store.iterdir()))

    def test_publisher_failure_exposes_no_partial_zip(self):
        with patch.object(publish_pack, "_publish_no_replace", side_effect=OSError("simulated failure")):
            with self.assertRaises(OSError):
                publish_pack.publish(self.root, self.source)
        self.assertEqual([], list(self.store.iterdir()))
        self.assertEqual([], list(self.store.parent.glob(".pack-publication-*")))

    def test_publisher_racing_destination_is_never_overwritten(self):
        original = publish_pack._publish_no_replace
        def competing_publication(source, target):
            target.write_bytes(b"another publisher")
            return original(source, target)
        with patch.object(publish_pack, "_publish_no_replace", competing_publication):
            with self.assertRaises(VerificationError):
                publish_pack.publish(self.root, self.source, "race.zip")
        self.assertEqual(b"another publisher", (self.store / "race.zip").read_bytes())
        self.assertEqual([], list(self.store.parent.glob(".pack-publication-*")))

    def test_large_pack_hashing_uses_bounded_reads(self):
        import io
        class BoundedStream(io.BytesIO):
            def read(self, size=-1):
                if not 0 <= size <= packs.CHUNK_SIZE:
                    raise AssertionError("unbounded pack read")
                return super().read(size)
        payload = self.payload * (3 * packs.CHUNK_SIZE // len(self.payload))
        result = packs.stream_hash(BoundedStream(payload))
        self.assertEqual((hashlib.sha1(payload).hexdigest(), hashlib.sha256(payload).hexdigest(), len(payload)), result)


if __name__ == "__main__":
    unittest.main()
