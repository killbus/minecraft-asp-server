"""Offline catalog snapshots; callers hold the instance lease and prove exit.

This module never acquires the instance lease again, discovers processes, stops
servers, or reads environment credentials. Namespace leases protect the separate
backup disks. Historical snapshots are handled only by legacy_backup.py.
"""

from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import stat
import time
from typing import Callable, Mapping, Sequence
from uuid import UUID

from safe_paths import validate_tree, WINDOWS_DEVICE
from backup_policy import (BackupPolicy, decode_backup_policy, policy_document,
                           reject_backup_environment, snapshot_options, validate_recorded_bases)
from instance_context import checked_path, overlaps
from instance_private import private_directory, protect
from instance_process import Lease, ProcessSafetyError, atomic_json
from verify_runtime import (VerificationError, read_lock, relative_path,
                            unique_json_object, verify)
from backup_recovery import (SOURCE_NAMES, decode_json, recovery_document, settings_document,
                             validate_provenance)
from admission_evidence import read_regular_bytes


IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]*")
STAMP = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9]{6}")
ROOT_FILES = (
    "whitelist.json", "ops.json", "banned-ips.json", "banned-players.json",
    "usercache.json", "server.properties", "eula.txt", "bukkit.yml",
    "spigot.yml", "commands.yml", "permissions.yml", "server-icon.png",
)
REQUIRED_SOURCES = SOURCE_NAMES - {"catalog.json"}
OPTIONAL_SOURCES = frozenset(("admission.json",))


@dataclass(frozen=True)
class CapturedProvenance:
    """Immutable source bytes, captured before launch, with unresolved settings."""

    generation: str | None
    effective_save: str
    argv: tuple[str, ...]
    implementation_revision: str
    files: tuple[tuple[str, bytes], ...]
    packs: object | None = None

    @property
    def source(self):
        return "generation" if self.generation is not None else "offline-observed"


@dataclass(frozen=True)
class SnapshotRequest:
    deployment_id: str
    instance_id: str
    server_dir: Path
    backup_bases: tuple[Path, ...]
    protected_paths: tuple[Path, ...]
    provenance: CapturedProvenance
    policy: BackupPolicy
    operation: str = "manual"
    context: object | None = None
    source_check: Callable | None = None


@dataclass(frozen=True)
class TargetFailure:
    namespace: Path
    message: str


@dataclass(frozen=True)
class SnapshotResult:
    paths: tuple[Path, ...]
    failures: tuple[TargetFailure, ...]
    skipped: bool
    require_all: bool
    primary_namespace: Path

    @property
    def success(self):
        if self.skipped:
            return True
        return (any(path.parent == self.primary_namespace for path in self.paths)
                and all(failure.namespace != self.primary_namespace for failure in self.failures)
                and (not self.require_all or not self.failures))


def _json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _read_json(path):
    try:
        value = json.loads(_read_file(path).decode("utf-8"), object_pairs_hook=unique_json_object)
    except (UnicodeError, ValueError) as error:
        raise VerificationError(f"invalid snapshot JSON: {path}: {error}") from error
    if not isinstance(value, dict):
        raise VerificationError(f"snapshot JSON must be an object: {path}")
    return value


def _read_file(path, *, limit=None):
    return read_regular_bytes(path, limit=limit, label="snapshot source")


def _read_provenance(snapshot, sources):
    from admission_evidence import REPORT_LIMIT, TOTAL_REPORT_LIMIT
    from admission_observation import RECORD_LIMIT
    files, report_size = {}, 0
    for name in sources:
        limit = RECORD_LIMIT if name == "admission.json" else REPORT_LIMIT if name.startswith("evidence/") else None
        payload = _read_file(snapshot / "provenance" / name, limit=limit)
        if name.startswith("evidence/"):
            report_size += len(payload)
            if report_size > TOTAL_REPORT_LIMIT:
                raise VerificationError("archived admission reports exceed total byte limit")
        files[name] = payload
    return files


def fingerprint(path):
    from resource_pack_assets import open_regular, stream_hash
    with open_regular(path) as (stream, _):
        return stream_hash(stream)[1]


def _native_properties(server):
    from admission_observation import read_optional_regular
    payload = read_optional_regular(server / "server.properties", limit=None, label="native properties")
    return b"" if payload is None else payload


def _relative(name):
    relative = relative_path(name, "snapshot relative path")
    for part in relative.parts:
        if WINDOWS_DEVICE.fullmatch(part.partition(".")[0]):
            raise VerificationError(f"reserved snapshot path: {name}")
    return relative


def _identities(deployment_id, instance_id):
    try:
        valid_uuid = str(UUID(deployment_id)) == deployment_id and UUID(deployment_id).int != 0
    except (ValueError, TypeError, AttributeError):
        valid_uuid = False
    if not valid_uuid:
        raise VerificationError("snapshot deployment_id must be a canonical UUID")
    if (not isinstance(instance_id, str) or not IDENTIFIER.fullmatch(instance_id)
            or WINDOWS_DEVICE.fullmatch(instance_id)):
        raise VerificationError("snapshot instance_id must be a safe lowercase identifier")


def capture_provenance(*, sources: Mapping[str, Path | bytes], generation: str | None,
                       effective_save: str, argv: Sequence[str], implementation_revision: str,
                       catalog_mapping: Mapping, offline_verifier: Callable | None = None,
                       packs=None, native_properties=b""):
    """Freeze approved sources. Offline observations require an installed-lock check.

    ``sources`` names are relative to provenance/ and include complete recovery
    metadata, full deployment catalog, reports, and config/<template>.
    ``catalog_mapping`` contains schema_version, deployment_id, instance_id,
    instance, backup, backup_resolved_targets and entry. The exact full catalog
    is a separate deployment.json source; IPC state is never copied.
    """
    if generation is None:
        if offline_verifier is None:
            raise VerificationError("offline-observed provenance requires installed-lock verification")
        if offline_verifier() is False:
            raise VerificationError("offline-observed installed-lock verification failed")
    elif not isinstance(generation, str) or not generation.strip():
        raise VerificationError("generation must be a nonempty string")
    if not isinstance(effective_save, str) or not effective_save:
        raise VerificationError("provenance requires the effective save")
    if not isinstance(implementation_revision, str) or not implementation_revision.strip():
        raise VerificationError("provenance requires an implementation revision")
    if not argv or any(not isinstance(arg, str) or "\x00" in arg for arg in argv):
        raise VerificationError("provenance argv must contain literal strings")
    _validate_catalog_mapping(catalog_mapping)
    if not REQUIRED_SOURCES <= sources.keys():
        raise VerificationError("provenance is missing a profile, admission, lock or selected settings source")
    captured, names = [], set()
    for name, source in sorted(sources.items()):
        _relative(name)
        if name not in REQUIRED_SOURCES | OPTIONAL_SOURCES and not name.startswith(("config/", "evidence/")):
            raise VerificationError(f"unexpected provenance source: {name}")
        if name.casefold() in names:
            raise VerificationError(f"aliased provenance source: {name}")
        names.add(name.casefold())
        captured.append((name, bytes(source) if isinstance(source, bytes) else _read_file(source)))
    captured.append(("catalog.json", _json_bytes(dict(catalog_mapping))))
    validate_provenance(dict(captured), implementation_revision, native_properties=native_properties, generation=generation)
    return CapturedProvenance(generation, effective_save, tuple(argv), implementation_revision,
                              tuple(captured), packs)


def _validate_catalog_mapping(catalog_mapping):
    required = {"schema_version", "deployment_id", "instance_id", "instance", "backup", "backup_resolved_targets"}
    if not isinstance(catalog_mapping, dict):
        raise VerificationError("selected catalog mapping must be an object")
    if not required <= catalog_mapping.keys() or catalog_mapping.keys() - required - {"entry"}:
        raise VerificationError("capture only the selected catalog mapping, without IPC or other instances")
    _identities(catalog_mapping["deployment_id"], catalog_mapping["instance_id"])
    if type(catalog_mapping["schema_version"]) is not int or catalog_mapping["schema_version"] != 2:
        raise VerificationError("selected catalog mapping schema_version must be 2")
    policy = decode_backup_policy(catalog_mapping["backup"])
    validate_recorded_bases(catalog_mapping["backup_resolved_targets"], policy)
    instance = catalog_mapping["instance"]
    if not isinstance(instance, dict) or set(instance) != {"profile", "directory", "settings", "java"}:
        raise VerificationError("selected catalog instance must contain only profile/directory/settings/java")
    if any(not isinstance(value, str) for value in instance.values()):
        raise VerificationError("selected catalog instance fields must be strings")
    if "entry" in catalog_mapping:
        entry = catalog_mapping["entry"]
        if not isinstance(entry, dict) or set(entry) != {
                "java_target", "signalling_target", "media_target", "geyser_advertise_address"}:
            raise VerificationError("selected catalog entry has unexpected fields")
        if any(not isinstance(value, str) for value in entry.values()):
            raise VerificationError("selected catalog entry fields must be strings")
    return policy


def capture_context_provenance(context, *, generation, argv, implementation_revision=None, tooling=None):
    """Capture a resolved context before launch, or verify an offline observation."""
    if context.catalog_path is None:
        raise VerificationError("catalog provenance requires an explicitly adopted instance")
    from instance_context import validate_sources, validate_profile_bundle, validate_admission, freeze
    from admission_observation import observe_admission, recheck_admission_observation
    from resource_pack_assets import capture_assets, recheck_assets
    from tooling_provenance import capture_tooling, validate_tooling_current
    tooling = tooling if tooling is not None else capture_tooling(context.repository)
    validate_tooling_current(context.repository, tooling)
    # Legacy callers' revision strings cannot override the complete file inventory.
    implementation_revision = tooling.revision
    validate_sources(context)
    validate_profile_bundle(context)
    if generation is not None:
        validate_admission(context)
    sources = {"profile.json": context.profile_path if context.profile_path is not None else context.profile_bytes,
               "runtime.lock.json": context.runtime_lock_path,
               "config.lock.json": context.config_lock_path, "settings.json": context.settings_path,
               "deployment.json": context.catalog_path, "tooling.json": _json_bytes(tooling.document())}
    config = checked_path(context.config_dir)
    validate_tree(config)
    for directory, _, filenames in os.walk(config, onerror=_raise):
        for name in filenames:
            path = Path(directory) / name
            sources[f"config/{path.relative_to(config).as_posix()}"] = path
    # Freeze every file once, then derive metadata from those exact bytes.
    source_paths = {name: value for name, value in sources.items() if not isinstance(value, bytes)}
    sources = {name: value if isinstance(value, bytes) else _read_file(value)
               for name, value in sources.items()}
    if sources["profile.json"] != context.profile_bytes:
        raise VerificationError("profile descriptor changed during capture")
    admission = observe_admission(context, sources)
    sources.update(admission.source_files())
    deployment = decode_json(sources["deployment.json"], "deployment catalog")
    if (freeze({name: value for name, value in deployment.items() if name != "backup"}) != context.catalog_layout
            or freeze(settings_document(sources["settings.json"])) != context.settings_document):
        raise VerificationError("captured deployment/settings differs from selected context")
    native_properties = _native_properties(context.data_dir)
    packs = capture_assets(context.repository, settings_document(sources["settings.json"]), native_properties)
    sources["packs.json"] = _json_bytes(packs.document)
    sources["recovery.json"] = _json_bytes(recovery_document(context, sources["config.lock.json"],
                                                            sources["settings.json"], packs.document))

    def installed():
        results = verify(read_lock(context.runtime_lock_path), context.data_dir)
        if any(status != "OK" for status, _, _ in results):
            raise VerificationError("offline-observed installed runtime differs from its lock")

    result = capture_provenance(
        sources=sources, generation=generation, effective_save=context.world,
        argv=argv, implementation_revision=implementation_revision,
        catalog_mapping={"schema_version": 2, "deployment_id": context.deployment_id,
                         "instance_id": context.instance_id,
                         "instance": dict(context.catalog_instance),
                         "backup": policy_document(context.backup_policy),
                         "backup_resolved_targets": [str(path) for path in context.backup_bases],
                         "entry": {"java_target": str(context.entry.java_target),
                                   "signalling_target": str(context.entry.signalling_target),
                                   "media_target": str(context.entry.media_target),
                                   "geyser_advertise_address": context.entry.geyser_advertise_address}},
        offline_verifier=installed if generation is None else None, packs=packs, native_properties=native_properties)
    validate_sources(context)
    validate_profile_bundle(context)
    recheck_admission_observation(context, admission)
    recheck_assets(packs)
    validate_tooling_current(context.repository, tooling)
    validate_tree(config)
    current_config_names = {f"config/{(Path(directory) / name).relative_to(config).as_posix()}"
                            for directory, _, filenames in os.walk(config, onerror=_raise)
                            for name in filenames}
    if current_config_names != {name for name in sources if name.startswith("config/")}:
        raise VerificationError("provenance config membership changed during capture")
    for name, source in source_paths.items():
        if _read_file(source) != dict(result.files)[name]:
            raise VerificationError("provenance sources changed during capture")
    return result


def snapshot_request(context, provenance, *, operation="manual", source_check=None):
    """Project an already resolved catalog context; inputs are BASE destinations."""
    if context.catalog_path is None:
        raise VerificationError("snapshot v5 requires an explicitly adopted catalog instance")
    if context.world is not None and context.world != provenance.effective_save:
        raise VerificationError("snapshot effective save does not match the selected context")
    return SnapshotRequest(context.deployment_id, context.instance_id, context.data_dir,
                           tuple(context.backup_bases), tuple(context.protected_paths), provenance,
                           context.backup_policy, operation, context, source_check)


def _owner(request):
    return {"schema_version": 1, "deployment_id": request.deployment_id,
            "instance_id": request.instance_id}


def namespace_lock_path(namespace):
    """The lease is outside a namespace so its mere existence cannot claim it."""
    return namespace.parent / f".{namespace.name}.snapshot.lock"


def _check_namespace(namespace, request, claim=False):
    namespace = checked_path(namespace)
    marker = checked_path(namespace / "OWNER.json", directory=False)
    if marker.exists():
        owner = _read_json(marker)
        if type(owner.get("schema_version")) is not int or owner != _owner(request):
            raise VerificationError(f"backup namespace belongs to another deployment or instance: {namespace}")
        if claim:
            private_directory(namespace)
            protect(marker)
    else:
        if namespace.exists() and any(namespace.iterdir()):
            raise VerificationError(f"refusing nonempty unmarked backup namespace: {namespace}")
        if claim:
            private_directory(namespace)
            atomic_json(marker, _owner(request))
            protect(marker)
    return namespace


def validate_request(request):
    """Read-only destination/source validation for preflight before stopping A."""
    _identities(request.deployment_id, request.instance_id)
    if not isinstance(request.provenance, CapturedProvenance):
        raise VerificationError("snapshot requires captured generation or offline-observed provenance")
    reject_backup_environment()
    if request.context is not None:
        from instance_context import validate_snapshot_layout
        validate_snapshot_layout(request.context)
    if request.source_check is not None:
        request.source_check()
    server = checked_path(request.server_dir)
    if not server.is_dir():
        raise VerificationError(f"snapshot instance directory does not exist: {server}")
    jar = checked_path(server / "paper-server.jar", directory=False)
    if not stat.S_ISREG(jar.stat().st_mode) or jar.stat().st_nlink != 1:
        raise VerificationError("snapshot instance requires a regular paper-server.jar")
    names = set()
    for name, payload in request.provenance.files:
        _relative(name)
        if name.casefold() in names or not isinstance(payload, bytes):
            raise VerificationError("captured provenance must have unique paths and immutable bytes")
        names.add(name.casefold())
    if not REQUIRED_SOURCES | {"catalog.json"} <= names:
        raise VerificationError("snapshot requires complete captured provenance")
    native_properties = _native_properties(server)
    validate_provenance(dict(request.provenance.files), request.provenance.implementation_revision,
                        native_properties=native_properties, generation=request.provenance.generation)
    if request.provenance.packs is not None:
        from resource_pack_assets import recheck_assets
        if request.provenance.packs.document != decode_json(dict(request.provenance.files)["packs.json"], "packs"):
            raise VerificationError("frozen pack inventory differs from captured provenance")
        recheck_assets(request.provenance.packs)
    elif decode_json(dict(request.provenance.files)["packs.json"], "packs")["assets"]:
        raise VerificationError("local pack payloads require a frozen source inventory")
    binding = decode_json(dict(request.provenance.files)["recovery.json"], "recovery")["binding"]
    path_type = PureWindowsPath if binding["path_flavor"] == "windows" else PurePosixPath
    if path_type(binding["data_dir"]) != path_type(str(server)):
        raise VerificationError("captured data directory differs from snapshot request")
    mapping = json.loads(dict(request.provenance.files)["catalog.json"], object_pairs_hook=unique_json_object)
    policy = _validate_catalog_mapping(mapping)
    if policy != request.policy or mapping["backup_resolved_targets"] != [str(path) for path in request.backup_bases]:
        raise VerificationError("captured backup policy/targets do not match snapshot request")
    if (mapping.get("deployment_id") != request.deployment_id
            or mapping.get("instance_id") != request.instance_id):
        raise VerificationError("captured provenance belongs to a different instance/deployment")
    protected = [server, *(checked_path(path, directory=Path(path).is_dir())
                          for path in request.protected_paths)]
    if not request.backup_bases:
        raise VerificationError("configure deployment backup.targets before running backup")
    bases, namespaces = [], []
    for raw in request.backup_bases:
        raw = Path(raw)
        if not raw.is_absolute():
            raise VerificationError("snapshot backup bases must already be resolved absolute paths")
        base = checked_path(raw)
        if any(overlaps(base, source) for source in protected):
            raise VerificationError(f"backup base overlaps protected instance/source/control paths: {base}")
        if any(overlaps(base, other) for other in bases):
            raise VerificationError("backup bases must not duplicate or contain one another")
        bases.append(base)
        namespace = checked_path(base / request.instance_id)
        checked_path(namespace_lock_path(namespace), directory=False)
        _check_namespace(namespace, request)
        namespaces.append(namespace)
    _collect_data(server)  # Detect native collisions/links before destination mutation.
    return tuple(namespaces)


def _collect_data(server):
    """Match the legacy native-save/config/plugin scope and cache exclusions."""
    files, directories = {}, set()

    def add_file(path):
        path = checked_path(path, directory=False)
        if not stat.S_ISREG(path.stat().st_mode) or path.stat().st_nlink != 1:
            raise VerificationError(f"snapshot source must be a regular file: {path}")
        name = path.relative_to(server).as_posix()
        _relative(name)
        files[name] = path

    def add_tree(path, exclude):
        path = checked_path(path)
        directories.add(path.relative_to(server).as_posix())
        for current, subdirs, names in os.walk(path, followlinks=False, onerror=_raise):
            current = Path(current)
            kept = []
            for name in sorted(subdirs):
                child = current / name
                checked_path(child)
                if not exclude(child.relative_to(path), True):
                    kept.append(name)
                    directories.add(child.relative_to(server).as_posix())
            subdirs[:] = kept
            for name in sorted(names):
                child = current / name
                checked_path(child, directory=False)
                if not exclude(child.relative_to(path), False):
                    add_file(child)

    for child in sorted(server.iterdir()):
        checked_path(child, directory=child.is_dir())
        if not child.is_dir():
            continue
        marker = checked_path(child / "level.dat", directory=False)
        if marker.exists():
            if child.name.casefold() in {"config", "plugins", "settings", ".instance-control"}:
                raise VerificationError(f"native save collides with reserved instance directory: {child.name}")
            add_tree(child, lambda rel, directory: rel.name in {"session.lock", "level.dat_old"})
    for name in ROOT_FILES:
        path = checked_path(server / name, directory=False)
        if path.exists():
            add_file(path)
    config = checked_path(server / "config")
    if config.exists():
        add_tree(config, lambda rel, directory: False)
    plugins = checked_path(server / "plugins")
    if plugins.exists():
        directories.add("plugins")
        for child in sorted(plugins.iterdir()):
            checked_path(child, directory=child.is_dir())
            if child.is_dir():
                cache_excluded = child.name in {"Geyser-Spigot", "SkinsRestorer"}
                add_tree(child, lambda rel, directory: (
                    rel.name.lower().endswith(".jar")
                    or (cache_excluded and rel.parts[0] == "cache")))
            elif child.suffix == ".yml":
                add_file(child)
    for name in directories:
        _relative(name)
    aliases = [name.casefold() for name in (*files, *directories)]
    if len(aliases) != len(set(aliases)):
        raise VerificationError("snapshot data contains case-aliased paths")
    return files, directories


def _raise(error):
    raise error


def _write_new(path, payload):
    checked_path(path, directory=False)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    protect(path)


def _metadata(request, stamp):
    provenance = request.provenance
    return {"layout_version": 5, "deployment_id": request.deployment_id,
            "instance_id": request.instance_id, "effective_save": provenance.effective_save,
            "generation": provenance.generation, "provenance_source": provenance.source,
            "implementation_revision": provenance.implementation_revision, "created_at": stamp,
            "argv": list(provenance.argv),
            "source_sha256": {name: hashlib.sha256(payload).hexdigest()
                              for name, payload in provenance.files}}


def _payload_files(snapshot):
    validate_tree(snapshot)
    result = {}
    aliases = set()
    for directory, subdirectories, filenames in os.walk(snapshot, onerror=_raise):
        for name in subdirectories + filenames:
            relative = (Path(directory) / name).relative_to(snapshot).as_posix()
            _relative(relative)
            if relative.casefold() in aliases:
                raise VerificationError("snapshot contains aliased paths")
            aliases.add(relative.casefold())
            if (relative not in {"data", "provenance", "assets", "snapshot.json", "manifest.sha256", "COMPLETE"}
                    and not relative.startswith(("data/", "provenance/", "assets/"))):
                raise VerificationError("snapshot has an unexpected envelope path")
            if name in subdirectories and relative in {"snapshot.json", "manifest.sha256", "COMPLETE"}:
                raise VerificationError("snapshot envelope metadata must be files")
        for name in filenames:
            path = Path(directory) / name
            relative = path.relative_to(snapshot).as_posix()
            if relative not in {"manifest.sha256", "COMPLETE"}:
                _relative(relative)
                if not stat.S_ISREG(path.stat().st_mode) or path.stat().st_nlink != 1:
                    raise VerificationError(f"snapshot payload is not a regular file: {path}")
                result[relative] = path
    return result


def verify_snapshot(snapshot, *, deployment_id=None, instance_id=None, require_complete=True):
    """Validate current identity, exact manifest coverage and policy evidence."""
    snapshot = checked_path(snapshot)
    if require_complete:
        if _read_file(snapshot / "COMPLETE") != b"":
            raise VerificationError("snapshot COMPLETE marker must be empty")
    metadata = _read_json(snapshot / "snapshot.json")
    if type(metadata.get("layout_version")) is not int or metadata["layout_version"] != 5:
        raise VerificationError("core verifies layout 5 only; use standalone legacy_backup.py for historical snapshots")
    if set(metadata) != {"layout_version", "deployment_id", "instance_id", "effective_save",
                        "generation", "provenance_source", "implementation_revision", "created_at",
                        "argv", "source_sha256"}:
        raise VerificationError("snapshot metadata fields are incomplete or unknown")
    if (not isinstance(metadata["created_at"], str) or not STAMP.fullmatch(metadata["created_at"])
            or not isinstance(metadata["effective_save"], str) or not metadata["effective_save"]
            or not isinstance(metadata["implementation_revision"], str)
            or not metadata["implementation_revision"]
            or not isinstance(metadata["argv"], list) or not metadata["argv"]
            or any(not isinstance(arg, str) or "\x00" in arg for arg in metadata["argv"])):
        raise VerificationError("snapshot metadata values are invalid")
    if metadata["created_at"] != snapshot.name:
        raise VerificationError("snapshot timestamp differs from its directory")
    generation = metadata["generation"]
    if generation is not None and (not isinstance(generation, str) or not generation.strip()):
        raise VerificationError("snapshot generation is invalid")
    if metadata["provenance_source"] != ("offline-observed" if generation is None else "generation"):
        raise VerificationError("snapshot provenance observation does not match its generation")
    for name in ("data", "provenance", "assets"):
        if not checked_path(snapshot / name).is_dir():
            raise VerificationError(f"snapshot requires its {name} directory")
    _identities(metadata.get("deployment_id"), metadata.get("instance_id"))
    if deployment_id is not None and metadata["deployment_id"] != deployment_id:
        raise VerificationError("snapshot deployment identity mismatch")
    if instance_id is not None and metadata["instance_id"] != instance_id:
        raise VerificationError("snapshot instance identity mismatch")
    entries = {}
    for line in _read_file(snapshot / "manifest.sha256").decode("utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match is None:
            raise VerificationError("invalid snapshot hash manifest")
        digest, name = match.groups()
        _relative(name)
        if name != "snapshot.json" and not name.startswith(("data/", "provenance/", "assets/")):
            raise VerificationError("snapshot payload must be inside data, provenance or assets")
        if name in entries:
            raise VerificationError("duplicate snapshot manifest path")
        entries[name] = digest
    actual = _payload_files(snapshot)
    if set(actual) != set(entries):
        raise VerificationError("snapshot manifest does not cover the exact payload")
    for name, path in actual.items():
        if fingerprint(path) != entries[name]:
            raise VerificationError(f"snapshot checksum mismatch: {name}")
    sources = metadata.get("source_sha256")
    if not isinstance(sources, dict) or not REQUIRED_SOURCES | {"catalog.json"} <= sources.keys():
        raise VerificationError("snapshot lacks required source provenance")
    for name, digest in sources.items():
        _relative(name)
        if name not in REQUIRED_SOURCES | OPTIONAL_SOURCES | {"catalog.json"} and not name.startswith(("config/", "evidence/")):
            raise VerificationError("unknown snapshot provenance source")
        if entries.get(f"provenance/{name}") != digest:
            raise VerificationError(f"snapshot provenance digest mismatch: {name}")
    if {name.removeprefix("provenance/") for name in entries if name.startswith("provenance/")} != set(sources):
        raise VerificationError("snapshot provenance source set differs from metadata")
    source_payloads = _read_provenance(snapshot, sources)
    if any(hashlib.sha256(payload).hexdigest() != sources[name] for name, payload in source_payloads.items()):
        raise VerificationError("snapshot provenance changed during verification")
    mapping = decode_json(source_payloads["catalog.json"], "selected catalog")
    _validate_catalog_mapping(mapping)
    if any(mapping[name] != metadata[name] for name in ("deployment_id", "instance_id")):
        raise VerificationError("snapshot catalog provenance identity mismatch")
    validate_provenance(source_payloads, metadata["implementation_revision"],
                        native_properties=_native_properties(snapshot / "data"), generation=generation)
    from resource_pack_assets import verify_pack_payloads
    verify_pack_payloads(snapshot, decode_json(source_payloads["packs.json"], "packs"))
    expected_directories = {parent.as_posix() for name in sources
                            for parent in Path(name).parents if parent.as_posix() != "."}
    actual_directories = {(Path(directory) / name).relative_to(snapshot / "provenance").as_posix()
                          for directory, directories, _ in os.walk(snapshot / "provenance", onerror=_raise)
                          for name in directories}
    if actual_directories != expected_directories:
        raise VerificationError("snapshot provenance directory coverage differs")
    return metadata


def _copy_target(request, namespace, stamp, files, directories):
    _check_namespace(namespace, request, claim=True)
    snapshot = checked_path(namespace / stamp)
    if snapshot.parent != namespace:
        raise VerificationError("snapshot must remain inside its owned namespace")
    snapshot.mkdir(mode=0o700)  # No overwrite, including same-microsecond collisions.
    try:
        protect(snapshot)
        _write_new(snapshot / "snapshot.json", _json_bytes(_metadata(request, stamp)))
        private_directory(snapshot / "data")
        private_directory(snapshot / "provenance")
        private_directory(snapshot / "assets")
        for relative in sorted(directories):
            (snapshot / "data" / relative).mkdir(parents=True, exist_ok=True, mode=0o700)
        for relative, source in sorted(files.items()):
            destination = snapshot / "data" / relative
            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            # Open and compare the same descriptor, so a replacement cannot make
            # the copier follow a link or special file after source enumeration.
            from resource_pack_assets import open_regular, stream_hash
            with open_regular(source) as (stream, _), destination.open("xb") as output:
                protect(destination)
                _, expected, _ = stream_hash(stream, output)
                output.flush()
                os.fsync(output.fileno())
            if fingerprint(destination) != expected or fingerprint(source) != expected:
                raise VerificationError(f"snapshot source changed or copy was incomplete: {source}")
        for relative, payload in request.provenance.files:
            destination = snapshot / "provenance" / str(_relative(relative))
            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            _write_new(destination, payload)
        if request.provenance.packs is not None:
            from resource_pack_assets import copy_assets
            copy_assets(request.provenance.packs, snapshot)
        else:
            private_directory(snapshot / "assets/packs")
        # Discover once again: a newly appearing save/file must not be missed.
        current_files, current_directories = _collect_data(checked_path(request.server_dir))
        if current_files != files or current_directories != directories:
            raise VerificationError("instance files changed during offline snapshot")
        for relative, source in files.items():
            if fingerprint(source) != fingerprint(snapshot / "data" / relative):
                raise VerificationError(f"instance source changed during snapshot: {source}")
        manifest = "".join(f"{fingerprint(path)}  {name}\n"
                           for name, path in sorted(_payload_files(snapshot).items()))
        _write_new(snapshot / "manifest.sha256", manifest.encode("utf-8"))
        verify_snapshot(snapshot, deployment_id=request.deployment_id,
                        instance_id=request.instance_id, require_complete=False)
        validate_request(request)
        _write_new(snapshot / "COMPLETE", b"")
        return snapshot
    except (OSError, ProcessSafetyError, VerificationError, ValueError):
        # Never remove an unsafe/linked tree even when this operation created it.
        try:
            _remove_snapshot(namespace, snapshot, request)
        except (OSError, ProcessSafetyError, VerificationError, ValueError):
            pass  # Preserve both uncertain output and the original failure.
        raise


def _remove_snapshot(namespace, snapshot, request):
    if request.context is not None:
        from instance_context import validate_snapshot_layout
        validate_snapshot_layout(request.context)
    _check_namespace(namespace, request)
    namespace, snapshot = checked_path(namespace), checked_path(snapshot)
    if snapshot.parent != namespace or not STAMP.fullmatch(snapshot.name):
        raise VerificationError("refusing cleanup outside owned timestamp namespace")
    validate_tree(snapshot)
    shutil.rmtree(snapshot)


def _owned_snapshots(namespace, request):
    if not namespace.exists():
        return [], []
    complete, partial = [], []
    for child in sorted(namespace.iterdir(), reverse=True):
        if not STAMP.fullmatch(child.name):
            continue  # Historical flat timestamps and unrelated trees are preserved.
        checked_path(child)
        metadata_path = checked_path(child / "snapshot.json", directory=False)
        if not metadata_path.exists():
            continue  # Unknown contents are never inferred to belong to this writer.
        try:
            metadata = _read_json(metadata_path)
        except (ValueError, UnicodeError):
            continue
        except VerificationError:
            # Malformed metadata is unidentified history, never a deletion candidate.
            _read_file(metadata_path)
            continue
        if type(metadata.get("layout_version")) is not int or metadata["layout_version"] != 5:
            continue
        if (metadata.get("deployment_id") != request.deployment_id
                or metadata.get("instance_id") != request.instance_id):
            continue  # Foreign history never becomes a deletion candidate.
        marker = checked_path(child / "COMPLETE", directory=False)
        if marker.exists():
            verify_snapshot(child, deployment_id=request.deployment_id, instance_id=request.instance_id)
            complete.append(child)
        else:
            # An abandoned partial is not verified evidence and is never pruned.
            verify_snapshot(child, deployment_id=request.deployment_id, instance_id=request.instance_id)
    return complete, partial


def create_snapshot(request, *, required=None, min_interval=None, keep=None, require_all=None):
    """Copy independent mirrors and retain only verified owned layout5 snapshots.

    The caller must hold the selected instance root lease and prove its process
    exited. Switch operations always require a fresh copy; nonempty retired
    backup environment variables refuse the operation. A failed primary or required
    mirror produces result.success=False; successful copies remain available.
    Invalid paths/ownership and busy namespace leases raise before copying.
    """
    decode_backup_policy(policy_document(request.policy))
    expected = snapshot_options(request.policy, request.operation)
    if request.operation == "cold" and not request.policy.cold_enabled:
        raise VerificationError("cold-start backup is disabled by captured policy")
    supplied = {"required": required, "min_interval": min_interval, "keep": keep, "require_all": require_all}
    for name, value in supplied.items():
        if value is not None and (type(value) is not type(expected[name]) or value != expected[name]):
            raise VerificationError(f"snapshot {name} differs from captured policy/operation")
    required, min_interval, keep, require_all = (expected[name] for name in supplied)
    namespaces = validate_request(request)
    files, directories = _collect_data(checked_path(request.server_dir))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    if not STAMP.fullmatch(stamp):
        raise VerificationError("invalid generated snapshot timestamp")
    with ExitStack() as stack:
        unavailable = {}
        for namespace in sorted(namespaces):
            # These are independent of root leases and remain held through pruning.
            try:
                stack.enter_context(Lease(namespace_lock_path(namespace)))
            except OSError as error:
                unavailable[namespace] = TargetFailure(namespace, str(error))
        inventories = {}
        for namespace in namespaces:
            if namespace in unavailable:
                continue
            _check_namespace(namespace, request)
            inventories[namespace] = _owned_snapshots(namespace, request)
        if not required and min_interval and not unavailable and all(
                complete and 0 <= time.time() - (complete[0] / "COMPLETE").stat().st_mtime < min_interval * 60
                for complete, _ in inventories.values()):
            return SnapshotResult((), (), True, require_all, namespaces[0])
        paths, failures = [], list(unavailable.values())
        for namespace, (complete, partial) in inventories.items():
            try:
                validate_request(request)
                snapshot = _copy_target(request, namespace, stamp, files, directories)
                paths.append(snapshot)
                validate_request(request)
                for old in sorted([snapshot, *complete], reverse=True)[keep:]:
                    verify_snapshot(old, deployment_id=request.deployment_id, instance_id=request.instance_id)
                    _remove_snapshot(namespace, old, request)
            except (OSError, ProcessSafetyError, VerificationError, ValueError) as error:
                failures.append(TargetFailure(namespace, str(error)))
        return SnapshotResult(tuple(paths), tuple(failures), False, require_all, namespaces[0])
