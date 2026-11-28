"""Semantic configuration validation uses fixture data, never a game JVM."""

import json
from pathlib import Path
import sys
import unittest

from tests import scratch
from tests.test_instance_context import fixture, write_admission

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import instance_context
import paper_profile
from verify_runtime import VerificationError


class PaperProfileTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("paper-profile-"))
        fixture(self.root)
        write_admission(self.root)
        self.context = instance_context.resolve_context(self.root)

    def test_baseline_semantics_match_without_resolving_secret(self):
        result = paper_profile.validate_semantics(self.context)
        self.assertEqual("paper-geyser-nethernet-v1", result.readiness_adapter)
        self.assertEqual(25565, result.java_target.port)
        self.assertEqual(19132, result.media_target.port)
        self.assertEqual("", result.java_bind)
        self.assertEqual("0.0.0.0", result.geyser_bind)
        self.assertEqual(64, len(result.critical_sha256))

    def test_unrelated_native_changes_do_not_change_critical_semantics(self):
        original = paper_profile.validate_semantics(self.context)
        path = self.root / "server/server.properties"
        with path.open("a", encoding="utf-8") as stream:
            stream.write("\n# Native server rewrite\nmotd=Updated\nmax-players=37\n")
        self.assertEqual(original.critical_sha256, paper_profile.validate_semantics(self.context).critical_sha256)

    def test_java_properties_last_definition_and_unicode_escape_are_decoded(self):
        path = self.root / "server/server.properties"
        with path.open("a", encoding="utf-8") as stream:
            stream.write("\nserver\\u002dport=25566\nserver-port=25565\n")
        paper_profile.validate_semantics(self.context)
        with path.open("a", encoding="utf-8") as stream:
            stream.write("online\\u002dmode=true\n")
        with self.assertRaisesRegex(VerificationError, "online-mode"):
            paper_profile.validate_semantics(self.context)

    def test_yaml_rejects_duplicates_alias_merge_tags_and_nonobject(self):
        path = self.root / "input.yml"
        payloads = ("a: 1\na: 2\n", "a: &value {port: 1}\nb: *value\n",
                    "a: {<<: {port: 1}}\n", "a: !custom data\n", "a: !!str 1\n",
                    "- list\n", "a: {1: value}\n", "a: 1\n---\nb: 2\n")
        for payload in payloads:
            path.write_text(payload, encoding="utf-8")
            with self.subTest(payload=payload), self.assertRaises(VerificationError):
                paper_profile.read_yaml(path)

    def test_geyser_critical_capabilities_auth_transport_proxy_and_types_fail_closed(self):
        path = self.root / "server/plugins/Geyser-Spigot/config.yml"
        original = path.read_text(encoding="utf-8")
        mutations = (("auth-type: online", "auth-type: floodgate"),
                     ("transport: nethernet", "transport: raknet"),
                     ("clone-remote-port: false", 'clone-remote-port: "false"'),
                     ("use-haproxy-protocol: true", "use-haproxy-protocol: false"),
                     ("port: 19132", "port: 19133"),
                     ("mode: builtin", "mode: hybrid"),
                     ("validate-bedrock-login: true", "validate-bedrock-login: false"),
                     ("bedrock.example.com:34003", "elsewhere.example.com:34003"),
                     ("webrtc-port: 19132", "webrtc-port: true"),
                     ('- "127.0.0.1"', '- "0.0.0.0/0"'),
                     ("use-direct-connection: true", "use-direct-connection: false"),
                     ("prefer-signaling-proxy-address: false", "prefer-signaling-proxy-address: true"))
        for old, new in mutations:
            path.write_text(original.replace(old, new), encoding="utf-8")
            with self.subTest(new=new), self.assertRaises(VerificationError):
                paper_profile.validate_semantics(self.context)

    def test_missing_geyser_or_wrong_bind_and_paper_forwarding_fail(self):
        path = self.root / "server/config/paper-global.yml"
        original = path.read_text(encoding="utf-8")
        path.write_text(original.replace("proxy-protocol: true", "proxy-protocol: false"), encoding="utf-8")
        with self.assertRaisesRegex(VerificationError, "proxy-protocol"):
            paper_profile.validate_semantics(self.context)
        path.write_text(original, encoding="utf-8")
        properties = self.root / "server/server.properties"
        original = properties.read_text(encoding="utf-8")
        properties.write_text(original.replace("server-ip=", "server-ip=192.0.2.1"), encoding="utf-8")
        with self.assertRaisesRegex(VerificationError, "server-ip"):
            paper_profile.validate_semantics(self.context)
        properties.write_text(original, encoding="utf-8")
        (self.root / "server/plugins/Geyser-Spigot.jar").unlink()
        with self.assertRaisesRegex(VerificationError, "runtime is missing"):
            paper_profile.validate_semantics(self.context)

    def test_selected_settings_coordinate_is_rejected_even_when_native_file_matches(self):
        path = self.root / "settings/minecraft-server.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        settings["values"]["GEYSER_ADVERTISE_ADDRESS"] = "other.example.com:34003"
        path.write_text(json.dumps(settings), encoding="utf-8")
        with self.assertRaisesRegex(VerificationError, "reserved entry input GEYSER_ADVERTISE_ADDRESS"):
            paper_profile.validate_semantics(instance_context.resolve_context(self.root))

    def test_installed_media_zero_shorthand_keeps_the_same_critical_semantics(self):
        original = paper_profile.validate_semantics(self.context)
        path = self.root / "server/plugins/Geyser-Spigot/config.yml"
        payload = path.read_text(encoding="utf-8")
        self.assertIn("webrtc-port: 19132", payload)
        path.write_text(payload.replace("webrtc-port: 19132", "webrtc-port: 0"), encoding="utf-8")
        self.assertEqual(original.critical_sha256, paper_profile.validate_semantics(self.context).critical_sha256)

    def test_pure_and_installed_semantics_share_critical_fingerprint(self):
        payloads = {relative: (self.root / "server" / relative).read_bytes()
                    for relative in paper_profile.NATIVE_CONFIG_PATHS}
        pure = paper_profile.validate_rendered_semantics(payloads, self.context.entry)
        self.assertEqual(paper_profile.validate_semantics(self.context).critical_sha256, pure.critical_sha256)


if __name__ == "__main__":
    unittest.main()
