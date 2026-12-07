"""Decode instance selection once, without installing or changing host state.

Listing a deployment checks its declarations. Selecting it for startup additionally
requires a prepared save and intact profile sources.
"""

import hashlib
import json
import os
import re
import stat
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path, PureWindowsPath
from types import MappingProxyType

from backup_policy import BackupPolicy, decode_backup_policy, is_remote_target
from host_settings import read_host_settings
from verify_runtime import (
    VerificationError,
    fingerprint,
    read_lock,
    require_text,
    unique_json_object,
)

ID = re.compile(r"[a-z0-9][a-z0-9_-]*")
DEVICE = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|com[1-9¹²³]|lpt[1-9¹²³])", re.IGNORECASE)
SHA256 = re.compile(r"[0-9a-f]{64}")


def freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(freeze(item) for item in value)
    return value


def checked_path(path, directory=True):
    """Check lexical ancestors before canonicalization, including Windows aliases."""
    from safe_paths import checked_path as backup_checked_path

    text = str(path)
    require_text(text, "path")
    windows = PureWindowsPath(text)
    if windows.drive and not windows.is_absolute():
        raise VerificationError("paths must not be drive-relative")
    if text.startswith(("\\\\", "//")):
        raise VerificationError("network and device paths are not supported for instance control")
    if os.name != "nt" and (windows.drive or "\\" in text):
        raise VerificationError("Windows paths are not valid on this platform")
    if os.name == "nt" and any(re.search(r"~[0-9]+(?:\.|$)", part) for part in windows.parts):
        raise VerificationError("Windows short-name aliases are not allowed in managed paths")
    try:
        result = backup_checked_path(path, directory=directory)
        if not directory and result.exists() and not result.is_file():
            raise VerificationError(f"path must be a regular file: {result}")
        return result
    except (OSError, RuntimeError) as error:
        raise VerificationError(f"cannot inspect path {path}: {error}") from error


def _path(root, value, label, directory=True):
    require_text(value, label)
    # Joining first would discard a foreign drive or normalize a rooted Windows alias.
    windows = PureWindowsPath(value)
    if windows.drive and not windows.is_absolute():
        raise VerificationError(f"{label} must not be drive-relative")
    if os.name == "nt" and windows.root and not windows.drive:
        raise VerificationError(f"{label} must not be a drive-implicit rooted path")
    if os.name != "nt" and (windows.drive or "\\" in value):
        raise VerificationError(f"{label} uses a foreign-platform path")
    candidate = Path(value)
    return checked_path(candidate if candidate.is_absolute() else root / candidate, directory)


def overlaps(first, second):
    """Conservatively reject case aliases on every supported platform."""
    a = tuple(part.casefold() for part in Path(first).parts)
    b = tuple(part.casefold() for part in Path(second).parts)
    return a[:len(b)] == b or b[:len(a)] == a


def _id(value, label="instance ID"):
    if not isinstance(value, str) or not ID.fullmatch(value) or DEVICE.fullmatch(value):
        raise VerificationError(f"{label} must be lowercase [a-z0-9][a-z0-9_-]* and not a Windows device name")
    return value


def _object(document, required, optional=(), label="document"):
    if not isinstance(document, dict):
        raise VerificationError(f"{label} must be an object")
    missing, unknown = set(required) - set(document), set(document) - set(required) - set(optional)
    if missing or unknown:
        raise VerificationError(f"{label} keys differ: missing={sorted(missing)}, unknown={sorted(unknown)}")


def _version(document, label):
    if type(document.get("schema_version")) is not int or document["schema_version"] != 1:
        raise VerificationError(f"{label} schema_version must be integer 1")


def read_json(path):
    path = checked_path(path, directory=False)
    try:
        payload = path.read_bytes()
    except OSError as error:
        raise VerificationError(f"cannot decode JSON {path}: {error}") from error
    return _parse_json(payload, path)


def _parse_json(payload, path):
    try:
        return json.loads(payload.decode("utf-8"), object_pairs_hook=unique_json_object,
                          parse_constant=lambda value: _invalid_constant(value))
    except (UnicodeError, ValueError) as error:
        raise VerificationError(f"cannot decode JSON {path}: {error}") from error


def _invalid_constant(value):
    raise VerificationError(f"non-JSON number {value}")


def _descriptor(document):
    _object(document, ("schema_version", "engine", "minecraft_version", "java_major", "jvm_args"), label="profile")
    _version(document, "profile")
    if document["engine"] != "paper":
        raise VerificationError("only Paper profiles are supported")
    version = document["minecraft_version"]
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,2}", version):
        raise VerificationError("profile must pin a numeric Minecraft release, not a version family or latest")
    if type(document["java_major"]) is not int or not 17 <= document["java_major"] <= 99:
        raise VerificationError("profile java_major must be an explicit validated integer major")
    arguments = document["jvm_args"]
    if not isinstance(arguments, list):
        raise VerificationError("profile jvm_args must be an argv array")
    seen = set()
    allowed_gc = {"-XX:+UseG1GC", "-XX:+UseZGC", "-XX:+UseParallelGC", "-XX:+UseSerialGC"}
    for argument in arguments:
        require_text(argument, "JVM argument")
        if re.fullmatch(r"-Xm[sx][1-9][0-9]*[kKmMgG]", argument):
            key = argument[:4]
        elif argument in allowed_gc:
            key = "gc"
        elif argument in ("-Dpaper.disableStartupVersionCheck=true", "-Dpaper.disableStartupVersionCheck=false"):
            key = "paper.disableStartupVersionCheck"
        else:
            raise VerificationError(f"unsupported JVM argument: {argument!r}; only heap, GC and approved properties are allowed")
        if key in seen:
            raise VerificationError(f"duplicate or conflicting JVM argument: {key}")
        seen.add(key)
    return document


@dataclass(frozen=True)
class Endpoint:
    host: str
    port: int

    def __str__(self):
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{host}:{self.port}"


def parse_endpoint(value, label="endpoint", local=False):
    import ipaddress
    from urllib.parse import urlsplit

    require_text(value, label)
    try:
        parsed = urlsplit("//" + value)
        if (parsed.username is not None or parsed.password is not None or parsed.path or
                parsed.query or parsed.fragment or not parsed.hostname or parsed.port is None or
                any(c.isspace() for c in value) or "\\" in value or "${" in value):
            raise ValueError("use host:port (bracket IPv6)")
        endpoint = Endpoint(parsed.hostname, parsed.port)
        if not 1 <= endpoint.port <= 65535:
            raise ValueError("port out of range")
        if local and not ipaddress.ip_address(endpoint.host).is_loopback:
            raise ValueError("target must be a literal loopback address")
        if not local and not re.fullmatch(r"[A-Za-z0-9_.:-]+", endpoint.host):
            raise ValueError("invalid host")
        return endpoint
    except ValueError as error:
        raise VerificationError(f"invalid {label}: {error}") from error


@dataclass(frozen=True)
class EntryContract:
    java_target: Endpoint
    signalling_target: Endpoint
    media_target: Endpoint
    geyser_advertise_address: str


@dataclass(frozen=True)
class Timeouts:
    announce: int = 10
    stop: int = 120
    ready: int = 180


@dataclass(frozen=True)
class InstanceContext:
    repository: Path
    deployment_id: str
    instance_id: str
    catalog_path: Path
    profile_dir: Path
    profile_path: Path
    profile_document: Mapping
    profile_bytes: bytes
    profile_sha256: str
    runtime_lock_path: Path
    config_lock_path: Path
    config_dir: Path
    data_dir: Path
    settings_path: Path
    settings_document: Mapping
    catalog_instance: Mapping
    java: str
    jvm_args: tuple
    java_major: int
    minecraft_version: str
    generated_properties_path: Path
    control_dir: Path
    backup_targets: tuple
    backup_bases: tuple
    protected_paths: tuple
    entry: EntryContract
    timeouts: Timeouts
    backup_policy: BackupPolicy
    catalog_layout: Mapping
    world: str | None = None

    @property
    def managed(self):
        return self.catalog_path is not None

    @property
    def server_dir(self):
        return self.data_dir

    @property
    def effective_save(self):
        return self.world


@dataclass(frozen=True)
class DeploymentContext:
    repository: Path
    deployment_id: str
    catalog_path: Path
    default_instance: str
    control_dir: Path
    entry: EntryContract
    timeouts: Timeouts
    instances: Mapping
    backup_policy: BackupPolicy
    backup_bases: tuple

    def select(self, instance=None, for_start=True):
        name = _id(instance if instance is not None else self.default_instance)
        if name not in self.instances:
            raise VerificationError(f"unknown instance: {name}")
        context = self.instances[name]
        if not for_start:
            return replace(context, world=None)
        from select_resource_pack import read_properties
        properties = checked_path(context.data_dir / "server.properties", directory=False)
        if not properties.is_file():
            raise VerificationError("catalog startup requires prepared server.properties")
        selected = read_properties(properties).get("level-name", "world")
        _save_marker(context.data_dir, selected)
        _validate_instance_tree(context.data_dir)
        validate_single_world(context.data_dir, selected)
        validate_profile_bundle(context)
        return replace(context, world=selected)


def _checked_save_name(value):
    """Native names can contain spaces; they must still denote one safe top-level tree."""
    require_text(value, "native level-name")
    if (value in (".", "..") or "/" in value or "\\" in value or
            value.casefold() in {"config", "plugins", "settings", ".instance-control"}):
        raise VerificationError("native save must be a non-reserved top-level directory")
    return value


def _save_marker(data_dir, world):
    _checked_save_name(world)
    save = _path(data_dir, world, "native save")
    if save.parent != data_dir:
        raise VerificationError("native save escapes its instance")
    marker = checked_path(save / "level.dat", directory=False)
    if not marker.is_file():
        raise VerificationError(f"native save marker is required: {marker}")


def read_native_level_name(directory):
    """Decode the native save name through the shared properties parser.

    Startup selection and restore staging validation must agree on file-reader
    escaping, continuations, encodings and the last-definition rule.
    """
    from select_resource_pack import read_properties

    properties = Path(directory) / "server.properties"
    if not properties.is_file():
        return "world"
    try:
        selected = read_properties(properties).get("level-name", "world")
    except OSError as error:
        raise VerificationError(f"cannot read server.properties {properties}: {error}") from error
    _checked_save_name(selected)
    # Bind the declared name through the same platform path rules as startup.
    _path(directory, selected, "native save")
    return selected


def _validate_instance_tree(root):
    """A linked plugin database or save is just as unsafe as a linked root."""
    checked_path(root)
    if not root.is_dir():
        raise VerificationError(f"prepared instance directory is missing: {root}")
    def refuse(error):
        raise VerificationError(f"cannot inspect instance tree: {error}") from error
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=refuse):
        for name in dirs + files:
            path = Path(directory) / name
            checked_path(path, directory=name in dirs)
            if name in files and path.stat().st_nlink > 1:
                raise VerificationError(f"instance files must not share hard links: {path}")


# Top-level entries that are never native saves; matched case-insensitively.
SINGLE_WORLD_RESERVED_TOP_LEVEL = frozenset((
    ".instance-control", ".tmp", ".duplicacy", ".paper", "logs", "crash-reports",
    "cache", "libraries", "versions", "config", "plugins", "packs",
))


def validate_single_world(data_dir, selected_world=None):
    """Enforce one native save per instance (per-world per-instance invariant).

    Directories holding a level.dat other than the primary save and its legal
    same-level dimension companions (<save>_nether, <save>_the_end) refuse the
    operation: each world must be its own catalog v2 instance.
    """
    data_dir = checked_path(data_dir, directory=True)
    saves = []
    for entry in sorted(data_dir.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name.casefold() in SINGLE_WORLD_RESERVED_TOP_LEVEL:
            continue
        try:
            metadata = entry.lstat()
        except OSError as error:
            raise VerificationError(f"cannot inspect instance tree: {error}") from error
        if not stat.S_ISDIR(metadata.st_mode):
            continue
        marker = entry / "level.dat"
        try:
            marker_metadata = marker.lstat()
        except OSError:
            continue
        if not stat.S_ISREG(marker_metadata.st_mode):
            continue
        saves.append(entry.name)
    if not saves:
        return
    if selected_world is not None:
        primary = selected_world
    else:
        properties = data_dir / "server.properties"
        if properties.is_file():
            from select_resource_pack import read_properties
            primary = read_properties(properties).get("level-name", "world")
        else:
            primary = saves[0]
    companions = {f"{primary}_nether".casefold(), f"{primary}_the_end".casefold()}
    extra = [name for name in saves
             if name.casefold() != primary.casefold() and name.casefold() not in companions]
    if extra:
        raise VerificationError(
            f"multiple native saves detected under {data_dir} ({', '.join(extra)} alongside "
            f"{primary}); split each world into its own catalog v2 instance (per-world per-instance)"
        )


def _profile(root, value):
    require_text(value, "profile")
    parts = value.split("/")
    if len(parts) != 2 or parts[0] != "profiles":
        raise VerificationError("profile must be profiles/<profile-id>")
    _id(parts[1], "profile ID")
    directory = _path(root, value, "profile")
    path = checked_path(directory / "profile.json", directory=False)
    try:
        payload = path.read_bytes()
    except OSError as error:
        raise VerificationError(f"cannot decode JSON {path}: {error}") from error
    document = _descriptor(_parse_json(payload, path))
    return directory, path, document, payload


def _catalog_document(root, catalog_path):
    root = checked_path(root)
    catalog = _path(root, str(catalog_path or "settings/instances.json"), "catalog", directory=False)
    if not catalog.exists():
        raise VerificationError("settings/instances.json schema_version 2 is required; stop/backup with the prior release, then migrate the deployment offline")
    document = read_json(catalog)
    if not isinstance(document, dict) or type(document.get("schema_version")) is not int or document["schema_version"] != 2:
        raise VerificationError("catalog schema_version must be integer 2; stop/backup with the prior release, then migrate offline")
    return root, catalog, document


def _control_fields(root, document):
    try:
        identity = str(uuid.UUID(document.get("deployment_id")))
        if identity != document["deployment_id"] or uuid.UUID(identity).int == 0:
            raise ValueError("use a nonzero canonical lowercase UUID")
    except (ValueError, TypeError, AttributeError) as error:
        raise VerificationError(f"deployment_id must be a stable UUID: {error}") from error
    control = _path(root, document.get("control_dir"), "control_dir")
    timeout_values = document.get("timeouts", {})
    _object(timeout_values, (), ("announce", "stop", "ready"), "timeouts")
    for key, value in timeout_values.items():
        minimum, maximum = (0, 300) if key == "announce" else (1, 3600)
        if type(value) is not int or not minimum <= value <= maximum:
            raise VerificationError(f"timeouts.{key} must be integer {minimum}..{maximum}")
    return identity, control, Timeouts(**timeout_values)


def load_deployment(root, catalog_path=None):
    root, catalog, document = _catalog_document(root, catalog_path)
    _object(document, ("schema_version", "deployment_id", "default_instance", "control_dir", "entry", "instances", "backup"),
            ("timeouts",), "catalog")
    identity, control, timeouts = _control_fields(root, document)
    policy = decode_backup_policy(document["backup"])
    default = _id(document["default_instance"], "default_instance")
    raw_entry = document["entry"]
    _object(raw_entry, ("java_target", "signalling_target", "media_target", "geyser_advertise_address"), label="entry")
    entry = EntryContract(*(parse_endpoint(raw_entry[name], name, local=True)
                            for name in ("java_target", "signalling_target", "media_target")),
                          str(parse_endpoint(raw_entry["geyser_advertise_address"], "geyser_advertise_address")))
    if entry.java_target.port in {entry.signalling_target.port, 25566, 25567, 25564, 8000}:
        raise VerificationError("Java target collides with signalling or a reserved entry listener")
    if any(endpoint.port in {25566, 25567, 25564, 8000} for endpoint in (entry.signalling_target, entry.media_target)):
        raise VerificationError("Geyser target collides with a reserved entry listener")
    if not isinstance(document["instances"], dict) or not document["instances"]:
        raise VerificationError("instances must be a nonempty object")
    instances = {}
    for name, declaration in document["instances"].items():
        _id(name)
        _object(declaration, ("profile", "directory", "settings", "java"), label=f"instance {name}")
        data = _path(root, declaration["directory"], "instance directory")
        settings_path = _path(root, declaration["settings"], "instance settings", directory=False)
        settings = read_host_settings(settings_path)
        profile_dir, profile_path, profile, payload = _profile(root, declaration["profile"])
        java = str(_path(root, declaration["java"], "java executable", directory=False))
        output = checked_path(root / ".tmp/startup" / name / "server.properties", directory=False)
        context = InstanceContext(root, identity, name, catalog, profile_dir, profile_path, freeze(profile), payload,
                                  hashlib.sha256(payload).hexdigest(), profile_dir / "runtime.lock.json",
                                  profile_dir / "config.lock.json", profile_dir / "config",
                                  data, settings_path, freeze(settings), freeze(declaration), java,
                                  tuple(profile["jvm_args"]), profile["java_major"], profile["minecraft_version"],
                                  output, control, (), (), (), entry, timeouts, policy,
                                  freeze({key: value for key, value in document.items() if key != "backup"}))
        instances[name] = context
    if default not in instances:
        raise VerificationError("default_instance does not name a declared instance")
    source_roots = _source_roots(root, catalog)
    _validate_layout(root, control, source_roots, instances)
    protected = tuple(dict.fromkeys([*source_roots, control, root / "public/packs",
                                     *[context.data_dir for context in instances.values()],
                                     *[context.settings_path for context in instances.values()],
                                     *[context.config_dir for context in instances.values()]]))
    bases = _backup_bases(root, policy, protected)
    for name, context in instances.items():
        instances[name] = replace(context, backup_bases=bases, backup_targets=bases, protected_paths=protected)
    return DeploymentContext(root, identity, catalog, default, control, entry, timeouts, freeze(instances), policy, bases)


def _source_roots(root, catalog):
    return (catalog, root / "settings", root / "profiles", root / "baselines", root / ".tmp/startup")


def _validate_layout(root, control, source_roots, instances):
    source_paths = list(source_roots)
    settings_paths = [context.settings_path for context in instances.values()]
    public_root = root / "public/packs"
    for path in [control, *source_paths, *settings_paths,
                 *(context.profile_dir for context in instances.values()),
                 *(context.data_dir for context in instances.values())]:
        if overlaps(public_root, path):
            raise VerificationError("public/packs overlaps a declared source/settings/data/control path")
    source_paths.append(public_root)
    for index, first in enumerate(settings_paths):
        if any(overlaps(first, second) for second in settings_paths[index + 1:]):
            raise VerificationError("instances must use separate settings files")
    source_paths += settings_paths
    for source in source_paths:
        if overlaps(control, source):
            raise VerificationError(f"control_dir overlaps source/settings paths: {source}")
    data_roots = []
    for context in instances.values():
        for protected in [control, *source_paths, *data_roots]:
            if overlaps(context.data_dir, protected):
                raise VerificationError(f"instance directory overlaps another data/source/control path: {context.data_dir}")
        data_roots.append(context.data_dir)


def _backup_bases(root, policy, protected):
    result = []
    local_paths = []
    for raw in policy.targets:
        if is_remote_target(raw):
            result.append(raw)
            continue
        path = _path(root, raw, "backup target")
        for source in protected:
            if overlaps(path, source):
                raise VerificationError(f"backup target overlaps protected path: {path} / {source}")
        if any(overlaps(path, other) for other in local_paths):
            raise VerificationError("backup targets must not duplicate or contain one another")
        local_paths.append(path)
        result.append(path)
    return tuple(str(path) for path in result)


def validate_profile_runtime(context, lock):
    """Bind an already validated runtime lock to the selected profile release."""
    server = next(artifact for artifact in lock["artifacts"] if artifact["kind"] == "server")
    if server["version"] != context.minecraft_version or not server.get("build"):
        raise VerificationError("profile release/build does not match its exact runtime lock")


def validate_profile_bundle(context):
    """Validate sources without rendering/resolving unrelated env credentials."""
    from apply_config import classify, read_manifest

    validate_sources(context)
    lock_path = checked_path(context.runtime_lock_path, directory=False)
    lock = read_lock(lock_path)
    validate_profile_runtime(context, lock)
    manifest = read_manifest(checked_path(context.config_lock_path, directory=False))
    declared = {name for entry in manifest.values() for name in entry["placeholders"]}
    unknown = set(context.settings_document["values"]) - declared
    if unknown:
        raise VerificationError(f"settings names {min(unknown)}, which no template declares")
    payloads = {}
    for relative, entry in manifest.items():
        if entry["class"] != "source" or classify(relative) != "source":
            raise VerificationError(f"profile template is not source configuration: {relative}")
        template = checked_path(context.config_dir / relative, directory=False)
        payload = template.read_bytes()
        if hashlib.sha256(payload).hexdigest() != entry["sha256"].lower():
            raise VerificationError(f"profile template drifted: {relative}")
        payloads[relative] = payload
    for path in context.config_dir.rglob("*"):
        checked_path(path, directory=path.is_dir())
        if path.is_file() and path.relative_to(context.config_dir).as_posix() not in manifest:
            raise VerificationError(f"profile template is absent from config lock: {path}")
    return lock


def validate_sources(context):
    """A selected immutable context cannot silently accept edited source inputs."""
    actual = fingerprint(checked_path(context.profile_path, directory=False))
    if actual != context.profile_sha256:
        raise VerificationError("profile descriptor changed after instance selection")
    if context.settings_path.exists():
        actual_settings = freeze(read_host_settings(checked_path(context.settings_path, directory=False)))
        if actual_settings != context.settings_document:
            raise VerificationError("host settings changed after instance selection")
    else:
        raise VerificationError("host settings disappeared after instance selection")
    # Re-decode the full catalog so unknown/duplicate keys and edits to another
    # protected instance cannot evade containment checks at use time.
    actual = load_deployment(context.repository, context.catalog_path).instances.get(context.instance_id)
    if actual is None or any(getattr(actual, name) != getattr(context, name) for name in (
            "deployment_id", "catalog_instance", "entry", "timeouts", "control_dir", "protected_paths",
            "backup_policy", "backup_bases", "profile_sha256", "settings_document", "catalog_layout")):
        raise VerificationError("catalog changed after instance selection")


def validate_policy_binding(previous, current):
    if any(getattr(previous, name) != getattr(current, name) for name in (
            "repository", "catalog_path", "deployment_id", "control_dir", "backup_policy", "backup_bases")):
        raise VerificationError("deployment ownership or backup policy changed; stop and restart the owner explicitly")


def resolve_context(root, instance=None):
    return load_deployment(root).select(instance)
