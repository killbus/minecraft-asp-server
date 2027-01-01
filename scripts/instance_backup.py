"""Duplicacy-backed offline snapshots; callers already hold the selected root lease."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from backup_policy import is_remote_target, reject_backup_environment, snapshot_options
from safe_paths import checked_path
from verify_runtime import VerificationError

DEFAULT_FILTERS = (
    "e:^\\.instance-control/",
    "e:^\\.tmp/",
    "e:^\\.duplicacy/",
    "e:^logs/",
    "e:^crash-reports/",
    "e:^cache/",
    "e:^libraries/",
    "e:^versions/",
    "e:^paper-server\\.jar$",
    "e:^plugins/[^/]+\\.jar$",
)
EXCLUDED_TOP_LEVEL = {".instance-control", ".tmp", ".duplicacy", "logs", "crash-reports", "cache", "libraries", "versions"}
EXCLUDED_TOP_FILES = {"paper-server.jar"}
LIST_REVISION = re.compile(r"^Snapshot (?P<id>.+) revision (?P<revision>[0-9]+) created at ")
BACKUP_REVISION = re.compile(r"Backup for .* at revision (?P<revision>[0-9]+) completed")
DUPLICACY_PASSWORD_KEYS = re.compile(r"^DUPLICACY_.*PASSWORD$")
UNINITIALIZED_STORAGE = "The storage has not been initialized"
MANAGED_MIRROR_NAME = re.compile(r"^mirror_[0-9]+$")


@dataclass(frozen=True)
class SnapshotFailure:
    target: str
    message: str


@dataclass(frozen=True)
class SnapshotResult:
    paths: tuple[str, ...]
    failures: tuple[SnapshotFailure, ...]
    require_all: bool = False
    skipped: bool = False
    revision: int | None = None
    primary_failed: bool = False

    @property
    def success(self) -> bool:
        if self.skipped:
            return True
        if self.primary_failed:
            return False
        return bool(self.paths) and (not self.require_all or not self.failures)


def _overlaps(first: Path, second: Path) -> bool:
    first, second = first.resolve(), second.resolve()
    try:
        first.relative_to(second)
        return True
    except ValueError:
        try:
            second.relative_to(first)
            return True
        except ValueError:
            return False


def resolve_duplicacy_binary(policy=None, explicit_binary=None) -> str:
    selected = explicit_binary or (policy.binary if policy else None)
    if selected:
        resolved = checked_path(selected, directory=False)
        if not resolved.is_file():
            raise VerificationError(f"configured Duplicacy binary is missing: {resolved}")
        if os.name != "nt" and not os.access(resolved, os.X_OK):
            raise VerificationError(f"configured Duplicacy binary is not executable: {resolved}")
        return str(resolved)
    found = shutil.which("duplicacy")
    if not found:
        raise VerificationError(
            "duplicacy CLI not found on PATH; install duplicacy or set backup.binary in settings/instances.json"
        )
    return found


def validate_backup_targets(context) -> None:
    resolve_duplicacy_binary(context.backup_policy)
    if not context.backup_bases:
        raise VerificationError("backup targets must not be empty")
    protected = [context.data_dir, *context.protected_paths]
    for target in context.backup_bases:
        if is_remote_target(target):
            continue
        resolved = checked_path(target, directory=False)
        if resolved.exists() and not resolved.is_dir():
            raise VerificationError(f"backup target is not a directory: {resolved}")
        if any(_overlaps(resolved, source) for source in protected):
            raise VerificationError(f"backup target overlaps protected path: {resolved}")


def _duplicacy_env(policy, storage_names=()):
    environment = {key: value for key, value in os.environ.items() if not DUPLICACY_PASSWORD_KEYS.match(key)}
    if policy.password is not None:
        variable = policy.password.removeprefix("env:")
        secret = os.environ.get(variable, "")
        if not secret:
            raise VerificationError(f"backup encryption environment variable is unset or empty: {variable}")
        environment["DUPLICACY_PASSWORD"] = secret
        for name in storage_names:
            environment[f"DUPLICACY_{name.upper()}_PASSWORD"] = secret
    return environment


def _run(binary, arguments, *, cwd, environment):
    try:
        # check=False is deliberate: the return code is inspected below so the
        # duplicacy stdout/stderr text becomes the failure message.
        completed = subprocess.run([binary, *arguments], cwd=cwd, env=environment,
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   check=False)
    except OSError as error:
        raise VerificationError(f"cannot execute duplicacy: {error}") from error
    if completed.returncode:
        message = (completed.stderr or completed.stdout).strip() or f"duplicacy exited {completed.returncode}"
        raise VerificationError(message)
    return completed.stdout


def _write_filters(pref_root: Path, policy) -> None:
    filters = pref_root / ".duplicacy/filters"
    filters.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(f"{line}\n" for line in (*DEFAULT_FILTERS, *policy.exclude)).encode("utf-8")
    temporary = filters.with_name(filters.name + ".tmp")
    with temporary.open("wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, filters)


def _read_preferences(pref_root: Path):
    path = pref_root / ".duplicacy/preferences"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        return document if isinstance(document, list) else []
    except (FileNotFoundError, UnicodeError, ValueError):
        return []


def _write_preferences(pref_root: Path, preferences):
    path = pref_root / ".duplicacy/preferences"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(preferences, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _matching_preferences(preferences, name, *, instance_id, repository, storage, encrypted):
    expected_repos = (repository,) if name == "default" else (repository, "", None)
    return next((entry for entry in preferences if entry.get("name") == name and
                 (entry.get("storage") == storage or entry.get("storage_url") == storage) and
                 entry.get("id") == instance_id and entry.get("repository") in expected_repos and
                 bool(entry.get("encrypted")) == encrypted), None)


def _duplicacy_workspace(context):
    return context.control_dir / "duplicacy" / context.instance_id


def _reconcile_mirror_preferences(pref_root: Path, target_count) -> None:
    preferences = _read_preferences(pref_root)
    valid = {f"mirror_{index}" for index in range(1, target_count)}
    kept = [entry for entry in preferences
            if not (isinstance(entry, dict) and isinstance(entry.get("name"), str)
                    and MANAGED_MIRROR_NAME.match(entry["name"]) and entry["name"] not in valid)]
    if len(kept) != len(preferences):
        _write_preferences(pref_root, kept)


def _require_initialized_storage(binary, storage, pref_root, environment, label) -> None:
    output = _run(binary, ["info", str(storage)], cwd=pref_root, environment=environment)
    if UNINITIALIZED_STORAGE in output:
        preferences_path = pref_root / ".duplicacy/preferences"
        raise VerificationError(
            f"{label} storage is not initialized: {storage}; matching preferences at "
            f"{preferences_path} exist but the storage has no config "
            "(restore the storage or remove the stale preference entry to re-initialize)"
        )


def _ensure_primary_storage(context, pref_root, binary, environment):
    policy = context.backup_policy
    primary = context.backup_bases[0]
    if not is_remote_target(primary):
        Path(primary).mkdir(parents=True, exist_ok=True)
    preferences = _read_preferences(pref_root)
    expected = _matching_preferences(preferences, "default", instance_id=context.instance_id,
                                     repository=str(context.data_dir), storage=primary,
                                     encrypted=policy.password is not None)
    if expected is None:
        (pref_root / ".duplicacy/preferences").unlink(missing_ok=True)
        arguments = ["init", "-repository", str(context.data_dir)]
        if policy.password is not None:
            arguments.append("-e")
        if policy.zstd:
            arguments.append("-zstd")
        arguments.extend((context.instance_id, primary))
        _run(binary, arguments, cwd=pref_root, environment=environment)
        _run(binary, ["set", "-no-save-password"], cwd=pref_root, environment=environment)
    else:
        _require_initialized_storage(binary, primary, pref_root, environment, "primary")
    _write_filters(pref_root, policy)


def _revision_from_list(binary, context, environment):
    output = _run(binary, ["list", "-id", context.instance_id, "-storage", "default"],
                  cwd=_duplicacy_workspace(context), environment=environment)
    revisions = [int(match.group("revision")) for line in output.splitlines()
                 if (match := LIST_REVISION.match(line)) and match.group("id") == context.instance_id]
    return max(revisions, default=None)


def _latest_revision_time(binary, context, environment, min_interval):
    if min_interval <= 0:
        return None
    revision = _revision_from_list(binary, context, environment)
    if revision is None:
        return None
    output = _run(binary, ["cat", "-id", context.instance_id, "-r", str(revision), "-storage", "default"],
                  cwd=_duplicacy_workspace(context), environment=environment)
    try:
        lines = output.splitlines()
        start = next(index for index, line in enumerate(lines) if line.lstrip().startswith("{"))
        document = json.loads("\n".join(lines[start:]))
        end_time = document["end_time"]
        if type(end_time) is not int:
            raise ValueError("end_time is not an integer")
    except (StopIteration, ValueError, TypeError, KeyError) as error:
        raise VerificationError(f"cannot read Duplicacy snapshot metadata: {error}") from error
    return revision, datetime.fromtimestamp(end_time, tz=UTC)


def _prune(binary, context, storage, environment):
    arguments = ["prune", "-id", context.instance_id, "-storage", storage]
    for rule in context.backup_policy.retention:
        arguments.extend(("-keep", rule))
    _run(binary, arguments, cwd=_duplicacy_workspace(context), environment=environment)


def _ensure_mirror_storage(binary, context, pref_root, index, mirror, environment):
    name = f"mirror_{index}"
    if not is_remote_target(mirror):
        Path(mirror).mkdir(parents=True, exist_ok=True)
    preferences = _read_preferences(pref_root)
    policy = context.backup_policy
    matching = _matching_preferences(preferences, name, instance_id=context.instance_id,
                                     repository=str(context.data_dir), storage=mirror,
                                     encrypted=policy.password is not None)
    if matching is None:
        stale = [entry for entry in preferences if entry.get("name") == name]
        if stale:
            _write_preferences(pref_root, [entry for entry in preferences if entry.get("name") != name])
        arguments = ["add"]
        if policy.password is not None:
            arguments.append("-e")
        arguments.extend(("-copy", "default", "-bit-identical", name, context.instance_id, mirror))
        _run(binary, arguments, cwd=pref_root, environment=environment)
        _run(binary, ["set", "-storage", name, "-no-save-password"], cwd=pref_root, environment=environment)
    else:
        _require_initialized_storage(binary, mirror, pref_root, environment, name)


def _compile_exclude_matchers(filters):
    """Compile Duplicacy filter lines the way the CLI evaluates them."""
    matchers = []
    for line in filters:
        if line.startswith(("e:", "i:")):
            pattern = re.compile(line[2:])
            matchers.append(("regex", pattern))
        elif line.startswith("-"):
            glob = line[1:].rstrip("/")
            matchers.append(("glob", glob))
    return tuple(matchers)


def _is_excluded_relative(rel_posix, is_dir, matchers):
    if not rel_posix:
        return False
    candidates = [rel_posix]
    if is_dir:
        candidates.append(rel_posix + "/")
    for kind, pattern in matchers:
        if kind == "regex":
            if any(pattern.search(candidate) for candidate in candidates):
                return True
        else:
            for candidate in candidates:
                if fnmatch.fnmatch(candidate, pattern) or candidate.startswith(pattern + "/"):
                    return True
            if is_dir and rel_posix.split("/")[-1] == pattern.split("/")[-1]:
                return True
    return False


def _validate_source_tree(data_dir, policy_exclude=()) -> None:
    checked_path(data_dir, directory=True)
    matchers = _compile_exclude_matchers((*DEFAULT_FILTERS, *policy_exclude))
    for directory, subdirectories, filenames in os.walk(data_dir, followlinks=False):
        current = Path(directory)
        relative_root = current.relative_to(data_dir).as_posix()
        if relative_root == ".":
            subdirectories[:] = sorted(name for name in subdirectories if name not in EXCLUDED_TOP_LEVEL)
            filenames[:] = sorted(name for name in filenames if name not in EXCLUDED_TOP_FILES)
        elif relative_root == "plugins":
            filenames[:] = sorted(name for name in filenames if not name.endswith(".jar"))
        for name in list(subdirectories):
            if relative_root == ".":
                relative = f"{name}/"
            else:
                relative = f"{relative_root}/{name}"
            if _is_excluded_relative(relative.rstrip("/") or name, True, matchers):
                subdirectories.remove(name)
                continue
            path = checked_path(current / name, directory=True)
            metadata = path.lstat()
            if not stat.S_ISDIR(metadata.st_mode):
                raise VerificationError(f"snapshot source must be an unaliased directory: {path}")
        for name in filenames:
            relative = name if relative_root == "." else f"{relative_root}/{name}"
            if _is_excluded_relative(relative, False, matchers):
                continue
            path = checked_path(current / name, directory=False)
            metadata = path.lstat()
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
                raise VerificationError(f"snapshot source must be a regular file without links: {path}")


def create_snapshot(context, *, operation="manual", min_interval=None, retention=None,
                    require_all=None) -> SnapshotResult:
    reject_backup_environment()
    expected = snapshot_options(context.backup_policy, operation)
    supplied = {"min_interval": min_interval, "retention": retention, "require_all": require_all}
    for name, value in supplied.items():
        if value is not None and value != expected[name]:
            raise VerificationError(f"snapshot {name} differs from captured policy/operation")
    validate_backup_targets(context)
    binary = resolve_duplicacy_binary(context.backup_policy)
    pref_root = checked_path(_duplicacy_workspace(context), directory=True)
    pref_root.mkdir(parents=True, exist_ok=True)
    try:
        from instance_context import validate_single_world
        validate_single_world(context.data_dir)
        _validate_source_tree(context.data_dir, context.backup_policy.exclude)
        environment = _duplicacy_env(context.backup_policy, tuple(f"mirror_{index}" for index in range(1, len(context.backup_bases))))
        _ensure_primary_storage(context, pref_root, binary, environment)
        _reconcile_mirror_preferences(pref_root, len(context.backup_bases))
        freshness = _latest_revision_time(binary, context, environment, expected["min_interval"])
        if freshness is not None and datetime.now(UTC) - freshness[1] < timedelta(minutes=expected["min_interval"]):
            return SnapshotResult((), (), expected["require_all"], skipped=True, revision=freshness[0])
    except (OSError, ValueError, VerificationError) as error:
        return SnapshotResult((), (SnapshotFailure(context.backup_bases[0], str(error)),),
                              expected["require_all"], primary_failed=True)
    arguments = ["backup", "-storage", "default", "-t", operation]
    if context.backup_policy.zstd:
        arguments.append("-zstd")
    paths, failures = [], []
    try:
        output = _run(binary, arguments, cwd=pref_root, environment=environment)
        match = BACKUP_REVISION.search(output)
        revision = int(match.group("revision")) if match else _revision_from_list(binary, context, environment)
        if revision is None:
            raise VerificationError("Duplicacy did not report a created revision")
        # Mirrors receive the new revision before the primary prunes: a failing
        # primary prune must not block snapshot replication (it still fails the
        # snapshot through primary_failed below).
        paths.append(f"{context.backup_bases[0]}#{context.instance_id}@r{revision}")
    except (OSError, ValueError, VerificationError) as error:
        return SnapshotResult(tuple(paths), (SnapshotFailure(context.backup_bases[0], str(error)),),
                              expected["require_all"], primary_failed=True)
    for index, mirror in enumerate(context.backup_bases[1:], start=1):
        name = f"mirror_{index}"
        try:
            _ensure_mirror_storage(binary, context, pref_root, index, mirror, environment)
            _run(binary, ["copy", "-from", "default", "-to", name, "-id", context.instance_id],
                 cwd=pref_root, environment=environment)
            _prune(binary, context, name, environment)
            paths.append(f"{mirror}#{context.instance_id}@r{revision}")
        except (OSError, ValueError, VerificationError) as error:
            failures.append(SnapshotFailure(mirror, str(error)))
            if expected["require_all"]:
                break
    try:
        _prune(binary, context, "default", environment)
    except (OSError, ValueError, VerificationError) as error:
        failures.append(SnapshotFailure(context.backup_bases[0], str(error)))
        return SnapshotResult(tuple(paths), tuple(failures), expected["require_all"],
                              revision=revision, primary_failed=True)
    return SnapshotResult(tuple(paths), tuple(failures), expected["require_all"], revision=revision)


def _verify_environment(password_env):
    environment = {key: value for key, value in os.environ.items() if not DUPLICACY_PASSWORD_KEYS.match(key)}
    if password_env is not None:
        variable = password_env.removeprefix("env:")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", variable):
            raise VerificationError("password environment name is invalid")
        secret = os.environ.get(variable, "")
        if not secret:
            raise VerificationError(f"backup encryption environment variable is unset or empty: {variable}")
        environment["DUPLICACY_PASSWORD"] = secret
    return environment


def verify_storage(storage, instance_id, *, binary=None, revision=None, chunks=False,
                   password_env=None) -> dict:
    if not isinstance(instance_id, str) or not instance_id:
        raise VerificationError("snapshot instance ID is required")
    if not isinstance(storage, str) or not storage:
        raise VerificationError("backup storage is required")
    if revision is not None and (type(revision) is not int or revision < 1):
        raise VerificationError("revision must be a positive integer")
    duplicacy = resolve_duplicacy_binary(explicit_binary=binary)
    if not is_remote_target(storage):
        storage_path = checked_path(storage, directory=False)
        if not storage_path.is_dir():
            raise VerificationError(f"backup storage is missing: {storage_path}")
    environment = _verify_environment(password_env)
    output = _run(duplicacy, ["info", str(storage)], cwd=Path.cwd(), environment=environment)
    encrypted = "The storage is encrypted with a password" in output
    if UNINITIALIZED_STORAGE in output:
        raise VerificationError("storage is not initialized")
    if encrypted:
        if password_env is None:
            raise VerificationError("encrypted storage requires password_env")
        output = _run(duplicacy, ["info", "-e", str(storage)], cwd=Path.cwd(), environment=environment)
        if "Compression level:" not in output:
            raise VerificationError("encrypted storage password is invalid")
    with tempfile.TemporaryDirectory(prefix="asp-duplicacy-verify-") as temporary:
        temporary = Path(temporary)
        arguments = ["init", "-repository", str(temporary)]
        if encrypted:
            arguments.append("-e")
        arguments.extend((instance_id, str(storage)))
        _run(duplicacy, arguments, cwd=temporary, environment=environment)
        _run(duplicacy, ["set", "-no-save-password"], cwd=temporary, environment=environment)
        check = ["check", "-id", instance_id]
        if revision is not None:
            check.extend(("-r", str(revision)))
        if chunks:
            check.append("-chunks")
        output = _run(duplicacy, check, cwd=temporary, environment=environment)
        match = re.search(r"([0-9]+) snapshots and ([0-9]+) revisions", output)
        revisions = int(match.group(2)) if match else (1 if revision is not None else 0)
        if revisions is None:
            match = re.search(r"snapshot .* at revision ([0-9]+)", output)
            revisions = int(match.group(1)) if match else 0
        if revisions < 1:
            raise VerificationError("storage has no matching revisions")
    return {"verified": True, "storage": str(storage), "instance_id": instance_id,
            "revisions": revisions, "revision": revision, "chunks_verified": bool(chunks)}


def is_excluded_runtime_top_level(name: str) -> bool:
    """True for top-level entries snapshots never carry (runtime/lock state)."""
    return name.casefold() in {entry.casefold() for entry in EXCLUDED_TOP_LEVEL} \
        or name.casefold() in {entry.casefold() for entry in EXCLUDED_TOP_FILES}


def run_duplicacy(binary, arguments, *, cwd, environment) -> str:
    """Shared Duplicacy subprocess primitive; raises VerificationError on failure."""
    return _run(binary, arguments, cwd=cwd, environment=environment)


def verify_environment(password_env) -> dict:
    """Shared password environment builder for read-only Duplicacy operations."""
    return _verify_environment(password_env)


LIST_STORAGE_LINE = re.compile(r"^Snapshot (?P<id>.+) revision (?P<revision>[0-9]+) created at ")


def list_storage_revisions(storage, instance_id, *, binary=None, password_env=None) -> list[int]:
    """Ascending revision numbers one snapshot ID holds on one storage."""
    if not isinstance(instance_id, str) or not instance_id:
        raise VerificationError("snapshot instance ID is required")
    if not isinstance(storage, str) or not storage:
        raise VerificationError("backup storage is required")
    duplicacy = resolve_duplicacy_binary(explicit_binary=binary)
    if not is_remote_target(storage):
        storage_path = checked_path(storage, directory=False)
        if not storage_path.is_dir():
            raise VerificationError(f"backup storage is missing: {storage_path}")
    environment = _verify_environment(password_env)
    output = _run(duplicacy, ["info", str(storage)], cwd=Path.cwd(), environment=environment)
    encrypted = "The storage is encrypted with a password" in output
    if UNINITIALIZED_STORAGE in output:
        raise VerificationError("storage is not initialized")
    if encrypted:
        if password_env is None:
            raise VerificationError("encrypted storage requires password_env")
        output = _run(duplicacy, ["info", "-e", str(storage)], cwd=Path.cwd(), environment=environment)
        if "Compression level:" not in output:
            raise VerificationError("encrypted storage password is invalid")
    with tempfile.TemporaryDirectory(prefix="asp-duplicacy-list-") as temporary:
        temporary = Path(temporary)
        arguments = ["init", "-repository", str(temporary)]
        if encrypted:
            arguments.append("-e")
        arguments.extend((instance_id, str(storage)))
        _run(duplicacy, arguments, cwd=temporary, environment=environment)
        _run(duplicacy, ["set", "-no-save-password"], cwd=temporary, environment=environment)
        output = _run(duplicacy, ["list", "-id", instance_id], cwd=temporary, environment=environment)
    revisions = sorted({int(match.group("revision")) for line in output.splitlines()
                        if (match := LIST_STORAGE_LINE.match(line))
                        and match.group("id") == instance_id})
    return revisions
