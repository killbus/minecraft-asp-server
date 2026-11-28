"""One semantic reader for the admitted direct-Paper/NetherNet contract.

Native files may have been reformatted by Paper. Only launch-critical semantics
are compared; this module never renders templates or resolves host credentials.
"""

from dataclasses import dataclass
import hashlib
import ipaddress
import json
from pathlib import Path
from typing import Mapping

from instance_context import (Endpoint, READINESS_ADAPTER, checked_path, freeze,
                              parse_endpoint, validate_admission)
from select_resource_pack import read_properties
from verify_runtime import VerificationError, read_lock


def read_yaml(path):
    """Safe YAML with no aliases, merges, duplicate keys or tagged objects."""
    try:
        import yaml
    except ImportError as error:
        raise VerificationError("semantic profile checks require PyYAML==6.0.3; install requirements.txt") from error

    class StrictLoader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            if not isinstance(node, yaml.MappingNode):
                raise VerificationError("YAML mapping expected")
            result = {}
            for key_node, value_node in node.value:
                if key_node.tag == "tag:yaml.org,2002:merge":
                    raise VerificationError("YAML merge keys are not allowed")
                key = self.construct_object(key_node, deep=deep)
                if not isinstance(key, str):
                    raise VerificationError("YAML configuration keys must be strings")
                if key in result:
                    raise VerificationError(f"duplicate YAML key: {key!r}")
                result[key] = self.construct_object(value_node, deep=deep)
            return result

    path = checked_path(path, directory=False)
    try:
        payload = path.read_text(encoding="utf-8")
        for token in yaml.scan(payload):
            if isinstance(token, (yaml.AliasToken, yaml.AnchorToken, yaml.TagToken)):
                raise VerificationError("YAML aliases, anchors and explicit tags are not allowed")
        document = yaml.load(payload, Loader=StrictLoader)
    except (OSError, UnicodeError, yaml.YAMLError, RecursionError) as error:
        raise VerificationError(f"cannot decode YAML {path}: {error}") from error
    if not isinstance(document, dict):
        raise VerificationError(f"YAML configuration must be an object: {path}")
    return document


def _get(document, dotted, expected_type):
    current = document
    for component in dotted.split("."):
        if not isinstance(current, dict) or component not in current:
            raise VerificationError(f"missing required Paper/Geyser capability: {dotted}")
        current = current[component]
    if type(current) is not expected_type:
        raise VerificationError(f"{dotted} must be {expected_type.__name__}")
    return current


def _equals(document, dotted, expected):
    actual = _get(document, dotted, type(expected))
    if actual != expected:
        raise VerificationError(f"{dotted} differs from the admitted direct-Paper contract")
    return actual


def _property(properties, key, expected):
    if key not in properties:
        raise VerificationError(f"required server.properties key is missing: {key}")
    value = properties[key]
    if type(expected) is bool:
        if value.lower() not in ("true", "false") or (value.lower() == "true") != expected:
            raise VerificationError(f"server.properties {key} differs from the admitted contract")
        return expected
    if value != expected:
        raise VerificationError(f"server.properties {key} differs from the admitted contract")
    return value


def _port(value, label):
    if type(value) is not int or not 1 <= value <= 65535:
        raise VerificationError(f"{label} must be an integer port 1..65535")
    return value


def _bind(value, target, label, allow_empty=False):
    if allow_empty and value == "":
        return value
    try:
        bind = ipaddress.ip_address(value)
        address = ipaddress.ip_address(target.host)
        if not (bind == address or (bind.is_unspecified and bind.version == address.version)):
            raise ValueError("bind cannot accept the configured local target")
    except ValueError as error:
        raise VerificationError(f"invalid {label}: {error}") from error
    return value


@dataclass(frozen=True)
class SemanticContract:
    readiness_adapter: str
    java_target: Endpoint
    signalling_target: Endpoint
    media_target: Endpoint
    java_bind: str
    geyser_bind: str
    critical_sha256: str
    critical_values: Mapping


def validate_semantics(context):
    """Validate installed fields against the only implemented readiness adapter.

    Call after resolving catalog admission and runtime integrity. Returning this
    value is local preflight evidence, not public Java/Bedrock login acceptance.
    """
    if not context.managed or context.entry is None:
        raise VerificationError("semantic admission checks require an explicitly adopted catalog")
    admission = validate_admission(context)
    if admission.readiness_adapter != READINESS_ADAPTER:
        raise VerificationError("unsupported readiness adapter")
    return _read_semantics(context)


def _read_semantics(context):
    """Shared reader; production callers must enter through validate_semantics.

    The isolated native acceptance harness uses this reader with an in-memory
    candidate contract. This function does not grant production admission.
    """
    root = context.data_dir
    properties = read_properties(checked_path(root / "server.properties", directory=False))
    paper = read_yaml(root / "config/paper-global.yml")
    geyser = read_yaml(root / "plugins/Geyser-Spigot/config.yml")
    spigot = read_yaml(root / "spigot.yml")
    lock = read_lock(context.runtime_lock_path)
    geyser_artifacts = [artifact for artifact in lock["artifacts"]
                        if artifact["kind"] == "plugin" and artifact["path"].casefold() == "plugins/geyser-spigot.jar"]
    if len(geyser_artifacts) != 1:
        raise VerificationError("catalog mode requires the pinned Geyser-Spigot plugin")
    if not checked_path(root / geyser_artifacts[0]["path"], directory=False).is_file():
        raise VerificationError("Geyser-Spigot runtime is missing")
    entry = context.entry
    critical = {}
    for key, expected in (("online-mode", False), ("enable-status", True), ("enable-rcon", False),
                          ("management-server-enabled", False), ("enable-query", False)):
        critical[f"properties.{key}"] = _property(properties, key, expected)
    java_port = properties.get("server-port", "")
    if not java_port.isascii() or not java_port.isdecimal() or int(java_port) != entry.java_target.port:
        raise VerificationError("server-port does not match entry.java_target")
    java_bind = _bind(properties.get("server-ip", ""), entry.java_target, "server-ip", allow_empty=True)
    critical.update({"properties.server-port": int(java_port), "properties.server-ip": java_bind})
    for path, expected in (("proxies.proxy-protocol", True), ("proxies.velocity.enabled", False),
                           ("proxies.velocity.online-mode", True), ("proxies.velocity.secret", ""),
                           ("proxies.bungee-cord.online-mode", True)):
        critical[f"paper.{path}"] = _equals(paper, path, expected)
    critical["spigot.settings.bungeecord"] = _equals(spigot, "settings.bungeecord", False)
    for path, expected in (("bedrock.transport", "nethernet"), ("bedrock.clone-remote-port", False),
                           ("bedrock.signaling.mode", "builtin"), ("bedrock.signaling.stun-discovery", False),
                           ("java.auth-type", "online"), ("advanced.java.use-haproxy-protocol", True),
                           ("advanced.java.use-direct-connection", True),
                           ("advanced.bedrock.haproxy-protocol-whitelisted-ips", []),
                           ("advanced.bedrock.signaling-trusted-proxies", []),
                           ("advanced.bedrock.webrtc-proxy-protocol-relays", ["127.0.0.1"]),
                           ("advanced.bedrock.prefer-signaling-proxy-address", False),
                           ("advanced.bedrock.use-waterdogpe-forwarding", False),
                           ("advanced.bedrock.validate-bedrock-login", True),
                           ("bedrock.signaling.builtin.https.certificate", ""),
                           ("bedrock.signaling.builtin.https.private-key", ""),
                           ("bedrock.signaling.builtin.https.password", "")):
        critical[f"geyser.{path}"] = _equals(geyser, path, expected)
    signalling_port = _port(_get(geyser, "bedrock.port", int), "bedrock.port")
    media_port = _get(geyser, "bedrock.webrtc-port", int)
    media_port = signalling_port if media_port == 0 else _port(media_port, "bedrock.webrtc-port")
    if signalling_port != entry.signalling_target.port or media_port != entry.media_target.port:
        raise VerificationError("Geyser signalling/media ports differ from catalog entry")
    geyser_bind = _get(geyser, "bedrock.address", str)
    _bind(geyser_bind, entry.signalling_target, "Geyser address")
    _bind(geyser_bind, entry.media_target, "Geyser media address")
    addresses = _get(geyser, "bedrock.signaling.advertise-addresses", list)
    if len(addresses) != 1 or str(parse_endpoint(addresses[0], "Geyser advertised address")) != entry.geyser_advertise_address:
        raise VerificationError("Geyser advertise-addresses must match catalog entry exactly")
    # Coordinates are literal host input; do not resolve arbitrary env secrets at startup.
    host_address = context.settings_document["values"].get("GEYSER_ADVERTISE_ADDRESS")
    if host_address is None or str(parse_endpoint(host_address, "settings GEYSER_ADVERTISE_ADDRESS")) != entry.geyser_advertise_address:
        raise VerificationError("selected host GEYSER_ADVERTISE_ADDRESS differs from catalog entry")
    critical.update({"geyser.bedrock.port": signalling_port, "geyser.bedrock.media-port": media_port,
                     "geyser.bedrock.address": geyser_bind, "geyser.advertise-address": entry.geyser_advertise_address})
    payload = json.dumps(critical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return SemanticContract(READINESS_ADAPTER, entry.java_target, entry.signalling_target, entry.media_target,
                            java_bind, geyser_bind, hashlib.sha256(payload).hexdigest(), freeze(critical))
