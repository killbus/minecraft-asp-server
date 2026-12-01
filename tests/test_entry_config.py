"""Entry generation contracts using captured configuration, never a game JVM."""

import json
import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from tests import scratch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from entry_config import RESERVED_ENTRY_NAMES, project_entry, reject_reserved_inputs
from host_settings import read_host_settings
import instance_context
from instance_context import Endpoint, EntryContract, parse_endpoint
from select_resource_pack import parse_properties, read_properties
from verify_runtime import VerificationError


def entry_contract(*, media_port=29333, advertised="bedrock.example.com:34003"):
    return EntryContract(Endpoint("127.0.0.1", 29331), Endpoint("127.0.0.1", 29332),
                         Endpoint("127.0.0.1", media_port), str(parse_endpoint(advertised)))


class EntryConfigTests(unittest.TestCase):
    def test_projection_uses_decoded_coordinates_and_does_not_share_mutable_state(self):
        entry = entry_contract()
        expected = {"PAPER_SERVER_PORT": "29331", "GEYSER_SIGNAL_PORT": "29332",
                    "GEYSER_MEDIA_PORT": "29333", "GEYSER_ADVERTISE_ADDRESS": "bedrock.example.com:34003"}
        generated = project_entry(entry)
        self.assertEqual(expected, generated)
        generated["PAPER_SERVER_PORT"] = "1"
        self.assertEqual(expected, project_entry(entry))
        self.assertEqual(29331, entry.java_target.port)

    def test_equal_media_port_is_explicit_and_advertised_grammar_is_preserved(self):
        for address in ("192.0.2.1:34003", "BEDROCK.example.com:34003", "[2001:db8::1]:34003"):
            with self.subTest(address=address):
                entry = entry_contract(media_port=29332, advertised=address)
                generated = project_entry(entry)
                self.assertEqual("29332", generated["GEYSER_MEDIA_PORT"])
                self.assertEqual(str(parse_endpoint(address)), generated["GEYSER_ADVERTISE_ADDRESS"])

    def test_reserved_presence_rejects_every_source_without_disclosing_values(self):
        for source in ("settings values", "--set", "environment"):
            for name in RESERVED_ENTRY_NAMES:
                for value in ("", "sensitive-sentinel", "env:UNSET_RETIRED_SECRET"):
                    with self.subTest(source=source, name=name, value=value):
                        with self.assertRaises(ValueError) as caught:
                            reject_reserved_inputs({name: value}, source)
                        message = str(caught.exception)
                        self.assertIn(source, message)
                        self.assertIn(name, message)
                        self.assertIn("remove", message)
                        if value:
                            self.assertNotIn(value, message)
        reject_reserved_inputs({"MANAGEMENT_SERVER_SECRET": "test-secret", "PACK_URL": ""}, "settings")

    def test_shared_settings_refuses_reserved_keys_before_other_value_validation(self):
        root = self.enterContext(scratch.directory("entry-settings-"))
        path = root / "settings.json"
        for name in RESERVED_ENTRY_NAMES:
            for value in ("", "env:UNSET_RETIRED_SECRET", "29331", None):
                document = {"schema_version": 1, "values": {
                    "MANAGEMENT_SERVER_SECRET": "env:", name: value}}
                path.write_text(json.dumps(document), encoding="utf-8")
                with self.subTest(name=name, value=value), self.assertRaisesRegex(
                        VerificationError, "reserved entry input " + name):
                    read_host_settings(path)

    def test_properties_bytes_parser_preserves_encoding_escapes_continuations_and_shadowing(self):
        payload = (b"name=first\r\nname=caf\xe9\r\nserver\\u002dport=1\r\n"
                   b"server-port: 29331\r\nvalue = one\\\r\n  two\r\nescaped\\=key=v\\:a\r\n")
        expected = {"name": "caf\u00e9", "server-port": "29331", "value": "onetwo", "escaped=key": "v:a"}
        self.assertEqual(expected, parse_properties(payload))
        self.assertEqual({"name": "caf\u00e9"}, parse_properties("name=caf\u00e9".encode("utf-8")))
        root = self.enterContext(scratch.directory("entry-properties-"))
        path = root / "server.properties"
        path.write_bytes(payload)
        self.assertEqual(expected, read_properties(path))
        with self.assertRaisesRegex(VerificationError, "Unicode escape"):
            parse_properties(b"key=\\uXX00")

    def test_profile_descriptor_fields_and_digest_use_one_captured_read(self):
        from tests.test_instance_context import baseline_profile, declare, write_json

        root = self.enterContext(scratch.directory("entry-profile-capture-"))
        catalog = declare(root)
        catalog["instances"]["legacy"]["profile"] = "profiles/captured"
        write_json(root / "settings/instances.json", catalog)
        path = root / "profiles/captured/profile.json"
        original = baseline_profile()
        replacement = {**original, "java_major": 26, "jvm_args": ["-Xms3G", "-Xmx5G"]}
        write_json(path, original)
        original_bytes = path.read_bytes()
        read_bytes, read_text = Path.read_bytes, Path.read_text
        reads = []

        def observed_read(operation, target, *args, **kwargs):
            payload = operation(target, *args, **kwargs)
            if target == path:
                reads.append(payload)
                if len(reads) == 1:
                    write_json(path, replacement)
            return payload

        with patch.object(Path, "read_bytes", lambda target: observed_read(read_bytes, target)), \
                patch.object(Path, "read_text", lambda target, *args, **kwargs:
                             observed_read(read_text, target, *args, **kwargs)):
            selected = instance_context.load_deployment(root).select(for_start=False)
        self.assertEqual(1, len(reads))
        self.assertEqual(original_bytes, selected.profile_bytes)
        self.assertEqual(hashlib.sha256(original_bytes).hexdigest(), selected.profile_sha256)
        self.assertEqual(25, selected.java_major)
        self.assertEqual(tuple(original["jvm_args"]), selected.jvm_args)
        self.assertEqual(original, json.loads(selected.profile_bytes))
        with self.assertRaisesRegex(VerificationError, "descriptor changed"):
            instance_context.validate_sources(selected)


if __name__ == "__main__":
    unittest.main()
