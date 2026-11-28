"""Entry generation contracts using captured configuration, never a game JVM."""

from copy import deepcopy
from dataclasses import replace
import hashlib
import json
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
from paper_profile import parse_yaml, validate_rendered_semantics, validate_template_bindings
from select_resource_pack import parse_properties, read_properties
from verify_runtime import VerificationError


GEYSER = "plugins/Geyser-Spigot/config.yml"


def entry_contract(*, media_port=29333, advertised="bedrock.example.com:34003"):
    return EntryContract(Endpoint("127.0.0.1", 29331), Endpoint("127.0.0.1", 29332),
                         Endpoint("127.0.0.1", media_port), str(parse_endpoint(advertised)))


class EntryConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        document = json.loads((ROOT / "config.lock.json").read_text(encoding="utf-8"))
        cls.manifest = {item["path"]: {**item, "placeholders": {
            placeholder["name"]: placeholder.get("default")
            for placeholder in item.get("placeholders", [])}}
            for item in document["files"]}
        cls.payloads = {relative: (ROOT / "config" / relative).read_bytes()
                        for relative in cls.manifest}

    def rendered(self, entry=None, templates=None):
        entry = entry or entry_contract()
        values = {**project_entry(entry), "MANAGEMENT_SERVER_SECRET": "test-secret", "PACK_URL": ""}
        result = {}
        for relative, payload in (templates or self.payloads).items():
            for name, value in values.items():
                payload = payload.replace(("${" + name + "}").encode(), value.encode())
            result[relative] = payload
        return result

    def test_profile_descriptor_fields_and_digest_use_one_captured_read(self):
        from tests.test_instance_context import declare, write_json

        root = self.enterContext(scratch.directory("entry-profile-capture-"))
        catalog = declare(root)
        catalog["instances"]["legacy"]["profile"] = "profiles/captured"
        write_json(root / "settings/instances.json", catalog)
        path = root / "profiles/captured/profile.json"
        original = instance_context.baseline_profile()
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

        # Hook both former read operations: the old implementation decoded old
        # text then hashed new bytes; one captured-byte read stays coherent.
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
                result = validate_rendered_semantics(self.rendered(entry), entry)
                self.assertEqual(29332, result.media_target.port)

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

    def test_current_bundle_has_exact_bindings_and_distinct_rendered_ports(self):
        entry = entry_contract()
        validate_template_bindings(self.manifest, self.payloads)
        payloads = self.rendered(entry)
        # Pure evaluators must neither re-read templates nor require an installed root.
        with patch.object(Path, "read_bytes", side_effect=AssertionError("unexpected filesystem read")):
            result = validate_rendered_semantics(payloads, entry)
        self.assertEqual("29331", parse_properties(payloads["server.properties"])["server-port"])
        bedrock = parse_yaml(payloads[GEYSER])["bedrock"]
        self.assertEqual(29332, bedrock["port"])
        self.assertEqual(29333, bedrock["webrtc-port"])
        self.assertEqual(["bedrock.example.com:34003"], bedrock["signaling"]["advertise-addresses"])
        self.assertEqual("0.0.0.0", result.geyser_bind)

    def test_missing_native_file_refuses_even_when_all_tokens_exist_elsewhere(self):
        for relative in ("server.properties", "config/paper-global.yml", GEYSER, "spigot.yml"):
            payloads = dict(self.payloads)
            del payloads[relative]
            with self.subTest(relative=relative), self.assertRaisesRegex(VerificationError, "requires native"):
                validate_template_bindings(self.manifest, payloads)

    def test_missing_misplaced_or_defaulted_manifest_declarations_refuse(self):
        for name in RESERVED_ENTRY_NAMES:
            owner = "server.properties" if name == "PAPER_SERVER_PORT" else GEYSER
            for mutation in ("missing", "misplaced", "duplicate", "default", "empty-default"):
                manifest = deepcopy(self.manifest)
                if mutation in ("missing", "misplaced"):
                    del manifest[owner]["placeholders"][name]
                if mutation in ("misplaced", "duplicate"):
                    manifest["spigot.yml"]["placeholders"][name] = None
                if mutation in ("default", "empty-default"):
                    manifest[owner]["placeholders"][name] = "29331" if mutation == "default" else ""
                with self.subTest(name=name, mutation=mutation), self.assertRaises(VerificationError):
                    validate_template_bindings(manifest, self.payloads)

    def test_template_token_literals_comments_concatenation_and_duplicates_refuse(self):
        cases = [
            ("server.properties", b"server-port=${PAPER_SERVER_PORT}", b"server-port=25565"),
            ("server.properties", b"server-port=${PAPER_SERVER_PORT}",
             b"# ${PAPER_SERVER_PORT}\nserver-port=29331"),
            ("server.properties", b"server-port=${PAPER_SERVER_PORT}", b"server-port=1${PAPER_SERVER_PORT}"),
            (GEYSER, b"port: ${GEYSER_SIGNAL_PORT}", b"port: 19132\n  # ${GEYSER_SIGNAL_PORT}"),
            (GEYSER, b'"${GEYSER_ADVERTISE_ADDRESS}"', b'"prefix-${GEYSER_ADVERTISE_ADDRESS}"'),
        ]
        for relative, old, new in cases:
            payloads = dict(self.payloads)
            self.assertIn(old, payloads[relative])
            payloads[relative] = payloads[relative].replace(old, new)
            with self.subTest(new=new), self.assertRaises(VerificationError):
                validate_template_bindings(self.manifest, payloads)
        payloads = dict(self.payloads)
        payloads["spigot.yml"] += b"\n# ${PAPER_SERVER_PORT}\n"
        with self.assertRaisesRegex(VerificationError, "exactly once"):
            validate_template_bindings(self.manifest, payloads)

    def test_properties_shadowing_is_detected_using_native_last_definition(self):
        payloads = dict(self.payloads)
        payloads["server.properties"] += b"\nserver\\u002dport=29331\n"
        with self.assertRaisesRegex(VerificationError, "server-port must be exactly"):
            validate_template_bindings(self.manifest, payloads)

    def test_quoted_yaml_port_passes_binding_but_refuses_rendered_native_type(self):
        payloads = dict(self.payloads)
        payloads[GEYSER] = payloads[GEYSER].replace(b"port: ${GEYSER_SIGNAL_PORT}",
                                                   b'port: "${GEYSER_SIGNAL_PORT}"')
        validate_template_bindings(self.manifest, payloads)
        with self.assertRaisesRegex(VerificationError, "bedrock.port must be int"):
            validate_rendered_semantics(self.rendered(templates=payloads), entry_contract())

    def test_rendered_coupled_options_and_single_bind_fail_closed(self):
        cases = [
            (GEYSER, b"auth-type: online", b"auth-type: floodgate"),
            (GEYSER, b"clone-remote-port: false", b"clone-remote-port: true"),
            (GEYSER, b"use-direct-connection: true", b"use-direct-connection: false"),
            (GEYSER, b"address: 0.0.0.0", b"address: 192.0.2.1"),
            ("config/paper-global.yml", b"proxy-protocol: true", b"proxy-protocol: false"),
            ("spigot.yml", b"bungeecord: false", b"bungeecord: true"),
        ]
        for relative, old, new in cases:
            payloads = self.rendered()
            self.assertIn(old, payloads[relative])
            payloads[relative] = payloads[relative].replace(old, new)
            with self.subTest(new=new), self.assertRaises(VerificationError):
                validate_rendered_semantics(payloads, entry_contract())
        mixed_entry = replace(entry_contract(), media_target=Endpoint("::1", 29333))
        with self.assertRaisesRegex(VerificationError, "Geyser media address"):
            validate_rendered_semantics(self.rendered(mixed_entry), mixed_entry)

    def test_native_media_zero_equivalence_preserves_critical_fingerprint(self):
        entry = entry_contract(media_port=29332)
        payloads = self.rendered(entry)
        original = validate_rendered_semantics(payloads, entry)
        payloads[GEYSER] = payloads[GEYSER].replace(b"webrtc-port: 29332", b"webrtc-port: 0")
        self.assertEqual(original.critical_sha256,
                         validate_rendered_semantics(payloads, entry).critical_sha256)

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

    def test_yaml_bytes_parser_refuses_unsupported_constructs_and_redacts_parse_errors(self):
        for payload in (b"a: 1\na: 2\n", b"a: &value {port: 1}\nb: *value\n",
                        b"a: {<<: {port: 1}}\n", b"a: !!str 1\n", b"- list\n",
                        b"a: {1: value}\n", b"a: 1\n---\nb: 2\n", b"a: \xff"):
            with self.subTest(payload=payload), self.assertRaises(VerificationError):
                parse_yaml(payload)
        with self.assertRaises(VerificationError) as caught:
            parse_yaml(b'key: "sensitive-sentinel', label="fixture.yml")
        self.assertIn("fixture.yml", str(caught.exception))
        self.assertNotIn("sensitive-sentinel", str(caught.exception))
        with self.assertRaises(VerificationError) as caught:
            parse_yaml(b"sensitive-sentinel: 1\nsensitive-sentinel: 2\n")
        self.assertNotIn("sensitive-sentinel", str(caught.exception))

    def test_rendered_bind_errors_do_not_disclose_values(self):
        payloads = self.rendered()
        payloads[GEYSER] = payloads[GEYSER].replace(b"address: 0.0.0.0", b"address: sensitive-sentinel")
        with self.assertRaisesRegex(VerificationError, "Geyser address") as caught:
            validate_rendered_semantics(payloads, entry_contract())
        self.assertNotIn("sensitive-sentinel", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
