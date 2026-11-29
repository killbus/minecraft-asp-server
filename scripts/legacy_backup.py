"""Read-only, standalone verification of historical flat, layout2 and layout3 backups.

Run ``python -B scripts/legacy_backup.py SNAPSHOT [--json]`` on an explicit
snapshot directory. This tool has no dependency on the current deployment code,
settings, disks recorded in provenance, or credentials. It never restores,
copies, prunes, changes permissions, or acquires a lock. Check an offline copy;
a changing tree is refused rather than locked.

Flat verification requires exact payload coverage, a stronger check than the
old ``sha256sum -c MANIFEST.txt`` recipe. Historical provenance is hashed as
archived bytes, not interpreted using today's settings/admission schemas.
"""

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import sys
from uuid import UUID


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


def _read(path):
    return b"".join(_blocks(path))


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


def _manifest(lines, *, flat):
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
        elif name != "snapshot.json" and not name.startswith(("data/", "provenance/")):
            raise LegacyBackupError("snapshot payload must be inside data or provenance")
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


def _layout(snapshot, files, inventory, *, deployment_id, instance_id):
    metadata = _read_metadata(files["snapshot.json"])
    version = metadata.get("layout_version")
    if type(version) is not int or version not in (2, 3):
        raise LegacyBackupError("unsupported snapshot layout; accepts flat/layout2/layout3; use verify_backup.py for layout4")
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
    if version == 3:
        if metadata["created_at"] != snapshot.name:
            raise LegacyBackupError("snapshot timestamp differs from its directory")
        if _read(files["COMPLETE"]) != b"":
            raise LegacyBackupError("layout3 COMPLETE marker must be empty")
    _deployment_id(metadata["deployment_id"])
    _instance_id(metadata["instance_id"])
    if version == 3 and UUID(metadata["deployment_id"]).int == 0:
        raise LegacyBackupError("layout3 deployment_id must be a nonzero UUID")
    if deployment_id is not None and deployment_id != metadata["deployment_id"]:
        raise LegacyBackupError("snapshot deployment identity mismatch")
    if instance_id is not None and instance_id != metadata["instance_id"]:
        raise LegacyBackupError("snapshot instance identity mismatch")
    for name in ("data", "provenance"):
        _checked_path(snapshot / name, directory=True)
    if "manifest.sha256" not in files:
        raise LegacyBackupError("incomplete snapshot: manifest.sha256 is missing")
    entries = _manifest(_read(files["manifest.sha256"]).decode("utf-8").splitlines(), flat=False)
    count = _verify_payload(files, entries, manifest="manifest.sha256")
    # Manifest coverage alone cannot see unexpected empty directories. The
    # original layout2 envelope constrained every entry, not just payload files.
    for name in inventory:
        if name and name not in {"data", "provenance", "snapshot.json", "manifest.sha256", "COMPLETE"} and not name.startswith(("data/", "provenance/")):
            raise LegacyBackupError(f"snapshot has an unexpected envelope path: {name}")
    sources = metadata["source_sha256"]
    if not isinstance(sources, dict) or not REQUIRED_SOURCES <= sources.keys():
        raise LegacyBackupError("snapshot lacks required source provenance")
    for name, digest in sources.items():
        _relative(name)
        if name not in REQUIRED_SOURCES and not name.startswith("config/"):
            raise LegacyBackupError(f"unknown snapshot provenance source: {name}")
        if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or entries.get(f"provenance/{name}") != digest):
            raise LegacyBackupError(f"snapshot provenance digest mismatch: {name}")
    if {name[11:] for name in entries if name.startswith("provenance/")} != sources.keys():
        raise LegacyBackupError("snapshot source provenance does not cover the exact captured sources")
    if version == 3:
        _historical_layout3_mapping(_read_metadata(files["provenance/catalog.json"]), metadata)
    return VerificationReport(
        str(snapshot), f"layout{version}", metadata["created_at"], count,
        metadata["deployment_id"], metadata["instance_id"], metadata["provenance_source"],
        notes=("Identity is the identity recorded in the hashed historical envelope.",
               ("Historical deployment policy is verified; this archive earns no current retention/freshness credit."
                if version == 3 else "No deployment retention-policy evidence is present in layout2."),
               "Full catalog, evidence reports, tooling and environment secrets are not captured by these formats.",
               "Integrity verification does not establish save compatibility or runtime admission."),
    )


def verify_snapshot(snapshot, *, deployment_id=None, instance_id=None):
    """Verify one explicit historical snapshot without consulting live state.

    Optional identities require layout2/layout3 and compare against recorded
    metadata. No parent OWNER.json, current catalog, source paths, or backup
    destinations are consulted. Layout3 requires an empty COMPLETE and timestamp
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
            raise LegacyBackupError("unsupported or incomplete snapshot; expected flat/layout2/layout3 markers")
        _, after = _inventory(snapshot)
        if before != after:
            raise LegacyBackupError("snapshot tree changed during verification")
        return report
    except LegacyBackupError:
        raise
    except (OSError, UnicodeError, ValueError) as error:
        raise LegacyBackupError(f"cannot verify historical snapshot: {error}") from error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="explicit historical snapshot directory")
    parser.add_argument("--deployment-id", help="require the recorded layout2/layout3 deployment UUID")
    parser.add_argument("--instance-id", help="require the recorded layout2/layout3 instance identifier")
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
