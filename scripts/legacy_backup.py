"""Read-only, standalone verification of flat and layout2/3/4/5 backups.

Run ``python -B scripts/legacy_backup.py SNAPSHOT [--json]`` on an explicit
snapshot directory. This tool has no dependency on the current deployment code,
settings, disks recorded in provenance, or credentials. It never restores,
copies, prunes, changes permissions, or acquires a lock. Check an offline copy;
a changing tree is refused rather than locked.

Flat verification requires exact payload coverage, a stronger check than the
old ``sha256sum -c MANIFEST.txt`` recipe. Historical provenance never uses today's
settings/admission schemas. Layout4 retains its frozen semantic checks for
catalog, admission2, reports, templates, tooling and recovery. Layout5 also
retains optional observation and local pack asset semantics; earlier source
documents remain historical opaque bytes. Layout6 belongs to verify_backup.py.
"""

import argparse
from collections.abc import Mapping
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import sys
from uuid import UUID
from urllib.parse import urlsplit


WINDOWS_DEVICE = re.compile(
    r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])", re.IGNORECASE
)
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]*")
LAYOUT2_STAMP = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9]{6}")
FLAT_HEADER = re.compile(
    r"# Paper backup ([0-9]{8}-[0-9]{6})(?: \(files excluding MANIFEST.txt/COMPLETE\))?"
)
REQUIRED_SOURCES = frozenset({
    "profile.json", "admission.json", "runtime.lock.json", "config.lock.json",
    "settings.json", "catalog.json",
})
METADATA_FIELDS = frozenset({
    "layout_version", "deployment_id", "instance_id", "effective_save",
    "generation", "provenance_source", "implementation_revision", "created_at",
    "argv", "source_sha256",
})


class LegacyBackupError(ValueError):
    """The explicit historical snapshot is unsafe, incomplete, or unsupported."""


@dataclass(frozen=True)
class VerificationReport:
    snapshot: str
    format: str
    created_at: str
    files_verified: int
    deployment_id: str | None = None
    instance_id: str | None = None
    provenance_source: str | None = None
    notes: tuple[str, ...] = ()


def _signature(metadata, *, bridge=False):
    # Access times can legitimately change during a read; no other observed
    # change is acceptable for an offline snapshot.
    # Windows lstat and fstat disagree about ctime on some Python versions;
    # birthtime is the common creation timestamp. File identity and mtime still
    # detect replacement/edits. POSIX retains its metadata-change timestamp.
    changed = (getattr(metadata, "st_birthtime_ns", metadata.st_ctime_ns)
               if os.name == "nt" else metadata.st_ctime_ns)
    mode = metadata.st_mode
    if bridge and os.name == "nt":
        # Windows path stat infers execute bits from extensions such as .cmd;
        # descriptor stat cannot. Preserve full mode checks within each API.
        mode &= ~(stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return (metadata.st_dev, metadata.st_ino, mode, metadata.st_nlink,
            metadata.st_size, metadata.st_mtime_ns, changed)


def _check_kind(path, metadata, *, directory):
    if (stat.S_ISLNK(metadata.st_mode)
            or getattr(metadata, "st_file_attributes", 0) & 0x400):
        raise LegacyBackupError(f"links and junctions are not allowed: {path}")
    if directory:
        if not stat.S_ISDIR(metadata.st_mode):
            raise LegacyBackupError(f"expected a directory: {path}")
    elif not stat.S_ISREG(metadata.st_mode):
        raise LegacyBackupError(f"expected a regular file, not a special file: {path}")
    elif metadata.st_nlink != 1:
        raise LegacyBackupError(f"hardlinked files are not allowed: {path}")


def _checked_path(path, *, directory):
    # Do not resolve first: it would hide an input symlink or a parent traversal.
    path = Path(path)
    if ".." in path.parts:
        raise LegacyBackupError("snapshot paths must not contain parent traversal")
    path = path.absolute()
    if os.name == "nt":
        for part in path.parts[1:]:
            _relative(part)
    for parent in reversed(path.parents):
        _check_kind(parent, parent.lstat(), directory=True)
    metadata = path.lstat()
    _check_kind(path, metadata, directory=directory)
    return path, metadata


def _relative(name):
    if (not isinstance(name, str) or not name
            or any(ord(char) < 32 or ord(char) == 127 for char in name)
            or any(char in name for char in '\\:<>"|?*')):
        raise LegacyBackupError(f"unsafe snapshot relative path: {name!r}")
    for part in name.split("/"):
        if (part in ("", ".", "..") or part.endswith((" ", "."))
                or WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" "))):
            raise LegacyBackupError(f"unsafe snapshot relative path: {name!r}")
    return name


def _inventory(snapshot):
    """Inspect every entry, including empty directories and envelope markers."""
    _, root_metadata = _checked_path(snapshot, directory=True)
    files, signatures, aliases = {}, {"": _signature(root_metadata)}, set()
    pending = [snapshot]
    while pending:
        directory = pending.pop()
        _checked_path(directory, directory=True)
        with os.scandir(directory) as entries:
            for entry in entries:
                path = directory / entry.name
                relative = _relative(path.relative_to(snapshot).as_posix())
                if relative.casefold() in aliases:
                    raise LegacyBackupError(f"aliased snapshot path: {relative}")
                aliases.add(relative.casefold())
                # Windows DirEntry.stat can return zero identity/link counts;
                # lstat supplies the same real file information as fstat below.
                metadata = path.lstat()
                is_directory = stat.S_ISDIR(metadata.st_mode)
                _check_kind(path, metadata, directory=is_directory)
                signatures[relative] = _signature(metadata)
                if is_directory:
                    pending.append(path)
                else:
                    files[relative] = path
    return files, signatures


def _blocks(path):
    """Only open inspected regular files, and detect replacement while reading."""
    path, before = _checked_path(path, directory=False)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    # A replaced FIFO must not block between the check and open.
    flags |= getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(path, flags)
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        _check_kind(path, opened, directory=False)
        if _signature(opened, bridge=True) != _signature(before, bridge=True):
            raise LegacyBackupError(f"snapshot file changed before reading: {path}")
        while block := stream.read(1024 * 1024):
            yield block
        after = os.fstat(stream.fileno())
    _, current = _checked_path(path, directory=False)
    if _signature(opened) != _signature(after) or _signature(before) != _signature(current):
        raise LegacyBackupError(f"snapshot file changed while reading: {path}")


def _read(path, *, limit=None):
    if limit is None:
        return b"".join(_blocks(path))
    _, metadata = _checked_path(path, directory=False)
    if metadata.st_size > limit:
        raise LegacyBackupError("archived provenance exceeds its byte limit")
    chunks, size = [], 0
    for block in _blocks(path):
        size += len(block)
        if size > limit:
            raise LegacyBackupError("archived provenance exceeds its byte limit")
        chunks.append(block)
    return b"".join(chunks)


def _digest(path):
    digest = hashlib.sha256()
    for block in _blocks(path):
        digest.update(block)
    return digest.hexdigest()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise LegacyBackupError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise LegacyBackupError(f"non-JSON numeric constant: {value}")


def _read_metadata(path):
    value = json.loads(_read(path).decode("utf-8"), object_pairs_hook=_unique_object,
                       parse_constant=_invalid_constant)
    if not isinstance(value, dict):
        raise LegacyBackupError("snapshot metadata must be a JSON object")
    return value


def _deployment_id(value):
    try:
        valid = isinstance(value, str) and str(UUID(value)) == value
    except ValueError:
        valid = False
    if not valid:
        raise LegacyBackupError("snapshot deployment_id must be a canonical UUID")


def _instance_id(value):
    if (not isinstance(value, str) or not IDENTIFIER.fullmatch(value)
            or WINDOWS_DEVICE.fullmatch(value)):
        raise LegacyBackupError("snapshot instance_id must be a safe lowercase identifier")


def _manifest(lines, *, flat, assets=False):
    result, aliases = {}, set()
    for line in lines:
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match is None:
            raise LegacyBackupError("invalid snapshot hash manifest")
        digest, name = match.groups()
        if flat:
            if not name.startswith("./"):
                raise LegacyBackupError("flat manifest paths must start with one ./")
            name = name[2:]
        _relative(name)
        if flat:
            if name in {"MANIFEST.txt", "COMPLETE"}:
                raise LegacyBackupError("flat manifest must not include its own envelope")
        elif name != "snapshot.json" and not name.startswith(
                ("data/", "provenance/", "assets/") if assets else ("data/", "provenance/")):
            raise LegacyBackupError("snapshot payload is outside its historical envelope")
        if name.casefold() in aliases:
            raise LegacyBackupError(f"duplicate or aliased manifest path: {name}")
        aliases.add(name.casefold())
        result[name] = digest
    return result


def _verify_payload(files, entries, *, manifest):
    actual = {name: path for name, path in files.items() if name not in {manifest, "COMPLETE"}}
    if actual.keys() != entries.keys():
        raise LegacyBackupError("snapshot manifest does not cover the exact payload")
    for name, path in actual.items():
        if _digest(path) != entries[name]:
            raise LegacyBackupError(f"snapshot checksum mismatch: {name}")
    return len(actual)


def _flat(snapshot, files, *, deployment_id, instance_id):
    if deployment_id is not None or instance_id is not None:
        raise LegacyBackupError("flat snapshots contain no deployment or instance identity evidence")
    lines = _read(files["MANIFEST.txt"]).decode("utf-8").splitlines()
    header = FLAT_HEADER.fullmatch(lines[0]) if lines else None
    if header is None:
        raise LegacyBackupError("flat MANIFEST.txt requires its historical Paper backup header")
    entries = _manifest(lines[1:], flat=True)
    count = _verify_payload(files, entries, manifest="MANIFEST.txt")
    return VerificationReport(
        str(snapshot), "flat", header.group(1), count,
        notes=("No deployment/instance identity or retention-policy evidence is present.",
               "Exact file coverage is checked, beyond the historical sha256sum -c recipe.",
               "Integrity verification does not establish save compatibility or runtime admission."),
    )


def _historical_layout3_mapping(mapping, metadata):
    """Frozen layout3 catalog/policy rules, deliberately independent of core.

    All other provenance, including retired settings and admission1, remains
    opaque historical bytes. Recorded disks are pure path syntax only.
    """
    required = {"schema_version", "deployment_id", "instance_id", "instance",
                "backup", "backup_resolved_targets"}
    if not required <= mapping.keys() or mapping.keys() - required - {"entry"}:
        raise LegacyBackupError("layout3 selected catalog fields are incomplete or unknown")
    if type(mapping["schema_version"]) is not int or mapping["schema_version"] != 2:
        raise LegacyBackupError("layout3 selected catalog schema_version must be 2")
    _deployment_id(mapping["deployment_id"])
    _instance_id(mapping["instance_id"])
    if any(mapping[name] != metadata[name] for name in ("deployment_id", "instance_id")):
        raise LegacyBackupError("snapshot catalog provenance identity mismatch")
    instance = mapping["instance"]
    if (not isinstance(instance, dict)
            or instance.keys() != {"profile", "directory", "settings", "java"}
            or any(not isinstance(value, str) for value in instance.values())):
        raise LegacyBackupError("layout3 selected catalog instance fields are invalid")
    if "entry" in mapping:
        entry = mapping["entry"]
        if (not isinstance(entry, dict) or entry.keys() != {
                "java_target", "signalling_target", "media_target", "geyser_advertise_address"}
                or any(not isinstance(value, str) for value in entry.values())):
            raise LegacyBackupError("layout3 selected catalog entry fields are invalid")
    policy = mapping["backup"]
    if not isinstance(policy, dict) or policy.keys() != {"targets", "keep", "require_all", "cold_start"}:
        raise LegacyBackupError("layout3 backup policy fields are invalid")
    targets = policy["targets"]
    if not isinstance(targets, list) or not targets:
        raise LegacyBackupError("layout3 backup targets must be nonempty")
    for target in targets:
        _recorded_text(target)
        if target.startswith("env:") or any(token in target for token in ("${", "<", ">")):
            raise LegacyBackupError("layout3 backup targets must be literal paths")
    if len({value.casefold() for value in targets}) != len(targets):
        raise LegacyBackupError("layout3 backup targets contain duplicate paths")
    cold = policy["cold_start"]
    if (type(policy["keep"]) is not int or policy["keep"] < 1
            or type(policy["require_all"]) is not bool
            or not isinstance(cold, dict) or cold.keys() != {"enabled", "min_interval_minutes"}
            or type(cold["enabled"]) is not bool
            or type(cold["min_interval_minutes"]) is not int or cold["min_interval_minutes"] < 0):
        raise LegacyBackupError("layout3 backup policy values are invalid")
    bases = mapping["backup_resolved_targets"]
    if not isinstance(bases, list) or len(bases) != len(targets):
        raise LegacyBackupError("layout3 recorded targets must correspond to declared targets")
    parts = []
    for value in bases:
        _recorded_text(value)
        windows = PureWindowsPath(value)
        path = windows if windows.drive else PurePosixPath(value)
        if not path.is_absolute() or value.startswith(("\\\\", "//")) or ".." in path.parts:
            raise LegacyBackupError("layout3 recorded targets must be canonical absolute local paths")
        if windows.drive:
            if (not re.fullmatch(r"[A-Za-z]:", windows.drive)
                    or value not in (str(windows), windows.as_posix())
                    or any(part.endswith((" ", ".")) or any(c in ':*?"<>|' for c in part)
                           or re.search(r"~[0-9]+(?:\.|$)", part)
                           or WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" "))
                           for part in path.parts[1:])):
                raise LegacyBackupError("layout3 invalid recorded Windows backup target")
        elif "\\" in value or str(path) != value:
            raise LegacyBackupError("layout3 invalid recorded POSIX backup target")
        key = tuple(part.casefold() for part in path.parts)
        if any(key[:len(other)] == other or other[:len(key)] == key for other in parts):
            raise LegacyBackupError("layout3 recorded backup targets overlap")
        parts.append(key)


def _recorded_text(value):
    if (not isinstance(value, str) or not value.strip()
            or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value)):
        raise LegacyBackupError("layout3 recorded backup path is invalid")


# Frozen layout4 semantic contract from e2c0cca965cb4ac4c3958aa512e264dd29cc15dc.
# Keep these pure validators independent of operational modules. Names are scoped
# to layout4; accepted historical schemas must not follow current core changes.
# Only referenced pure functions/constants are retained: no original-path IO,
# credentials, installation, admission publication or runtime probes.

# Frozen pure definitions from verify_runtime.py.

def _l4_require_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise LegacyBackupError(f"{label} must be a nonblank string")
    if any(ord(character) < 32 for character in value):
        raise LegacyBackupError(f"{label} must not contain control characters")
    if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise LegacyBackupError(f"{label} must not contain unpaired Unicode surrogates")
    return value


def _l4_relative_path(value, label):
    value = _l4_require_text(value, label)
    parts = value.split("/")
    if (
        any(part in ("", ".", "..") or part.endswith((" ", ".")) for part in parts)
        or any(character in value for character in '\\:<>"|?*')
    ):
        raise LegacyBackupError(f"{label} must be a normalized relative POSIX path: {value!r}")
    return PurePosixPath(value)


def _l4_require_url(value, label):
    value = _l4_require_text(value, label)
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme in ("http", "https") and parsed.hostname
        parsed.port  # Validate malformed ports as well as malformed host syntax.
    except ValueError as error:
        raise LegacyBackupError(f"{label} is not a valid HTTP(S) URL: {error}") from error
    if not valid or any(character.isspace() for character in value):
        raise LegacyBackupError(f"{label} must be an absolute HTTP(S) URL")


def _l4_unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise LegacyBackupError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _l4_parse_lock(payload, label="<memory>"):
    """Validate captured lock bytes with the same schema as the file reader."""
    try:
        if isinstance(payload, bytes):
            payload = payload.decode("utf-8")
        lock = json.loads(payload, object_pairs_hook=_l4_unique_json_object)
    except (UnicodeError, ValueError) as error:
        raise LegacyBackupError(f"cannot read lock {label}: {error}") from error
    if not isinstance(lock, dict):
        raise LegacyBackupError("lock must be a JSON object")
    if type(lock.get("schema_version")) is not int or lock["schema_version"] != 1:
        raise LegacyBackupError("schema_version must be the integer 1")
    if "notes" in lock and not isinstance(lock["notes"], str):
        raise LegacyBackupError("lock notes must be a string")
    directories = lock.get("datapack_directories")
    if not isinstance(directories, list):
        raise LegacyBackupError("datapack_directories must be an array")
    directory_keys = set()
    for index, directory in enumerate(directories):
        _l4_relative_path(directory, f"datapack_directories[{index}]")
        if directory.casefold() in directory_keys:
            raise LegacyBackupError(f"duplicate datapack directory: {directory}")
        directory_keys.add(directory.casefold())

    artifacts = lock.get("artifacts")
    if not isinstance(artifacts, list):
        raise LegacyBackupError("artifacts must be an array")
    ids, paths = set(), set()
    server_count = 0
    for index, artifact in enumerate(artifacts):
        label = f"artifacts[{index}]"
        if not isinstance(artifact, dict):
            raise LegacyBackupError(f"{label} must be an object")
        for field in ("id", "kind", "version"):
            _l4_require_text(artifact.get(field), f"{label}.{field}")
        path = _l4_relative_path(artifact.get("path"), f"{label}.path")
        _l4_require_url(artifact.get("source"), f"{label}.source")
        _l4_digest = artifact.get("sha256")
        if not isinstance(_l4_digest, str) or re.fullmatch(r"[0-9a-fA-F]{64}", _l4_digest) is None:
            raise LegacyBackupError(f"{label}.sha256 must contain exactly 64 hexadecimal digits")
        if "build" in artifact:
            _l4_require_text(artifact["build"], f"{label}.build")
        if "notes" in artifact and not isinstance(artifact["notes"], str):
            raise LegacyBackupError(f"{label}.notes must be a string")
        if "download_url" in artifact:
            _l4_require_url(artifact["download_url"], f"{label}.download_url")
        if artifact["id"] in ids:
            raise LegacyBackupError(f"duplicate artifact id: {artifact['id']}")
        if str(path).casefold() in paths:
            raise LegacyBackupError(f"duplicate artifact path: {path}")
        ids.add(artifact["id"])
        paths.add(str(path).casefold())

        kind = artifact["kind"]
        if kind == "server":
            server_count += 1
            valid_scope = str(path) == "paper-server.jar"
        elif kind == "plugin":
            valid_scope = str(path.parent) == "plugins" and path.suffix.lower() == ".jar"
        elif kind == "datapack":
            valid_scope = str(path.parent) in directories and path.suffix.lower() == ".zip"
        else:
            raise LegacyBackupError(f"{label}.kind must be server, plugin, or datapack")
        if not valid_scope:
            raise LegacyBackupError(f"{label}.path is outside the {kind} installation scope: {path}")
    if server_count != 1:
        raise LegacyBackupError("artifacts must declare exactly one server at paper-server.jar")
    return lock


# Frozen pure definitions from backup_policy.py.

@dataclass(frozen=True)
class _l4_BackupPolicy:
    targets: tuple[str, ...]
    keep: int
    require_all: bool
    cold_enabled: bool
    cold_min_interval_minutes: int


def _l4_decode_backup_policy(document):
    if not isinstance(document, dict) or set(document) != {"targets", "keep", "require_all", "cold_start"}:
        raise LegacyBackupError("backup must contain exactly targets, keep, require_all and cold_start")
    targets = document["targets"]
    if not isinstance(targets, list) or not targets:
        raise LegacyBackupError("backup.targets must be a nonempty array of literal paths")
    for target in targets:
        _l4_require_text(target, "backup target")
        if target.startswith("env:") or any(token in target for token in ("${", "<", ">")) or any(ord(c) < 32 or ord(c) == 127 for c in target):
            raise LegacyBackupError("backup.targets must be literal paths without templates or environment references")
    if len({target.casefold() for target in targets}) != len(targets):
        raise LegacyBackupError("backup.targets must not contain duplicate paths")
    if type(document["keep"]) is not int or document["keep"] < 1:
        raise LegacyBackupError("backup.keep must be an integer >= 1")
    if type(document["require_all"]) is not bool:
        raise LegacyBackupError("backup.require_all must be a boolean")
    cold = document["cold_start"]
    if not isinstance(cold, dict) or set(cold) != {"enabled", "min_interval_minutes"}:
        raise LegacyBackupError("backup.cold_start must contain exactly enabled and min_interval_minutes")
    if type(cold["enabled"]) is not bool:
        raise LegacyBackupError("backup.cold_start.enabled must be a boolean")
    if type(cold["min_interval_minutes"]) is not int or cold["min_interval_minutes"] < 0:
        raise LegacyBackupError("backup.cold_start.min_interval_minutes must be an integer >= 0")
    return _l4_BackupPolicy(tuple(targets), document["keep"], document["require_all"],
                        cold["enabled"], cold["min_interval_minutes"])


def _l4_validate_recorded_bases(values, policy):
    """Check archived syntax without resolving paths or probing recorded disks."""
    if not isinstance(values, list) or len(values) != len(policy.targets):
        raise LegacyBackupError("recorded backup targets must correspond to declared targets")
    parts = []
    for value in values:
        _l4_require_text(value, "recorded backup target")
        windows = PureWindowsPath(value)
        path = windows if windows.drive else PurePosixPath(value)
        if (not path.is_absolute() or value.startswith(("\\\\", "//")) or
                ".." in path.parts or any(ord(c) < 32 or ord(c) == 127 for c in value)):
            raise LegacyBackupError("recorded backup targets must be canonical absolute local paths")
        if windows.drive:
            canonical = value == str(windows) or value == windows.as_posix()
            if (not re.fullmatch(r"[A-Za-z]:", windows.drive) or not canonical or
                    any(part.endswith((" ", ".")) or
                        any(c in ':*?"<>|' for c in part) or
                        re.search(r"~[0-9]+(?:\.|$)", part) or
                        WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" "))
                        for part in path.parts[1:])):
                raise LegacyBackupError("invalid recorded Windows backup target")
        elif "\\" in value or str(path) != value:
            raise LegacyBackupError("invalid recorded POSIX backup target")
        key = tuple(part.casefold() for part in path.parts)
        if any(key[:len(other)] == other or other[:len(key)] == key for other in parts):
            raise LegacyBackupError("recorded backup targets overlap")
        parts.append(key)
    return tuple(values)


# Frozen pure definitions from entry_config.py.

_l4_RESERVED_ENTRY_NAMES = frozenset((
    "PAPER_SERVER_PORT", "GEYSER_SIGNAL_PORT", "GEYSER_MEDIA_PORT",
    "GEYSER_ADVERTISE_ADDRESS",
))


# Frozen pure definitions from apply_config.py.

_l4_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


_l4_SOURCE_ROOT_FILES = {
    "server.properties", "bukkit.yml", "spigot.yml", "commands.yml", "permissions.yml",
}


_l4_INSTANCE_TOP_PREFIXES = (
    "world/",
    "logs/",
    "cache/",
    ".paper/",
    "libraries/",
    "versions/",
    "packs/",
)


_l4_INSTANCE_PLUGIN_DIRS = (
    "data/",
    "players/",
    "playerdata/",
    "profiles/",
    "skins/",
    "cache/",
    "tmp/",
    "logs/",
    "nethernet/",
    "locales/",
)


_l4_INSTANCE_SUFFIXES = (
    ".db",
    ".db-shm",
    ".db-wal",
    ".sqlite",
    ".sqlite3",
    ".player",
    ".playerskin",
    ".customskin",
    ".lock",
    ".log",
    ".7z",
    ".zip",
)


_l4_INSTANCE_BASENAMES = (
    "worlds.yml",
    "anchors.yml",
    "key.pem",
    ".license",
    "ops.json",
    "whitelist.json",
    "banned-ips.json",
    "banned-players.json",
    "usercache.json",
    "eula.txt",
    "start.cmd",
)


def _l4_classify(relative):
    """Return the class of a server-relative path: `source` or `instance`."""
    parts = PurePosixPath(relative).parts
    if not parts:
        return "instance"
    if parts[0] not in {"config", "plugins"} and relative not in _l4_SOURCE_ROOT_FILES:
        return "instance"
    if f"{parts[0]}/" in _l4_INSTANCE_TOP_PREFIXES:
        return "instance"
    if parts[0] == "plugins":
        if len(parts) < 3:
            return "instance"
        inside = "/".join(parts[2:])
        for component in _l4_INSTANCE_PLUGIN_DIRS:
            if inside == component or inside.startswith(component):
                return "instance"
    basename = parts[-1]
    if basename in _l4_INSTANCE_BASENAMES or basename.endswith(_l4_INSTANCE_SUFFIXES):
        return "instance"
    return "source"


def _l4_parse_manifest(raw):
    """Decode exactly the manifest bytes captured for this rendering operation."""
    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        manifest = json.loads(raw, object_pairs_hook=_l4_unique_json_object)
    except (ValueError, UnicodeError) as error:
        raise LegacyBackupError(f"manifest is not valid JSON: {error}") from error
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), list):
        raise LegacyBackupError("manifest must hold a `files` list")
    entries = {}
    for entry in manifest["files"]:
        if not isinstance(entry, dict):
            raise LegacyBackupError("manifest entry must be an object")
        for key in ("path", "class", "sha256"):
            if key not in entry:
                raise LegacyBackupError(f"manifest entry is missing {key!r}")
        relative = _l4_relative_path(entry["path"], "manifest path").as_posix()
        if relative in entries:
            raise LegacyBackupError(f"manifest declares {relative} twice")
        specs = {}
        placeholders = entry.get("placeholders", [])
        if placeholders is None:
            placeholders = []
        if not isinstance(placeholders, list):
            raise LegacyBackupError(f"{relative}: placeholders must be an array")
        for placeholder in placeholders:
            if not isinstance(placeholder, dict):
                raise LegacyBackupError(f"{relative}: a placeholder must be an object")
            name = _l4_require_text(placeholder.get("name"), "placeholder name")
            if name in specs:
                raise LegacyBackupError(f"{relative} declares ${{{name}}} twice")
            default = placeholder.get("default")
            if default is not None and not isinstance(default, str):
                raise LegacyBackupError(f"{relative}: default for {name} must be a string")
            specs[name] = default
        entries[relative] = {
            "path": relative,
            "class": _l4_require_text(entry["class"], "manifest class"),
            "sha256": _l4_require_text(entry["sha256"], "manifest sha256"),
            "placeholders": specs,
        }
    return entries


# Frozen pure definitions from host_settings.py.

_l4_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


_l4_WORLD_NAME = re.compile(r"[A-Za-z0-9_-]+")


_l4_SHA1 = re.compile(r"[0-9a-fA-F]{40}")


def _l4_require_world(value):
    if not isinstance(value, str) or not _l4_WORLD_NAME.fullmatch(value):
        raise LegacyBackupError("world name must use ASCII letters, digits, _ or -")
    return value


def _l4_validate_pack_url(value):
    if value == "":
        return
    valid = False
    try:
        parsed = urlsplit(value)
        valid = (
            not any(character.isspace() or ord(character) < 32 or ord(character) == 127
                    for character in value)
            and "\\" not in parsed.netloc
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and (parsed.port is None or 0 < parsed.port <= 65535)
            and (parsed.scheme == "https" or (
                parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
            ))
        )
    except ValueError:
        pass
    if not valid:
        raise LegacyBackupError(
            "value for PACK_URL must be https:// with a host, loopback http://, "
            "or an explicit empty string for no pack"
        )


def _l4_validate_resource_packs(policy):
    if not isinstance(policy, dict) or set(policy) != {"default", "worlds"}:
        raise LegacyBackupError("resource_packs must contain exactly default and worlds")
    if not isinstance(policy["worlds"], dict):
        raise LegacyBackupError("resource_packs worlds must be an object")
    for name in policy["worlds"]:
        _l4_require_world(name)
    for label, descriptor in [("default", policy["default"]), *policy["worlds"].items()]:
        if descriptor is None:
            continue
        if not isinstance(descriptor, dict) or set(descriptor) != {"url", "sha1"}:
            raise LegacyBackupError(f"resource_packs {label}: use null or exactly url and sha1")
        url = _l4_require_text(descriptor["url"], f"resource_packs {label} url")
        if "${" in url or "<" in url or ">" in url:
            raise LegacyBackupError(f"resource_packs {label} url must not contain a placeholder")
        _l4_validate_pack_url(url)
        _l4_digest = descriptor["sha1"]
        if not isinstance(_l4_digest, str) or not _l4_SHA1.fullmatch(_l4_digest):
            raise LegacyBackupError(f"resource_packs {label} sha1 must contain 40 hexadecimal characters")
        descriptor["sha1"] = _l4_digest.lower()


# Frozen pure definitions from instance_context.py.

_l4_SHA256 = re.compile(r"[0-9a-f]{64}")


_l4_BASELINE_SHA256 = "ef3dbc68b013deafdbbee3bebf1ba351671ebcda94a8f136809b7532d5ba2fe1"


_l4_BASELINE_JVM_ARGS = ("-Xms2G", "-Xmx4G", "-XX:+UseG1GC", "-Dpaper.disableStartupVersionCheck=true")


def _l4_canonical_json(document):
    """Bytes used for the synthesized root descriptor's admission digest."""
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _l4_baseline_profile():
    return {"schema_version": 1, "engine": "paper", "minecraft_version": "26.2",
            "java_major": 25, "jvm_args": list(_l4_BASELINE_JVM_ARGS)}


def _l4_object(document, required, optional=(), label="document"):
    if not isinstance(document, dict):
        raise LegacyBackupError(f"{label} must be an object")
    missing, unknown = set(required) - set(document), set(document) - set(required) - set(optional)
    if missing or unknown:
        raise LegacyBackupError(f"{label} keys differ: missing={sorted(missing)}, unknown={sorted(unknown)}")


def _l4_version(document, label):
    if type(document.get("schema_version")) is not int or document["schema_version"] != 1:
        raise LegacyBackupError(f"{label} schema_version must be integer 1")


def _l4_descriptor(document):
    _l4_object(document, ("schema_version", "engine", "minecraft_version", "java_major", "jvm_args"), label="profile")
    _l4_version(document, "profile")
    if document["engine"] != "paper":
        raise LegacyBackupError("only Paper profiles are supported")
    version = document["minecraft_version"]
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,2}", version):
        raise LegacyBackupError("profile must pin a numeric Minecraft release, not a version family or latest")
    if type(document["java_major"]) is not int or not 17 <= document["java_major"] <= 99:
        raise LegacyBackupError("profile java_major must be an explicit validated integer major")
    arguments = document["jvm_args"]
    if not isinstance(arguments, list):
        raise LegacyBackupError("profile jvm_args must be an argv array")
    seen = set()
    allowed_gc = {"-XX:+UseG1GC", "-XX:+UseZGC", "-XX:+UseParallelGC", "-XX:+UseSerialGC"}
    for argument in arguments:
        _l4_require_text(argument, "JVM argument")
        if re.fullmatch(r"-Xm[sx][1-9][0-9]*[kKmMgG]", argument):
            key = argument[:4]
        elif argument in allowed_gc:
            key = "gc"
        elif argument in ("-Dpaper.disableStartupVersionCheck=true", "-Dpaper.disableStartupVersionCheck=false"):
            key = "paper.disableStartupVersionCheck"
        else:
            raise LegacyBackupError(f"unsupported JVM argument: {argument!r}; only heap, GC and approved properties are allowed")
        if key in seen:
            raise LegacyBackupError(f"duplicate or conflicting JVM argument: {key}")
        seen.add(key)
    return document


@dataclass(frozen=True)
class _l4_Endpoint:
    host: str
    port: int

    def __str__(self):
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{host}:{self.port}"


def _l4_parse_endpoint(value, label="endpoint", local=False):
    import ipaddress
    from urllib.parse import urlsplit

    _l4_require_text(value, label)
    try:
        parsed = urlsplit("//" + value)
        if (parsed.username is not None or parsed.password is not None or parsed.path or
                parsed.query or parsed.fragment or not parsed.hostname or parsed.port is None or
                any(c.isspace() for c in value) or "\\" in value or "${" in value):
            raise ValueError("use host:port (bracket IPv6)")
        endpoint = _l4_Endpoint(parsed.hostname, parsed.port)
        if not 1 <= endpoint.port <= 65535:
            raise ValueError("port out of range")
        if local and not ipaddress.ip_address(endpoint.host).is_loopback:
            raise ValueError("target must be a literal loopback address")
        if not local and not re.fullmatch(r"[A-Za-z0-9_.:-]+", endpoint.host):
            raise ValueError("invalid host")
        return endpoint
    except ValueError as error:
        raise LegacyBackupError(f"invalid {label}: {error}") from error


# Frozen pure definitions from admission_evidence.py.

_l4_READINESS_ADAPTER = "paper-geyser-nethernet-v1"


_l4_EVIDENCE_CATEGORIES = frozenset(("build", "java", "plugins", "save", "java_login",
                                 "bedrock_login", "uuid", "real_ip", "packs", "readiness"))


def _l4_report_path(value):
    try:
        relative = _l4_relative_path(value, "admission evidence path")
    except LegacyBackupError as error:
        raise LegacyBackupError("admission evidence path is not portable repository-relative syntax") from error
    if (relative.suffix.lower() not in (".md", ".txt", ".json") or
            any(WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" ")) or
                re.search(r"~[0-9]+(?:\.|$)", part) for part in relative.parts)):
        raise LegacyBackupError("admission evidence path must name an unaliased report")
    return relative


def _l4_validate_admission_shape(document):
    keys = {"schema_version", "profile_sha256", "runtime_lock_sha256", "config_lock_sha256",
            "platforms", "readiness_adapter", "evidence"}
    if not isinstance(document, dict) or set(document) != keys:
        raise LegacyBackupError("admission keys differ from schema2")
    if type(document["schema_version"]) is not int or document["schema_version"] != 2:
        raise LegacyBackupError("admission schema_version must be integer 2; review and migrate existing evidence offline")
    for name in ("profile_sha256", "runtime_lock_sha256", "config_lock_sha256"):
        if not isinstance(document[name], str) or not _l4_SHA256.fullmatch(document[name]):
            raise LegacyBackupError("admission digest is invalid: " + name)
    platforms = document["platforms"]
    if (not isinstance(platforms, list) or not platforms or
            any(not isinstance(value, str) or value not in ("linux", "windows") for value in platforms) or
            len(set(platforms)) != len(platforms)):
        raise LegacyBackupError("admission platforms must be unique tested linux/windows values")
    if document["readiness_adapter"] != _l4_READINESS_ADAPTER:
        raise LegacyBackupError("admission readiness_adapter is not supported")
    evidence = document["evidence"]
    if not isinstance(evidence, dict) or set(evidence) != _l4_EVIDENCE_CATEGORIES:
        raise LegacyBackupError("admission evidence categories differ")
    seen = {}
    for category, item in evidence.items():
        if not isinstance(item, dict) or set(item) != {"path", "sha256"}:
            raise LegacyBackupError("admission evidence fields differ: " + category)
        relative = _l4_report_path(item["path"])
        _l4_digest = item["sha256"]
        if not isinstance(_l4_digest, str) or not _l4_SHA256.fullmatch(_l4_digest):
            raise LegacyBackupError("admission evidence digest is invalid: " + category)
        binding = (str(relative), _l4_digest)
        folded = str(relative).casefold()
        if folded in seen and seen[folded] != binding:
            raise LegacyBackupError("admission evidence contains conflicting paths or digests")
        seen[folded] = binding
    return document


def _l4_decode_admission(payload):
    try:
        def refuse_constant(_):
            raise LegacyBackupError("admission contains non-JSON number")
        document = json.loads(payload.decode("utf-8"), object_pairs_hook=_l4_unique_json_object,
                              parse_constant=refuse_constant)
    except (ValueError, UnicodeError, LegacyBackupError) as error:
        raise LegacyBackupError("cannot decode admission JSON") from error
    return _l4_validate_admission_shape(document)


def _l4_validate_admission_document(document, profile_bytes, runtime_bytes, config_bytes):
    _l4_validate_admission_shape(document)
    for name, payload in (("profile_sha256", profile_bytes), ("runtime_lock_sha256", runtime_bytes),
                          ("config_lock_sha256", config_bytes)):
        if document[name] != hashlib.sha256(payload).hexdigest():
            raise LegacyBackupError("admission is stale or invalid: " + name)
    return document


def _l4_evidence_payload_name(path, _l4_digest):
    relative = _l4_report_path(path)
    if not isinstance(_l4_digest, str) or not _l4_SHA256.fullmatch(_l4_digest):
        raise LegacyBackupError("admission evidence digest is invalid")
    return "evidence/" + _l4_digest + relative.suffix.lower()


# Frozen pure definitions from backup_recovery.py.

_l4_BINDING_KEYS = frozenset(("path_flavor", "repository", "catalog", "profile_dir",
                          "profile_descriptor", "admission", "settings", "data_dir",
                          "control_dir", "root_adapter"))


_l4_EXTERNAL_ASSETS = {
    "implementation": {"status": "external", "reference": "tooling.json"},
    "python": {"status": "external", "reference": "tooling.json"},
    "java": {"status": "external", "reference": "profile.json"},
    "runtime-artifacts": {"status": "external", "reference": "runtime.lock.json"},
    "resource-packs": {"status": "conditional-external", "reference": "settings.json"},
    "entry-services": {"status": "not-captured"},
}


_l4_SOURCE_NAMES = frozenset(("profile.json", "admission.json", "runtime.lock.json",
                          "config.lock.json", "settings.json", "catalog.json",
                          "deployment.json", "tooling.json", "recovery.json"))


def _l4_digest(payload):
    return hashlib.sha256(payload).hexdigest()


def _l4_object_fields(document, required, optional=(), label="recovery document"):
    if (not isinstance(document, dict) or not set(required) <= document.keys()
            or document.keys() - set(required) - set(optional)):
        raise LegacyBackupError(f"{label} fields are incomplete or unknown")


def _l4_decode_json(payload, label):
    def invalid_constant(_value):
        raise ValueError("non-JSON number")

    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=_l4_unique_json_object,
                           parse_constant=invalid_constant)
    except (UnicodeError, ValueError, LegacyBackupError) as error:
        # Keys or malformed content may contain credentials; do not echo them.
        raise LegacyBackupError(f"invalid {label} JSON") from error
    if not isinstance(value, dict):
        raise LegacyBackupError(f"{label} must be an object")
    return value


def _l4_text(value, label):
    if (not isinstance(value, str) or not value.strip()
            or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value)):
        raise LegacyBackupError(f"{label} must be a nonblank literal string")
    return value


def _l4_id(value):
    if (not isinstance(value, str) or not IDENTIFIER.fullmatch(value)
            or WINDOWS_DEVICE.fullmatch(value)):
        raise LegacyBackupError("catalog instance/profile identifier is invalid")
    return value


def _l4_path(value, flavor, *, canonical=True):
    """Parse a local path under the recorded flavor; no host Path operations."""
    _l4_text(value, "recorded path")
    if flavor not in ("posix", "windows"):
        raise LegacyBackupError("recorded path_flavor is invalid")
    if value.startswith(("//", "\\\\")):
        raise LegacyBackupError("recorded network/device paths are unsupported")
    path = (PureWindowsPath if flavor == "windows" else PurePosixPath)(value)
    if flavor == "windows":
        if path.drive and not re.fullmatch(r"[A-Za-z]:", path.drive):
            raise LegacyBackupError("recorded Windows drive is invalid")
        if (path.drive and not path.is_absolute()) or (path.root and not path.drive):
            raise LegacyBackupError("recorded Windows path must not be drive-relative or drive-implicit")
        components = path.parts[1:] if path.anchor else path.parts
        for part in components:
            if not canonical and part in (".", ".."):
                continue
            if (part.endswith((" ", ".")) or any(c in ':*?"<>|' for c in part)
                    or re.search(r"~[0-9]+(?:\.|$)", part)
                    or WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" "))):
                raise LegacyBackupError("recorded Windows path contains an alias or reserved component")
    elif "\\" in value or PureWindowsPath(value).drive:
        raise LegacyBackupError("recorded POSIX path has foreign syntax")
    if canonical and (not path.is_absolute() or ".." in path.parts
                      or value not in {str(path), path.as_posix()}):
        raise LegacyBackupError("recorded binding must be a canonical absolute path")
    return path


def _l4_resolve_declared(repository, value, flavor):
    """Lexically normalize supported declarations, including external ../ paths."""
    raw = _l4_path(value, flavor, canonical=False)
    combined = raw if raw.is_absolute() else repository / raw
    parts = []
    for component in combined.parts[1:]:
        if component == "..":
            if parts:
                parts.pop()
        elif component != ".":
            parts.append(component)
    resolved = type(repository)(combined.anchor, *parts)
    return _l4_path(str(resolved), flavor)


def _l4_overlaps(first, second):
    a, b = (tuple(part.casefold() for part in path.parts) for path in (first, second))
    return a[:len(b)] == b or b[:len(a)] == a


def _l4_entry(document):

    _l4_object_fields(document, ("java_target", "signalling_target", "media_target",
                             "geyser_advertise_address"), label="catalog entry")
    endpoints = [_l4_parse_endpoint(document[name], "catalog entry", local=True)
                 for name in ("java_target", "signalling_target", "media_target")]
    advertised = str(_l4_parse_endpoint(document["geyser_advertise_address"], "catalog entry"))
    if endpoints[0].port in {endpoints[1].port, 25566, 25567, 25564, 8000} or any(
            endpoint.port in {25566, 25567, 25564, 8000} for endpoint in endpoints[1:]):
        raise LegacyBackupError("catalog entry ports conflict")
    return dict(zip(("java_target", "signalling_target", "media_target",
                     "geyser_advertise_address"), [*(str(item) for item in endpoints), advertised]))


def _l4_validate_catalog(deployment, mapping, binding):
    """Validate schema2 as captured data and bind every selected path lexically."""
    _l4_object_fields(binding, _l4_BINDING_KEYS, label="recovery binding")
    if type(binding["root_adapter"]) is not bool:
        raise LegacyBackupError("recovery root_adapter must be boolean")
    flavor = binding["path_flavor"]
    paths = {name: _l4_path(value, flavor) for name, value in binding.items()
             if name not in {"path_flavor", "root_adapter", "profile_descriptor"}}
    descriptor = binding["profile_descriptor"]
    if descriptor is not None:
        descriptor = _l4_path(descriptor, flavor)
    root = paths["repository"]
    _l4_object_fields(deployment, ("schema_version", "deployment_id", "default_instance", "control_dir",
                               "entry", "instances", "backup"), ("timeouts",), "deployment catalog")
    if type(deployment["schema_version"]) is not int or deployment["schema_version"] != 2:
        raise LegacyBackupError("deployment catalog schema_version must be 2")
    try:
        identity = UUID(deployment["deployment_id"])
        if not identity.int or str(identity) != deployment["deployment_id"]:
            raise ValueError("noncanonical UUID")
    except (ValueError, AttributeError, TypeError) as error:
        raise LegacyBackupError("deployment catalog identity is invalid") from error
    _l4_object_fields(mapping, ("schema_version", "deployment_id", "instance_id", "instance", "entry",
                            "backup", "backup_resolved_targets"), label="selected catalog mapping")
    if (type(mapping["schema_version"]) is not int or mapping["schema_version"] != 2
            or mapping["deployment_id"] != deployment["deployment_id"]):
        raise LegacyBackupError("selected catalog identity/schema differs from full catalog")
    instance_id = _l4_id(mapping["instance_id"])
    default = _l4_id(deployment["default_instance"])
    declarations = deployment["instances"]
    if (not isinstance(declarations, dict) or not declarations or default not in declarations
            or instance_id not in declarations):
        raise LegacyBackupError("deployment catalog must contain selected and default instances")
    timeouts = deployment.get("timeouts", {})
    _l4_object_fields(timeouts, (), ("announce", "stop", "ready"), "catalog timeouts")
    for name, value in timeouts.items():
        minimum, maximum = (0, 300) if name == "announce" else (1, 3600)
        if type(value) is not int or not minimum <= value <= maximum:
            raise LegacyBackupError("catalog timeouts value is invalid")
    if _l4_entry(deployment["entry"]) != mapping["entry"]:
        raise LegacyBackupError("selected entry differs from full catalog")
    policy = _l4_decode_backup_policy(deployment["backup"])
    if mapping["backup"] != deployment["backup"]:
        raise LegacyBackupError("selected backup policy differs from full catalog")
    _l4_validate_recorded_bases(mapping["backup_resolved_targets"], policy)
    bases = [_l4_path(value, flavor) for value in mapping["backup_resolved_targets"]]
    if bases != [_l4_resolve_declared(root, value, flavor) for value in policy.targets]:
        raise LegacyBackupError("selected backup targets differ from declared targets")
    if paths["control_dir"] != _l4_resolve_declared(root, deployment["control_dir"], flavor):
        raise LegacyBackupError("catalog control path differs from recovery binding")
    source_paths = [paths["catalog"], root / "settings", root / "profiles", root / "config",
                    root / "runtime.lock.json", root / "config.lock.json", root / ".tmp/startup"]
    evidence_excluded = [paths["catalog"], paths["control_dir"], root / "settings", root / ".tmp",
                         root / "config", root / "runtime.lock.json", root / "config.lock.json"]
    instance_paths = {}
    for name, declaration in declarations.items():
        _l4_id(name)
        _l4_object_fields(declaration, ("profile", "directory", "settings", "java"), label="catalog declaration")
        if declaration["profile"] == ".":
            if name != "legacy" or declaration["directory"] != "server":
                raise LegacyBackupError("catalog root adapter must be legacy/server")
            profile = root
        else:
            value = _l4_text(declaration["profile"], "catalog profile")
            parts = value.split("/")
            if len(parts) != 2 or parts[0] != "profiles":
                raise LegacyBackupError("catalog profile must be profiles/ID")
            _l4_id(parts[1])
            profile = root / value
        data, settings, _java = [_l4_resolve_declared(root, declaration[key], flavor)
                                 for key in ("directory", "settings", "java")]
        instance_paths[name] = (profile, data, settings)
        source_paths.append(settings)
        evidence_excluded.extend((data, settings, profile / "config"))
    settings_paths = [item[2] for item in instance_paths.values()]
    for index, first in enumerate(settings_paths):
        if any(_l4_overlaps(first, second) for second in settings_paths[index + 1:]):
            raise LegacyBackupError("catalog settings paths overlap")
    if any(_l4_overlaps(paths["control_dir"], source) for source in source_paths):
        raise LegacyBackupError("catalog control/source paths overlap")
    data_paths = []
    for _profile, data, _settings in instance_paths.values():
        if any(_l4_overlaps(data, protected) for protected in [paths["control_dir"], *source_paths, *data_paths]):
            raise LegacyBackupError("catalog data/source paths overlap")
        data_paths.append(data)
    protected = [paths["control_dir"], *source_paths, *data_paths]
    if any(_l4_overlaps(base, source) for base in bases for source in protected):
        raise LegacyBackupError("catalog backup targets overlap protected paths")
    selected = declarations[instance_id]
    if mapping["instance"] != selected:
        raise LegacyBackupError("selected declaration differs from full catalog")
    profile, data, settings = instance_paths[instance_id]
    root_adapter = selected["profile"] == "."
    expected_descriptor = None if root_adapter else profile / "profile.json"
    admission = root / "profiles/legacy-root/admission.json" if root_adapter else profile / "admission.json"
    if (binding["root_adapter"] != root_adapter or descriptor != expected_descriptor
            or (paths["profile_dir"], paths["data_dir"], paths["settings"]) != (profile, data, settings)
            or paths["admission"] != admission):
        raise LegacyBackupError("selected paths differ from recovery binding")
    evidence_excluded.extend((admission, profile / "runtime.lock.json", profile / "config.lock.json"))
    if descriptor is not None:
        evidence_excluded.append(descriptor)
    return root, flavor, evidence_excluded


def _l4_settings_document(payload):
    """Fixed layout4 unresolved settings schema; never resolve credentials."""
    settings = _l4_decode_json(payload, "settings")
    _l4_object_fields(settings, ("schema_version", "values"), ("resource_packs",), "settings")
    if type(settings["schema_version"]) is not int or settings["schema_version"] != 1:
        raise LegacyBackupError("archived settings schema_version must be 1")
    values = settings["values"]
    if not isinstance(values, dict):
        raise LegacyBackupError("archived settings values must be an object")
    for name, value in values.items():
        if not _l4_VARIABLE.fullmatch(name) or name in _l4_RESERVED_ENTRY_NAMES:
            raise LegacyBackupError("archived settings input name is invalid or catalog-owned")
        if (not isinstance(value, str) or (not value.strip() and not (name == "PACK_URL" and value == ""))
                or "${" in value or (value.startswith("env:") and not _l4_VARIABLE.fullmatch(value[4:]))):
            raise LegacyBackupError("archived settings input value is invalid")
    if "resource_packs" in settings:
        # This validates only unresolved syntax; no URL is opened or printed.
        _l4_validate_resource_packs(settings["resource_packs"])
    return settings


def _l4_input_inventory(manifest, settings):
    occurrences = {}
    for entry in manifest.values():
        for name, default in entry["placeholders"].items():
            if not _l4_VARIABLE.fullmatch(name):
                raise LegacyBackupError("config placeholder name is invalid")
            occurrences.setdefault(name, []).append(default)
    if set(settings["values"]) - occurrences.keys():
        raise LegacyBackupError("archived settings contains undeclared inputs")
    inputs = []
    for name, defaults in sorted(occurrences.items()):
        if name in _l4_RESERVED_ENTRY_NAMES or (name == "PACK_URL" and "resource_packs" in settings):
            continue
        complete = all(value is not None for value in defaults)
        if name in settings["values"]:
            value = settings["values"][name]
            kind, environment = (("environment-reference", value[4:]) if value.startswith("env:")
                                 else ("literal", None))
        else:
            kind, environment = ("ambient-with-default" if complete else "ambient-required"), name
        inputs.append({"name": name, "kind": kind, "environment": environment, "defaults_complete": complete})
    return inputs


def _l4_config_manifest(payload):

    document = _l4_decode_json(payload, "config lock")
    _l4_object_fields(document, ("schema_version", "files"), ("notes",), "config lock")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise LegacyBackupError("config lock schema_version must be 1")
    return _l4_parse_manifest(payload)


def _l4_validate_provenance(files, implementation_revision):
    """Check exact bytes and semantic relations, returning safe CLI summaries."""

    if not _l4_SOURCE_NAMES <= files.keys() or any(not isinstance(value, bytes) for value in files.values()):
        raise LegacyBackupError("snapshot lacks complete immutable source provenance")
    recovery = _l4_decode_json(files["recovery.json"], "recovery")
    _l4_object_fields(recovery, ("schema_version", "scope", "binding", "inputs", "external_assets"))
    if (type(recovery["schema_version"]) is not int or recovery["schema_version"] != 1
            or recovery["scope"] != "selected-instance" or recovery["external_assets"] != _l4_EXTERNAL_ASSETS):
        raise LegacyBackupError("recovery version, scope or external asset categories are invalid")
    mapping = _l4_decode_json(files["catalog.json"], "selected catalog")
    deployment = _l4_decode_json(files["deployment.json"], "deployment catalog")
    root, flavor, excluded = _l4_validate_catalog(deployment, mapping, recovery["binding"])
    profile = _l4_descriptor(_l4_decode_json(files["profile.json"], "profile"))
    runtime = _l4_parse_lock(files["runtime.lock.json"])
    server = next(item for item in runtime["artifacts"] if item["kind"] == "server")
    if server["version"] != profile["minecraft_version"] or not server.get("build"):
        raise LegacyBackupError("archived profile/runtime release or build differs")
    if recovery["binding"]["root_adapter"] and (
            files["profile.json"] != _l4_canonical_json(_l4_baseline_profile())
            or (server["version"], server["build"], server["sha256"].lower()) != ("26.2", "135", _l4_BASELINE_SHA256)):
        raise LegacyBackupError("archived root adapter differs from baseline")
    admission = _l4_decode_admission(files["admission.json"])
    _l4_validate_admission_document(admission, files["profile.json"], files["runtime.lock.json"], files["config.lock.json"])
    manifest = _l4_config_manifest(files["config.lock.json"])
    expected_names = set(_l4_SOURCE_NAMES)
    template_aliases = set()
    for name, entry in manifest.items():
        relative = _l4_relative_path(name, "config template")
        if (name.casefold() in template_aliases or any(WINDOWS_DEVICE.fullmatch(part.partition(".")[0]) for part in relative.parts)
                or entry["class"] != "source" or _l4_classify(name) != "source"):
            raise LegacyBackupError("archived config template scope or alias is invalid")
        template_aliases.add(name.casefold())
        expected_names.add("config/" + name)
        payload = files.get("config/" + name)
        if payload is None or not _l4_SHA256.fullmatch(entry["sha256"].lower()) or _l4_digest(payload) != entry["sha256"].lower():
            raise LegacyBackupError("archived config template differs from config lock")
        try:
            declared = set(entry["placeholders"])
            actual = set(_l4_PLACEHOLDER.findall(payload.decode("utf-8")))
        except UnicodeError as error:
            raise LegacyBackupError("archived config template must use UTF-8") from error
        if declared != actual:
            raise LegacyBackupError("archived config placeholders differ from config lock")
    settings = _l4_settings_document(files["settings.json"])
    expected_inputs = _l4_input_inventory(manifest, settings)
    inputs = recovery["inputs"]
    if not isinstance(inputs, list):
        raise LegacyBackupError("recovery inputs must be an array")
    for item in inputs:
        _l4_object_fields(item, ("name", "kind", "environment", "defaults_complete"), label="recovery input")
        if type(item["defaults_complete"]) is not bool:
            raise LegacyBackupError("recovery input defaults_complete must be boolean")
    if inputs != expected_inputs:
        raise LegacyBackupError("recovery input inventory differs from captured lock/settings")
    report_bytes = {}
    for item in admission["evidence"].values():
        path = _l4_resolve_declared(root, item["path"], flavor)
        if any(_l4_overlaps(path, protected) for protected in excluded):
            raise LegacyBackupError("archived admission report overlaps protected source/data paths")
        name = _l4_evidence_payload_name(item["path"], item["sha256"])
        expected_names.add(name)
        payload = files.get(name)
        if payload is None or not 0 < len(payload) <= 8 * 1024 * 1024 or _l4_digest(payload) != item["sha256"]:
            raise LegacyBackupError("archived admission report is missing, oversized or corrupt")
        report_bytes[name] = payload
    if sum(map(len, report_bytes.values())) > 64 * 1024 * 1024:
        raise LegacyBackupError("archived admission reports exceed total byte limit")
    if set(files) != expected_names:
        raise LegacyBackupError("snapshot provenance does not have exact source/evidence coverage")
    tooling = _l4_validate_tooling(_l4_decode_json(files["tooling.json"], "tooling"))
    if tooling.revision != implementation_revision:
        raise LegacyBackupError("snapshot implementation revision differs from tooling manifest")
    packs = settings.get("resource_packs")
    pack_count = (sum(item is not None for item in [packs["default"], *packs["worlds"].values()])
                  if packs is not None else None)
    return {"scope": "selected-instance", "deployment_id": mapping["deployment_id"],
            "instance_id": mapping["instance_id"], "catalog_instance_count": len(deployment["instances"]),
            "report_payload_count": len(report_bytes), "inputs": inputs,
            "external_assets": recovery["external_assets"], "java_major": profile["java_major"],
            "runtime_artifact_count": len(runtime["artifacts"]), "enabled_pack_declaration_count": pack_count,
            "tooling_manifest_sha256": tooling.document()["manifest_sha256"],
            "tooling_git_match": tooling.document()["git_match"]}


# Frozen pure definitions from tooling_provenance.py.

_l4_GIT_REVISION = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


_l4_REQUIRED = frozenset(("requirements.txt", "scripts/serverctl.py", "scripts/instance_backup.py",
                      "scripts/instance_context.py", "scripts/instance_lifecycle.py"))


_l4_IGNORED_DIRS = frozenset(("__pycache__", ".tmp", ".pytest_cache"))


def _l4_json(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _l4_operational(name):
    parts = name.split("/")
    return name == "requirements.txt" or (parts[0] == "scripts" and len(parts) > 1 and
        not any(part in _l4_IGNORED_DIRS for part in parts[1:-1]) and Path(name).suffix in (".py", ".sh", ".cmd"))


def _l4_validate_name(name):
    try:
        path = _l4_relative_path(name, "tooling file")
    except LegacyBackupError as error:
        raise LegacyBackupError("tooling contains an unsafe file name") from error
    if (not _l4_operational(name) or any(WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" ")) or
            re.search(r"~[0-9]+(?:\.|$)", part) for part in path.parts)):
        raise LegacyBackupError("tooling file is outside the operational inventory")


@dataclass(frozen=True)
class _l4_Tooling:
    """Canonical immutable observation; document() returns a fresh mutable copy."""
    payload: bytes

    def document(self):
        return json.loads(self.payload)

    @property
    def revision(self):
        document = self.document()
        return (document["git_revision"] if document["git_match"] == "matched"
                else "sha256:" + document["manifest_sha256"])


def _l4_validate_tooling(document):
    keys = {"schema_version", "files", "manifest_sha256", "git_revision", "git_match",
            "requirements_text", "environment"}
    if not isinstance(document, dict) or set(document) != keys:
        raise LegacyBackupError("tooling fields differ")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise LegacyBackupError("tooling schema_version must be integer 1")
    files = document["files"]
    if not isinstance(files, dict) or not _l4_REQUIRED.issubset(files) or list(files) != sorted(files):
        raise LegacyBackupError("tooling inventory must be sorted and include required sources")
    folded = set()
    for name, _l4_digest in files.items():
        _l4_validate_name(name)
        if name.casefold() in folded:
            raise LegacyBackupError("tooling inventory contains case aliases")
        folded.add(name.casefold())
        if not isinstance(_l4_digest, str) or not _l4_SHA256.fullmatch(_l4_digest):
            raise LegacyBackupError("tooling file digest is invalid")
    if document["manifest_sha256"] != hashlib.sha256(_l4_json(files)).hexdigest():
        raise LegacyBackupError("tooling manifest digest differs")
    requirements = document["requirements_text"]
    try:
        if not isinstance(requirements, str) or hashlib.sha256(requirements.encode("utf-8")).hexdigest() != files["requirements.txt"]:
            raise LegacyBackupError("tooling requirements text differs from its digest")
    except UnicodeError as error:
        raise LegacyBackupError("tooling requirements text is invalid UTF-8") from error
    revision, match = document["git_revision"], document["git_match"]
    if (match not in ("matched", "modified", "unavailable") or
            (match == "unavailable" and revision is not None) or
            (match != "unavailable" and (not isinstance(revision, str) or not _l4_GIT_REVISION.fullmatch(revision)))):
        raise LegacyBackupError("tooling Git evidence is inconsistent")
    environment = document["environment"]
    if not isinstance(environment, dict) or set(environment) != {"python_implementation", "python_version", "pyyaml_version"}:
        raise LegacyBackupError("tooling environment fields differ")
    for name, value in environment.items():
        if value is None and name == "pyyaml_version":
            continue
        if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
            raise LegacyBackupError("tooling environment observation is invalid")
    return _l4_Tooling(_l4_json(document))


# Frozen layout5 pure contract from f5c2dec (product 0b7a5d5).
# Shared unchanged validators above remain frozen layout4 helpers. No live core
# imports or recorded-path IO are used. Optional observations are recomputed
# from archived bytes, including absent/invalid/stale states for generations.

_l5_REPORT_LIMIT = 8 * 1024 * 1024
_l5_TOTAL_REPORT_LIMIT = 64 * 1024 * 1024


# Frozen pure definitions from select_resource_pack.py.

_l5_WHITESPACE = " \t\f"


def _l5_logical_lines(text):
    pending = ""
    continuing = False
    lines = re.split(r"\r\n|\r|\n", text)
    for index, natural in enumerate(lines):
        if index == len(lines) - 1 and not natural:
            break
        natural = natural.lstrip(_l5_WHITESPACE)
        if not pending and (not natural or natural.startswith(("#", "!"))):
            continuing = False
            continue
        pending += natural
        backslashes = len(pending) - len(pending.rstrip("\\"))
        continuing = backslashes % 2 == 1
        if continuing:
            pending = pending[:-1]
        else:
            yield pending
            pending = ""
    if continuing:
        yield pending


def _l5_unescape_property(value):
    result = []
    offset = 0
    escapes = {"t": "\t", "n": "\n", "r": "\r", "f": "\f"}
    while offset < len(value):
        character = value[offset]
        offset += 1
        if character == "\\":
            if offset == len(value):
                break
            character = value[offset]
            offset += 1
            if character == "u":
                digits = value[offset:offset + 4]
                if not re.fullmatch(r"[0-9a-fA-F]{4}", digits):
                    raise LegacyBackupError("server.properties contains a malformed Unicode escape")
                character = chr(int(digits, 16))
                offset += 4
            else:
                character = escapes.get(character, character)
        result.append(character)
    return "".join(result).encode("utf-16-be", errors="surrogatepass").decode("utf-16-be", errors="surrogatepass")


def _l5_parse_properties(payload):
    """Decode captured Java Properties bytes with the native last-value rule."""
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError:
        text = payload.decode("iso-8859-1")
    properties = {}
    for line in _l5_logical_lines(text):
        offset = 0
        escaped = False
        while offset < len(line):
            character = line[offset]
            if not escaped and character in _l5_WHITESPACE + "=:":
                break
            escaped = character == "\\" and not escaped
            offset += 1
        raw_key = line[:offset]
        separator = line[offset:offset + 1]
        offset += bool(separator)
        if separator in _l5_WHITESPACE:
            while offset < len(line) and line[offset] in _l5_WHITESPACE:
                offset += 1
            if line[offset:offset + 1] in ("=", ":"):
                offset += 1
        while offset < len(line) and line[offset] in _l5_WHITESPACE:
            offset += 1
        properties[_l5_unescape_property(raw_key)] = _l5_unescape_property(line[offset:])
    return properties


# Frozen pure definitions from resource_pack_assets.py.

_l5_PREFIX = "/packs/"


_l5_ASSET = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.zip")


_l5_SHA1 = re.compile(r"[0-9a-f]{40}")


_l5_SHA256 = re.compile(r"[0-9a-f]{64}")


def _l5_asset_name(value):
    if (not isinstance(value, str) or len(value) > 128 or not _l5_ASSET.fullmatch(value)
            or ".." in value or WINDOWS_DEVICE.fullmatch(value.partition(".")[0])):
        raise LegacyBackupError("pack asset must be a portable flat ZIP name of at most 128 ASCII bytes")
    return value


def _l5_validate_local_descriptor(descriptor):
    name = _l5_asset_name(descriptor["asset"])
    parsed = urlsplit(descriptor["url"])
    if (parsed.path != _l5_PREFIX + name or parsed.query or parsed.fragment
            or "?" in descriptor["url"] or "#" in descriptor["url"]):
        raise LegacyBackupError("local pack URL must have exactly /packs/<asset> with no query or fragment")


def _l5_derive_slots(settings, native_properties):

    if "resource_packs" not in settings:
        native = _l5_parse_properties(native_properties)
        url, sha1 = native.get("resource-pack", ""), native.get("resource-pack-sha1", "")
        return [{"kind": "native", "name": None, "mode": "external" if url else "disabled",
                 "asset": None, "url": url, "sha1": sha1}]
    # The settings decoder normalizes SHA1; never mutate caller-owned frozen inputs.
    def mutable(value):
        if isinstance(value, Mapping):
            return {key: mutable(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [mutable(item) for item in value]
        return value
    policy = mutable(settings["resource_packs"])
    _l5_validate_resource_packs(policy)
    result = []
    for kind, name, descriptor in [("default", None, policy["default"]), *(
            ("world", name, descriptor) for name, descriptor in sorted(policy["worlds"].items()))]:
        result.append({"kind": kind, "name": name,
                       "mode": "disabled" if descriptor is None else "local" if "asset" in descriptor else "external",
                       "asset": descriptor.get("asset") if descriptor else None,
                       "url": descriptor["url"] if descriptor else None,
                       "sha1": descriptor["sha1"] if descriptor else None})
    return result


def _l5_validate_pack_manifest(document, settings, native_properties):
    """Validate archive metadata against captured inputs without host path reads."""
    if (not isinstance(document, dict) or set(document) != {"schema_version", "slots", "assets"}
            or type(document["schema_version"]) is not int or document["schema_version"] != 1):
        raise LegacyBackupError("pack manifest fields differ from schema1")
    if document["slots"] != _l5_derive_slots(settings, native_properties):
        raise LegacyBackupError("pack slots differ from captured settings/native properties")
    rows = document["assets"]
    if not isinstance(rows, list):
        raise LegacyBackupError("pack asset inventory must be an array")
    expected = {slot["asset"]: slot["sha1"] for slot in document["slots"] if slot["mode"] == "local"}
    names = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"asset", "payload", "sha1", "sha256", "size"}:
            raise LegacyBackupError("pack asset fields differ")
        name = _l5_asset_name(row["asset"])
        names.append(name)
        if (not isinstance(row["sha1"], str) or not _l5_SHA1.fullmatch(row["sha1"])
                or not isinstance(row["sha256"], str) or not _l5_SHA256.fullmatch(row["sha256"])
                or type(row["size"]) is not int or row["size"] < 0
                or row["payload"] != f"assets/packs/{row['sha256']}.zip"
                or expected.get(name) != row["sha1"]):
            raise LegacyBackupError("pack asset digest/size/reference differs")
    if names != sorted(expected):
        raise LegacyBackupError("pack assets do not exactly cover local slots")


# Frozen pure definitions from host_settings.py.

def _l5_validate_resource_packs(policy):
    if not isinstance(policy, dict) or set(policy) != {"default", "worlds"}:
        raise LegacyBackupError("resource_packs must contain exactly default and worlds")
    if not isinstance(policy["worlds"], dict):
        raise LegacyBackupError("resource_packs worlds must be an object")
    for name in policy["worlds"]:
        _l4_require_world(name)
    assets = {}
    for label, descriptor in [("default", policy["default"]), *policy["worlds"].items()]:
        if descriptor is None:
            continue
        if not isinstance(descriptor, dict) or set(descriptor) not in ({"url", "sha1"}, {"url", "sha1", "asset"}):
            raise LegacyBackupError(f"resource_packs {label}: use null or url and sha1 with optional asset")
        url = _l4_require_text(descriptor["url"], f"resource_packs {label} url")
        if "${" in url or "<" in url or ">" in url:
            raise LegacyBackupError(f"resource_packs {label} url must not contain a placeholder")
        _l4_validate_pack_url(url)
        _l4_digest = descriptor["sha1"]
        if not isinstance(_l4_digest, str) or not _l4_SHA1.fullmatch(_l4_digest):
            raise LegacyBackupError(f"resource_packs {label} sha1 must contain 40 hexadecimal characters")
        descriptor["sha1"] = _l4_digest.lower()
        if "asset" in descriptor:
            _l5_validate_local_descriptor(descriptor)
            name = descriptor["asset"]
            binding = (name, descriptor["sha1"])
            if name.casefold() in assets and assets[name.casefold()] != binding:
                raise LegacyBackupError("resource_packs contains case aliases or conflicting asset digests")
            assets[name.casefold()] = binding


# Frozen pure definitions from admission_observation.py.

_l5_RECORD_LIMIT = 1024 * 1024


def _l5_encoded(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _l5_interpret(raw):
    if raw is None:
        return None, "none", {"record-absent"}
    if not isinstance(raw, bytes) or len(raw) > _l5_RECORD_LIMIT:
        raise LegacyBackupError("admission observation exceeds the raw record limit")
    try:
        def invalid_constant(_):
            raise ValueError("non-JSON number")
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=_l4_unique_json_object,
                              parse_constant=invalid_constant)
    except (ValueError, UnicodeError, LegacyBackupError, RecursionError):
        return None, "raw-only", {"invalid-json"}
    if (not isinstance(document, dict) or type(document.get("schema_version")) is not int
            or document["schema_version"] != 2):
        return None, "raw-only", {"unsupported-schema"}
    reasons = set()
    try:
        _l4_validate_admission_shape(document)
    except LegacyBackupError:
        reasons.add("invalid-schema")
    return document, "schema2", reasons


def _l5_recognized_reports(document):
    """Enumerate all interpretable schema2 references, even with other bad fields."""
    result, aliases = {}, {}
    evidence = document.get("evidence") if document is not None else None
    if isinstance(evidence, dict):
        for item in evidence.values():
            if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                continue
            path = item["path"]
            _l4_report_path(path)  # Unsafe recognizable references must never be skipped.
            folded = path.casefold()
            if folded in aliases and aliases[folded] != path:
                raise LegacyBackupError("admission observation has aliased report paths")
            aliases[folded] = path
            expected = item.get("sha256")
            if path in result and _l5_encoded(result[path]) != _l5_encoded(expected):
                raise LegacyBackupError("admission observation has conflicting report digests")
            result[path] = expected
    return result


def _l5_evaluate_observation(raw, reports, sources, *, platform, validate_path=None):
    """Derive the exact observation document from immutable source/report bytes."""
    if platform not in ("linux", "windows"):
        raise LegacyBackupError("admission observation platform is unsupported")
    document, mode, reasons = _l5_interpret(raw)
    references = _l5_recognized_reports(document)
    if set(reports) != set(references):
        raise LegacyBackupError("admission observation report coverage differs")
    rows, payloads = [], {}
    for path, expected in sorted(references.items()):
        if validate_path is not None:
            validate_path(path)
        payload = reports[path]
        if payload is None:
            reasons.add("report-missing")
            rows.append({"path": path, "presence": "missing", "payload": None, "sha256": None, "size": None})
            continue
        if not isinstance(payload, bytes) or len(payload) > _l5_REPORT_LIMIT:
            raise LegacyBackupError("admission report observation exceeds byte limit")
        _l4_digest = hashlib.sha256(payload).hexdigest()
        name = _l4_evidence_payload_name(path, _l4_digest)
        payloads[name] = payload
        rows.append({"path": path, "presence": "present", "payload": name, "sha256": _l4_digest, "size": len(payload)})
        if not payload:
            reasons.add("report-empty")
        if isinstance(expected, str) and _l5_SHA256.fullmatch(expected) and _l4_digest != expected:
            reasons.add("report-digest-mismatch")
    if sum(map(len, payloads.values())) > _l5_TOTAL_REPORT_LIMIT:
        raise LegacyBackupError("admission report observations exceed total byte limit")
    if document is not None:
        for key, name in (("profile_sha256", "profile.json"), ("runtime_lock_sha256", "runtime.lock.json"),
                          ("config_lock_sha256", "config.lock.json")):
            expected = document.get(key)
            if isinstance(expected, str) and _l5_SHA256.fullmatch(expected):
                if hashlib.sha256(sources[name]).hexdigest() != expected:
                    reasons.add("source-digest-mismatch")
        platforms = document.get("platforms")
        if (isinstance(platforms, list) and platforms and
                all(isinstance(value, str) and value in ("linux", "windows") for value in platforms)
                and platform not in platforms):
            reasons.add("platform-not-admitted")
    if raw is None:
        status = "absent"
    elif reasons & {"invalid-json", "unsupported-schema", "invalid-schema", "report-missing", "report-empty"}:
        status = "invalid"
    elif reasons & {"source-digest-mismatch", "report-digest-mismatch"}:
        status = "stale"
    elif "platform-not-admitted" in reasons:
        status = "platform-unadmitted"
    else:
        status = "valid"
    return {"schema_version": 1, "platform": platform, "presence": "absent" if raw is None else "present",
            "evidence_mode": mode, "status": status, "reasons": sorted(reasons), "reports": rows}


def _l5_validate_archived_observation(observation, raw, files, sources, *, validate_path):
    """Recompute every claim; historical negative facts have no host-side probe."""
    keys = {"schema_version", "platform", "presence", "evidence_mode", "status", "reasons", "reports"}
    if (not isinstance(observation, dict) or set(observation) != keys or
            type(observation["schema_version"]) is not int or observation["schema_version"] != 1 or
            not isinstance(observation["reports"], list)):
        raise LegacyBackupError("admission observation fields differ from schema1")
    reports, names = {}, set()
    for row in observation["reports"]:
        if (not isinstance(row, dict) or set(row) != {"path", "presence", "payload", "sha256", "size"}
                or not isinstance(row["path"], str) or row["path"] in reports):
            raise LegacyBackupError("admission observation report row is invalid")
        if row["presence"] == "missing":
            if any(row[key] is not None for key in ("payload", "sha256", "size")):
                raise LegacyBackupError("missing admission report cannot claim bytes")
            reports[row["path"]] = None
        elif row["presence"] == "present":
            if (not isinstance(row["sha256"], str) or not _l5_SHA256.fullmatch(row["sha256"]) or
                    type(row["size"]) is not int or row["size"] < 0 or
                    row["payload"] != _l4_evidence_payload_name(row["path"], row["sha256"])):
                raise LegacyBackupError("present admission report metadata is invalid")
            name = row["payload"]
            if name not in files:
                raise LegacyBackupError("admission observation report payload is missing")
            reports[row["path"]] = files[name]
            names.add(name)
        else:
            raise LegacyBackupError("admission report presence is invalid")
    expected = _l5_evaluate_observation(raw, reports, sources, platform=observation["platform"], validate_path=validate_path)
    if _l5_encoded(expected) != _l5_encoded(observation):
        raise LegacyBackupError("admission observation claims differ from captured bytes")
    return names


# Frozen pure definitions from backup_recovery.py.

_l5_BINDING_KEYS = frozenset(("path_flavor", "repository", "catalog", "profile_dir",
                          "profile_descriptor", "admission", "settings", "data_dir",
                          "control_dir", "root_adapter", "pack_root"))


_l5_EXTERNAL_ASSETS = {
    "implementation": {"status": "external", "reference": "tooling.json"},
    "python": {"status": "external", "reference": "tooling.json"},
    "java": {"status": "external", "reference": "profile.json"},
    "runtime-artifacts": {"status": "external", "reference": "runtime.lock.json"},
    "entry-services": {"status": "not-captured"},
}


_l5_SOURCE_NAMES = frozenset(("profile.json", "admission-observation.json", "packs.json", "runtime.lock.json",
                          "config.lock.json", "settings.json", "catalog.json",
                          "deployment.json", "tooling.json", "recovery.json"))


def _l5_validate_catalog(deployment, mapping, binding):
    """Validate schema2 as captured data and bind every selected path lexically."""
    _l4_object_fields(binding, _l5_BINDING_KEYS, label="recovery binding")
    if type(binding["root_adapter"]) is not bool:
        raise LegacyBackupError("recovery root_adapter must be boolean")
    flavor = binding["path_flavor"]
    paths = {name: _l4_path(value, flavor) for name, value in binding.items()
             if name not in {"path_flavor", "root_adapter", "profile_descriptor"}}
    descriptor = binding["profile_descriptor"]
    if descriptor is not None:
        descriptor = _l4_path(descriptor, flavor)
    root = paths["repository"]
    if paths["pack_root"] != root / "public/packs":
        raise LegacyBackupError("recovery pack root differs from deployment publication store")
    _l4_object_fields(deployment, ("schema_version", "deployment_id", "default_instance", "control_dir",
                               "entry", "instances", "backup"), ("timeouts",), "deployment catalog")
    if type(deployment["schema_version"]) is not int or deployment["schema_version"] != 2:
        raise LegacyBackupError("deployment catalog schema_version must be 2")
    try:
        identity = UUID(deployment["deployment_id"])
        if not identity.int or str(identity) != deployment["deployment_id"]:
            raise ValueError("noncanonical UUID")
    except (ValueError, AttributeError, TypeError) as error:
        raise LegacyBackupError("deployment catalog identity is invalid") from error
    _l4_object_fields(mapping, ("schema_version", "deployment_id", "instance_id", "instance", "entry",
                            "backup", "backup_resolved_targets"), label="selected catalog mapping")
    if (type(mapping["schema_version"]) is not int or mapping["schema_version"] != 2
            or mapping["deployment_id"] != deployment["deployment_id"]):
        raise LegacyBackupError("selected catalog identity/schema differs from full catalog")
    instance_id = _l4_id(mapping["instance_id"])
    default = _l4_id(deployment["default_instance"])
    declarations = deployment["instances"]
    if (not isinstance(declarations, dict) or not declarations or default not in declarations
            or instance_id not in declarations):
        raise LegacyBackupError("deployment catalog must contain selected and default instances")
    timeouts = deployment.get("timeouts", {})
    _l4_object_fields(timeouts, (), ("announce", "stop", "ready"), "catalog timeouts")
    for name, value in timeouts.items():
        minimum, maximum = (0, 300) if name == "announce" else (1, 3600)
        if type(value) is not int or not minimum <= value <= maximum:
            raise LegacyBackupError("catalog timeouts value is invalid")
    if _l4_entry(deployment["entry"]) != mapping["entry"]:
        raise LegacyBackupError("selected entry differs from full catalog")
    policy = _l4_decode_backup_policy(deployment["backup"])
    if mapping["backup"] != deployment["backup"]:
        raise LegacyBackupError("selected backup policy differs from full catalog")
    _l4_validate_recorded_bases(mapping["backup_resolved_targets"], policy)
    bases = [_l4_path(value, flavor) for value in mapping["backup_resolved_targets"]]
    if bases != [_l4_resolve_declared(root, value, flavor) for value in policy.targets]:
        raise LegacyBackupError("selected backup targets differ from declared targets")
    if paths["control_dir"] != _l4_resolve_declared(root, deployment["control_dir"], flavor):
        raise LegacyBackupError("catalog control path differs from recovery binding")
    source_paths = [paths["catalog"], root / "settings", root / "profiles", root / "config",
                    root / "runtime.lock.json", root / "config.lock.json", root / ".tmp/startup",
                    paths["pack_root"]]
    if any(_l4_overlaps(paths["pack_root"], path) for path in [paths["control_dir"], *source_paths[:-1]]):
        raise LegacyBackupError("deployment publication store overlaps source/control paths")
    evidence_excluded = [paths["catalog"], paths["control_dir"], root / "settings", root / ".tmp",
                         root / "config", root / "runtime.lock.json", root / "config.lock.json",
                         paths["pack_root"]]
    instance_paths = {}
    for name, declaration in declarations.items():
        _l4_id(name)
        _l4_object_fields(declaration, ("profile", "directory", "settings", "java"), label="catalog declaration")
        if declaration["profile"] == ".":
            if name != "legacy" or declaration["directory"] != "server":
                raise LegacyBackupError("catalog root adapter must be legacy/server")
            profile = root
        else:
            value = _l4_text(declaration["profile"], "catalog profile")
            parts = value.split("/")
            if len(parts) != 2 or parts[0] != "profiles":
                raise LegacyBackupError("catalog profile must be profiles/ID")
            _l4_id(parts[1])
            profile = root / value
        data, settings, _java = [_l4_resolve_declared(root, declaration[key], flavor)
                                 for key in ("directory", "settings", "java")]
        if _l4_overlaps(settings, paths["pack_root"]):
            raise LegacyBackupError("catalog settings overlap deployment publication store")
        instance_paths[name] = (profile, data, settings)
        source_paths.append(settings)
        evidence_excluded.extend((data, settings, profile / "config"))
    settings_paths = [item[2] for item in instance_paths.values()]
    for index, first in enumerate(settings_paths):
        if any(_l4_overlaps(first, second) for second in settings_paths[index + 1:]):
            raise LegacyBackupError("catalog settings paths overlap")
    if any(_l4_overlaps(paths["control_dir"], source) for source in source_paths):
        raise LegacyBackupError("catalog control/source paths overlap")
    data_paths = []
    for _profile, data, _settings in instance_paths.values():
        if any(_l4_overlaps(data, protected) for protected in [paths["control_dir"], *source_paths, *data_paths]):
            raise LegacyBackupError("catalog data/source paths overlap")
        data_paths.append(data)
    protected = [paths["control_dir"], *source_paths, *data_paths]
    if any(_l4_overlaps(base, source) for base in bases for source in protected):
        raise LegacyBackupError("catalog backup targets overlap protected paths")
    selected = declarations[instance_id]
    if mapping["instance"] != selected:
        raise LegacyBackupError("selected declaration differs from full catalog")
    profile, data, settings = instance_paths[instance_id]
    root_adapter = selected["profile"] == "."
    expected_descriptor = None if root_adapter else profile / "profile.json"
    admission = root / "profiles/legacy-root/admission.json" if root_adapter else profile / "admission.json"
    if (binding["root_adapter"] != root_adapter or descriptor != expected_descriptor
            or (paths["profile_dir"], paths["data_dir"], paths["settings"]) != (profile, data, settings)
            or paths["admission"] != admission):
        raise LegacyBackupError("selected paths differ from recovery binding")
    evidence_excluded.extend((admission, profile / "runtime.lock.json", profile / "config.lock.json"))
    if descriptor is not None:
        evidence_excluded.append(descriptor)
    return root, flavor, evidence_excluded


def _l5_settings_document(payload):
    """Layout5 unresolved settings schema; never resolve credentials."""
    settings = _l4_decode_json(payload, "settings")
    _l4_object_fields(settings, ("schema_version", "values"), ("resource_packs",), "settings")
    if type(settings["schema_version"]) is not int or settings["schema_version"] != 1:
        raise LegacyBackupError("archived settings schema_version must be 1")
    values = settings["values"]
    if not isinstance(values, dict):
        raise LegacyBackupError("archived settings values must be an object")
    for name, value in values.items():
        if not _l4_VARIABLE.fullmatch(name) or name in _l4_RESERVED_ENTRY_NAMES:
            raise LegacyBackupError("archived settings input name is invalid or catalog-owned")
        if (not isinstance(value, str) or (not value.strip() and not (name == "PACK_URL" and value == ""))
                or "${" in value or (value.startswith("env:") and not _l4_VARIABLE.fullmatch(value[4:]))):
            raise LegacyBackupError("archived settings input value is invalid")
    if "resource_packs" in settings:
        # This validates only unresolved syntax; no URL is opened or printed.
        _l5_validate_resource_packs(settings["resource_packs"])
    return settings


def _l5_external_assets(packs):
    assets = json.loads(json.dumps(_l5_EXTERNAL_ASSETS))
    slots = [{"kind": row["kind"], "name": row["name"]}
             for row in packs["slots"] if row["mode"] == "external"]
    assets["resource-packs"] = {"status": "external" if slots else "none", "reference": "packs.json", "slots": slots}
    return assets


def _l5_validate_provenance(files, implementation_revision, *, native_properties=b"", generation=None):
    """Check exact bytes and semantic relations, returning safe CLI summaries."""

    if not _l5_SOURCE_NAMES <= files.keys() or any(not isinstance(value, bytes) for value in files.values()):
        raise LegacyBackupError("snapshot lacks complete immutable source provenance")
    recovery = _l4_decode_json(files["recovery.json"], "recovery")
    _l4_object_fields(recovery, ("schema_version", "scope", "binding", "inputs", "external_assets", "admission", "packs"))
    packs = _l4_decode_json(files["packs.json"], "pack inventory")
    settings = _l5_settings_document(files["settings.json"])
    _l5_validate_pack_manifest(packs, settings, native_properties)
    if (type(recovery["schema_version"]) is not int or recovery["schema_version"] != 2
            or recovery["scope"] != "selected-instance" or recovery["external_assets"] != _l5_external_assets(packs)
            or recovery["admission"] != {"reference": "admission-observation.json"}
            or recovery["packs"] != {"reference": "packs.json"}):
        raise LegacyBackupError("recovery version, scope or external asset categories are invalid")
    mapping = _l4_decode_json(files["catalog.json"], "selected catalog")
    deployment = _l4_decode_json(files["deployment.json"], "deployment catalog")
    root, flavor, excluded = _l5_validate_catalog(deployment, mapping, recovery["binding"])
    profile = _l4_descriptor(_l4_decode_json(files["profile.json"], "profile"))
    runtime = _l4_parse_lock(files["runtime.lock.json"])
    server = next(item for item in runtime["artifacts"] if item["kind"] == "server")
    if server["version"] != profile["minecraft_version"] or not server.get("build"):
        raise LegacyBackupError("archived profile/runtime release or build differs")
    if recovery["binding"]["root_adapter"] and (
            files["profile.json"] != _l4_canonical_json(_l4_baseline_profile())
            or (server["version"], server["build"], server["sha256"].lower()) != ("26.2", "135", _l4_BASELINE_SHA256)):
        raise LegacyBackupError("archived root adapter differs from baseline")
    manifest = _l4_config_manifest(files["config.lock.json"])
    expected_names = set(_l5_SOURCE_NAMES)
    template_aliases = set()
    for name, entry in manifest.items():
        relative = _l4_relative_path(name, "config template")
        if (name.casefold() in template_aliases or any(WINDOWS_DEVICE.fullmatch(part.partition(".")[0]) for part in relative.parts)
                or entry["class"] != "source" or _l4_classify(name) != "source"):
            raise LegacyBackupError("archived config template scope or alias is invalid")
        template_aliases.add(name.casefold())
        expected_names.add("config/" + name)
        payload = files.get("config/" + name)
        if payload is None or not _l5_SHA256.fullmatch(entry["sha256"].lower()) or _l4_digest(payload) != entry["sha256"].lower():
            raise LegacyBackupError("archived config template differs from config lock")
        try:
            declared = set(entry["placeholders"])
            actual = set(_l4_PLACEHOLDER.findall(payload.decode("utf-8")))
        except UnicodeError as error:
            raise LegacyBackupError("archived config template must use UTF-8") from error
        if declared != actual:
            raise LegacyBackupError("archived config placeholders differ from config lock")
    expected_inputs = _l4_input_inventory(manifest, settings)
    inputs = recovery["inputs"]
    if not isinstance(inputs, list):
        raise LegacyBackupError("recovery inputs must be an array")
    for item in inputs:
        _l4_object_fields(item, ("name", "kind", "environment", "defaults_complete"), label="recovery input")
        if type(item["defaults_complete"]) is not bool:
            raise LegacyBackupError("recovery input defaults_complete must be boolean")
    if inputs != expected_inputs:
        raise LegacyBackupError("recovery input inventory differs from captured lock/settings")
    def check_report(relative):
        path = _l4_resolve_declared(root, relative, flavor)
        if any(_l4_overlaps(path, protected) for protected in excluded):
            raise LegacyBackupError("archived admission report overlaps protected source/data paths")
    observation = _l4_decode_json(files["admission-observation.json"], "admission observation")
    report_names = _l5_validate_archived_observation(observation, files.get("admission.json"), files, files,
                                                  validate_path=check_report)
    expected_names.update(report_names)
    if "admission.json" in files:
        expected_names.add("admission.json")
    if set(files) != expected_names:
        raise LegacyBackupError("snapshot provenance does not have exact source/evidence coverage")
    tooling = _l4_validate_tooling(_l4_decode_json(files["tooling.json"], "tooling"))
    if tooling.revision != implementation_revision:
        raise LegacyBackupError("snapshot implementation revision differs from tooling manifest")
    pack_count = sum(row["mode"] != "disabled" for row in packs["slots"])
    return {"scope": "selected-instance", "deployment_id": mapping["deployment_id"],
            "instance_id": mapping["instance_id"], "catalog_instance_count": len(deployment["instances"]),
            "report_payload_count": len(report_names), "inputs": inputs,
            "admission_status": observation["status"], "admission_reasons": observation["reasons"],
            "local_pack_asset_count": len(packs["assets"]),
            "external_pack_slot_count": sum(row["mode"] == "external" for row in packs["slots"]),
            "external_assets": recovery["external_assets"], "java_major": profile["java_major"],
            "runtime_artifact_count": len(runtime["artifacts"]), "enabled_pack_declaration_count": pack_count,
            "tooling_manifest_sha256": tooling.document()["manifest_sha256"],
            "tooling_git_match": tooling.document()["git_match"]}


def _l5_read_provenance(files, sources):
    """Enforce frozen record/report budgets before retaining archive bytes."""
    payloads, report_size = {}, 0
    for name in sources:
        limit = _l5_RECORD_LIMIT if name == "admission.json" else None
        if name.startswith("evidence/"):
            limit = min(_l5_REPORT_LIMIT, _l5_TOTAL_REPORT_LIMIT - report_size)
        payload = _read(files["provenance/" + name], limit=limit)
        if name.startswith("evidence/"):
            report_size += len(payload)
        payloads[name] = payload
    return payloads


def _l5_verify_pack_payloads(snapshot, files, inventory, document):
    """Stream archived assets only, preserving exact frozen layout5 coverage."""
    for directory in ("assets", "assets/packs"):
        _checked_path(snapshot / directory, directory=True)
    expected = {row["payload"]: row for row in document["assets"]}
    observed = {name for name in inventory if name.startswith("assets/")}
    if observed != {"assets/packs", *expected}:
        raise LegacyBackupError("pack payload coverage differs")
    for relative, row in expected.items():
        sha1, sha256, size = hashlib.sha1(), hashlib.sha256(), 0
        for block in _blocks(files[relative]):
            sha1.update(block)
            sha256.update(block)
            size += len(block)
        if (sha1.hexdigest(), sha256.hexdigest(), size) != (row["sha1"], row["sha256"], row["size"]):
            raise LegacyBackupError("pack payload bytes differ")
    for row in document["assets"]:
        canonical = expected[row["payload"]]
        if any(row[key] != canonical[key] for key in ("sha1", "sha256", "size")):
            raise LegacyBackupError("deduplicated pack payload metadata conflicts")


def _layout(snapshot, files, inventory, *, deployment_id, instance_id):
    metadata = _read_metadata(files["snapshot.json"])
    version = metadata.get("layout_version")
    if type(version) is not int or version not in (2, 3, 4, 5):
        raise LegacyBackupError("unsupported snapshot layout; accepts flat/layout2/layout3/layout4/layout5; use verify_backup.py for layout6")
    if metadata.keys() != METADATA_FIELDS:
        raise LegacyBackupError("snapshot metadata fields are incomplete or unknown")
    if (not isinstance(metadata["created_at"], str)
            or not LAYOUT2_STAMP.fullmatch(metadata["created_at"])
            or not isinstance(metadata["effective_save"], str) or not metadata["effective_save"]
            or not isinstance(metadata["implementation_revision"], str)
            or not metadata["implementation_revision"]
            or not isinstance(metadata["argv"], list) or not metadata["argv"]
            or any(not isinstance(arg, str) or "\x00" in arg for arg in metadata["argv"])):
        raise LegacyBackupError("snapshot metadata values are invalid")
    generation = metadata["generation"]
    if generation is not None and (not isinstance(generation, str) or not generation.strip()):
        raise LegacyBackupError("snapshot generation is invalid")
    if metadata["provenance_source"] != ("offline-observed" if generation is None else "generation"):
        raise LegacyBackupError("snapshot provenance observation does not match its generation")
    if version >= 3:
        if metadata["created_at"] != snapshot.name:
            raise LegacyBackupError("snapshot timestamp differs from its directory")
        if _read(files["COMPLETE"]) != b"":
            raise LegacyBackupError(f"layout{version} COMPLETE marker must be empty")
    _deployment_id(metadata["deployment_id"])
    _instance_id(metadata["instance_id"])
    if version >= 3 and UUID(metadata["deployment_id"]).int == 0:
        raise LegacyBackupError(f"layout{version} deployment_id must be a nonzero UUID")
    if deployment_id is not None and deployment_id != metadata["deployment_id"]:
        raise LegacyBackupError("snapshot deployment identity mismatch")
    if instance_id is not None and instance_id != metadata["instance_id"]:
        raise LegacyBackupError("snapshot instance identity mismatch")
    for name in (("data", "provenance", "assets") if version == 5 else ("data", "provenance")):
        _checked_path(snapshot / name, directory=True)
    if "manifest.sha256" not in files:
        raise LegacyBackupError("incomplete snapshot: manifest.sha256 is missing")
    entries = _manifest(_read(files["manifest.sha256"]).decode("utf-8").splitlines(),
                        flat=False, assets=version == 5)
    count = _verify_payload(files, entries, manifest="manifest.sha256")
    # Manifest coverage alone cannot see unexpected empty directories. The
    # original layout2 envelope constrained every entry, not just payload files.
    roots = {"data", "provenance", "snapshot.json", "manifest.sha256", "COMPLETE"}
    prefixes = ("data/", "provenance/")
    if version == 5:
        roots.add("assets")
        prefixes += ("assets/",)
    for name in inventory:
        if name and name not in roots and not name.startswith(prefixes):
            raise LegacyBackupError(f"snapshot has an unexpected envelope path: {name}")
    sources = metadata["source_sha256"]
    required_sources = (_l5_SOURCE_NAMES if version == 5 else
                        _l4_SOURCE_NAMES if version == 4 else REQUIRED_SOURCES)
    if not isinstance(sources, dict) or not required_sources <= sources.keys():
        raise LegacyBackupError("snapshot lacks required source provenance")
    for name, digest in sources.items():
        _relative(name)
        prefixes = ("config/", "evidence/") if version >= 4 else ("config/",)
        optional = {"admission.json"} if version == 5 else set()
        if name not in required_sources | optional and not name.startswith(prefixes):
            raise LegacyBackupError(f"unknown snapshot provenance source: {name}")
        if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or entries.get(f"provenance/{name}") != digest):
            raise LegacyBackupError(f"snapshot provenance digest mismatch: {name}")
    if {name[11:] for name in entries if name.startswith("provenance/")} != sources.keys():
        raise LegacyBackupError("snapshot source provenance does not cover the exact captured sources")
    if version == 3:
        _historical_layout3_mapping(_read_metadata(files["provenance/catalog.json"]), metadata)
    if version >= 4:
        payloads = (_l5_read_provenance(files, sources) if version == 5 else
                    {name: _read(files["provenance/" + name]) for name in sources})
        if any(hashlib.sha256(payload).hexdigest() != sources[name] for name, payload in payloads.items()):
            raise LegacyBackupError("snapshot provenance changed during verification")
        try:
            if version == 5:
                native = files.get("data/server.properties")
                if "data/server.properties" in inventory and native is None:
                    raise LegacyBackupError("native properties must be a regular archived file")
                summary = _l5_validate_provenance(
                    payloads, metadata["implementation_revision"],
                    native_properties=_read(native) if native is not None else b"",
                    generation=generation)
                _l5_verify_pack_payloads(snapshot, files, inventory,
                                         _l4_decode_json(payloads["packs.json"], "packs"))
            else:
                summary = _l4_validate_provenance(payloads, metadata["implementation_revision"])
        except (LegacyBackupError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as error:
            # Frozen validators preserve historical semantics, including some
            # diagnostic strings that interpolate inputs. Do not disclose those
            # private archived inputs through the public CLI refusal.
            raise LegacyBackupError(f"layout{version} source/recovery semantic evidence is invalid") from error
        if any(summary[name] != metadata[name] for name in ("deployment_id", "instance_id")):
            raise LegacyBackupError("snapshot catalog provenance identity mismatch")
        expected_directories = {parent.as_posix() for name in sources
                                for parent in PurePosixPath(name).parents if parent.as_posix() != "."}
        actual_directories = {name.removeprefix("provenance/") for name in inventory
                              if name.startswith("provenance/") and name not in files}
        if actual_directories != expected_directories:
            raise LegacyBackupError("snapshot provenance directory coverage differs")
    notes = ["Identity is the identity recorded in the hashed historical envelope.",
             ("Historical deployment policy is verified; this archive earns no current retention/freshness credit."
              if version >= 3 else "No deployment retention-policy evidence is present in layout2."),
             ("Frozen layout5 optional observations, local pack payloads, catalog, source, template, tooling and recovery semantics are verified."
              if version == 5 else "Frozen layout4 catalog, source/admission/report, template, tooling and recovery semantics are verified; "
              "resource-pack bytes, external tooling/runtime and secrets remain external."
              if version == 4 else "Full catalog, evidence reports, tooling and environment secrets are not captured by these formats."),
             "Integrity verification does not establish save compatibility or runtime admission."]
    return VerificationReport(
        str(snapshot), f"layout{version}", metadata["created_at"], count,
        metadata["deployment_id"], metadata["instance_id"], metadata["provenance_source"],
        notes=tuple(notes),
    )


def verify_snapshot(snapshot, *, deployment_id=None, instance_id=None):
    """Verify one explicit historical snapshot without consulting live state.

    Optional identities require layout2/3/4/5 and compare against recorded
    metadata. No parent OWNER.json, current catalog, source paths, or backup
    destinations are consulted. Layout3/4/5 require an empty COMPLETE and timestamp
    binding; flat/layout2 require only the historical regular marker presence.
    """
    try:
        if deployment_id is not None:
            _deployment_id(deployment_id)
        if instance_id is not None:
            _instance_id(instance_id)
        snapshot, _ = _checked_path(snapshot, directory=True)
        files, before = _inventory(snapshot)
        if "COMPLETE" not in files:
            raise LegacyBackupError("incomplete snapshot: regular COMPLETE marker is missing")
        flat = "MANIFEST.txt" in files
        layout = "snapshot.json" in files or "manifest.sha256" in files
        if flat and layout:
            raise LegacyBackupError("conflicting historical snapshot format markers")
        if flat:
            report = _flat(snapshot, files, deployment_id=deployment_id, instance_id=instance_id)
        elif "snapshot.json" in files:
            report = _layout(snapshot, files, before, deployment_id=deployment_id, instance_id=instance_id)
        else:
            raise LegacyBackupError("unsupported or incomplete snapshot; expected flat/layout2/layout3/layout4/layout5 markers")
        _, after = _inventory(snapshot)
        if before != after:
            raise LegacyBackupError("snapshot tree changed during verification")
        return report
    except LegacyBackupError:
        raise
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError) as error:
        raise LegacyBackupError(f"cannot verify historical snapshot: {error}") from error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="explicit historical snapshot directory")
    parser.add_argument("--deployment-id", help="require the recorded layout2/3/4/5 deployment UUID")
    parser.add_argument("--instance-id", help="require the recorded layout2/3/4/5 instance identifier")
    parser.add_argument("--json", action="store_true", help="print the verification report as JSON")
    arguments = parser.parse_args(argv)
    try:
        report = verify_snapshot(arguments.snapshot, deployment_id=arguments.deployment_id,
                                 instance_id=arguments.instance_id)
    except LegacyBackupError as error:
        print(f"[legacy-backup] ERROR: {error}", file=sys.stderr)
        return 1
    if arguments.json:
        print(json.dumps(asdict(report), sort_keys=True))
    else:
        print(f"[legacy-backup] OK: {report.format}, {report.files_verified} files: {report.snapshot}")
        if report.deployment_id is not None:
            print(f"Recorded deployment: {report.deployment_id}; instance: {report.instance_id}")
        for note in report.notes:
            print(note)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
