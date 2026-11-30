"""Thin offline server snapshots; callers already hold the selected root lease."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import stat

from backup_policy import reject_backup_environment, snapshot_options
from safe_paths import checked_path, WINDOWS_DEVICE
from verify_runtime import VerificationError


TIMESTAMP = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9]{6}")
DIGEST = re.compile(r"[0-9a-f]{64}")
EXCLUDED_TOP_LEVEL = {".instance-control", ".tmp"}
CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class SnapshotFailure:
    target: Path
    message: str


@dataclass(frozen=True)
class SnapshotResult:
    paths: tuple[Path, ...]
    failures: tuple[SnapshotFailure, ...]
    require_all: bool = False
    skipped: bool = False

    @property
    def success(self) -> bool:
        if self.skipped:
            return True
        return bool(self.paths) and (not self.require_all or not self.failures)


def _safe_relative(root: Path, path: Path) -> PurePosixPath:
    relative = PurePosixPath(path.relative_to(root).as_posix())
    if relative.is_absolute() or ".." in relative.parts:
        raise VerificationError(f"unsafe snapshot path: {relative}")
    for part in relative.parts:
        if part in ("", ".") or part.casefold() in EXCLUDED_TOP_LEVEL or WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" ")):
            raise VerificationError(f"unsafe snapshot path component: {part}")
    return relative


def _check_special(path: Path, *, directory=False) -> Path:
    checked = checked_path(path, directory=directory)
    metadata = checked.lstat()
    if directory:
        if not stat.S_ISDIR(metadata.st_mode):
            raise VerificationError(f"snapshot source must be an unaliased directory: {checked}")
        return checked
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
        raise VerificationError(f"snapshot source must be a regular file: {checked}")
    return checked


def validate_backup_targets(context) -> None:
    primary = checked_path(context.backup_bases[0], directory=False)
    if primary.exists() and not primary.is_dir():
        raise VerificationError(f"backup target is not a directory: {primary}")
    protected = [context.data_dir, *context.protected_paths]
    for base in context.backup_bases:
        resolved = checked_path(base, directory=False)
        if any(_overlaps(resolved, source) for source in protected):
            raise VerificationError(f"backup target overlaps protected path: {resolved}")


def _overlaps(first: Path, second: Path) -> bool:
    first, second = first.resolve(), second.resolve()
    try:
        first.relative_to(second)
    except ValueError:
        try:
            second.relative_to(first)
        except ValueError:
            return False
    return True


def _newest_snapshot(namespace: Path) -> datetime | None:
    newest = None
    if not namespace.is_dir():
        return newest
    for entry in namespace.iterdir():
        if TIMESTAMP.fullmatch(entry.name) and (entry / "COMPLETE").is_file():
            newest = max(newest or datetime.min.replace(tzinfo=timezone.utc), datetime.strptime(entry.name, "%Y%m%d-%H%M%S-%f").replace(tzinfo=timezone.utc))
    return newest


def _timestamp(namespace: Path, now: datetime) -> str:
    stamp = now.strftime("%Y%m%d-%H%M%S-%f")
    while (namespace / stamp).exists():
        now = now.replace(microsecond=now.microsecond + 1)
        if now.microsecond > 999999:
            raise VerificationError("cannot allocate a fresh snapshot timestamp")
        stamp = now.strftime("%Y%m%d-%H%M%S-%f")
    return stamp


def _write_exclusive(path: Path, payload: bytes = b"") -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        if payload:
            stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _remove_tree(path: Path) -> None:
    checked_path(path)
    shutil.rmtree(path)


def _copy_snapshot(context, target: Path, stamp: str) -> Path:
    namespace = checked_path(target / context.instance_id)
    namespace.mkdir(parents=True, exist_ok=True)
    staging = checked_path(namespace / f".{stamp}.partial-{os.urandom(6).hex()}")
    staging.mkdir(mode=0o700)
    try:
        data = checked_path(staging / "data")
        data.mkdir(mode=0o700)
        entries = []
        for root, directories, filenames in os.walk(context.data_dir, followlinks=False):
            current = Path(root)
            relative_root = current.relative_to(context.data_dir)
            if relative_root == Path("."):
                directories[:] = sorted(name for name in directories if name not in EXCLUDED_TOP_LEVEL)
            for name in sorted(directories):
                source = _check_special(current / name, directory=True)
                destination = data / _safe_relative(context.data_dir, source)
                destination.mkdir(mode=0o700)
            for name in sorted(filenames):
                source = _check_special(current / name)
                if current == context.data_dir and name in EXCLUDED_TOP_LEVEL:
                    continue
                relative = _safe_relative(context.data_dir, source)
                destination = data / relative
                destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                digest = hashlib.sha256()
                descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_BINARY", 0))
                try:
                    opened = os.fstat(descriptor)
                    if (opened.st_mode, opened.st_nlink) != (source.lstat().st_mode, source.lstat().st_nlink):
                        raise VerificationError(f"snapshot source changed while opening: {source}")
                    with os.fdopen(descriptor, "rb") as source_stream, destination.open("xb") as output:
                        while chunk := source_stream.read(CHUNK_SIZE):
                            output.write(chunk)
                            digest.update(chunk)
                        output.flush()
                        os.fsync(output.fileno())
                except OSError as error:
                    raise VerificationError(f"cannot safely copy snapshot source: {source}: {error}") from error
                entries.append((relative.as_posix(), digest.hexdigest()))
        manifest = "".join(f"{digest}  data/{relative}\n" for relative, digest in sorted(entries)).encode("utf-8")
        _write_exclusive(staging / "manifest.sha256", manifest)
        _write_exclusive(staging / "COMPLETE")
        snapshot = checked_path(namespace / stamp)
        os.replace(staging, snapshot)
        return snapshot
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def _prune(namespace: Path, keep: int) -> None:
    if not namespace.is_dir() or keep < 1:
        return
    complete = []
    for entry in namespace.iterdir():
        if TIMESTAMP.fullmatch(entry.name) and (entry / "COMPLETE").is_file():
            complete.append(entry)
    for old in sorted(complete, key=lambda item: item.name)[:-keep]:
        _remove_tree(old)


def create_snapshot(context, *, operation="manual", min_interval=None, keep=None,
                    require_all=None, required=None) -> SnapshotResult:
    reject_backup_environment()
    expected = snapshot_options(context.backup_policy, operation)
    supplied = {"min_interval": min_interval, "keep": keep, "require_all": require_all, "required": required}
    for name, value in supplied.items():
        if value is not None and value != expected[name]:
            raise VerificationError(f"snapshot {name} differs from captured policy/operation")
    min_interval, keep, require_all = (expected[name] for name in ("min_interval", "keep", "require_all"))
    checked_path(context.data_dir)
    if not context.data_dir.is_dir():
        raise VerificationError(f"instance directory is not a directory: {context.data_dir}")
    validate_backup_targets(context)
    primary = checked_path(context.backup_bases[0], directory=False)
    namespace = checked_path(primary / context.instance_id)
    if min_interval:
        newest = _newest_snapshot(namespace)
        if newest is not None and datetime.now(timezone.utc) - newest < timedelta(minutes=min_interval):
            return SnapshotResult((), (), require_all, True)
    now = datetime.now(timezone.utc)
    stamp = _timestamp(namespace, now)
    paths, failures = [], []
    for index, base in enumerate(context.backup_bases):
        target = checked_path(base, directory=False)
        try:
            snapshot = _copy_snapshot(context, target, stamp)
            paths.append(snapshot)
            _prune(checked_path(target / context.instance_id), keep)
        except (OSError, ValueError, VerificationError) as error:
            failures.append(SnapshotFailure(target, str(error)))
            if index == 0 or require_all:
                break
    return SnapshotResult(tuple(paths), tuple(failures), require_all)


def verify_snapshot(snapshot) -> dict:
    snapshot = checked_path(snapshot)
    marker = checked_path(snapshot / "COMPLETE", directory=False)
    if not marker.is_file() or marker.stat().st_size != 0:
        raise VerificationError("snapshot requires an empty regular COMPLETE marker")
    manifest_path = checked_path(snapshot / "manifest.sha256", directory=False)
    if not manifest_path.is_file():
        raise VerificationError("snapshot requires a manifest.sha256 file")
    data = checked_path(snapshot / "data")
    if not data.is_dir():
        raise VerificationError("snapshot requires a data directory")
    entries = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  data/([^\\/:]+(?:/[^\\/:]+)*)", line)
        if match is None:
            raise VerificationError("invalid snapshot hash manifest")
        digest, relative = match.groups()
        parsed = PurePosixPath(relative)
        if parsed.is_absolute() or ".." in parsed.parts:
            raise VerificationError("unsafe snapshot manifest path")
        for part in parsed.parts:
            if part in ("", ".") or part.casefold() in EXCLUDED_TOP_LEVEL or WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" ")):
                raise VerificationError("unsafe snapshot manifest path component")
        if relative in entries:
            raise VerificationError("duplicate snapshot manifest path")
        entries[relative] = digest
    actual = {}
    for root, directories, filenames in os.walk(data, followlinks=False):
        current = Path(root)
        for name in directories:
            _check_special(current / name, directory=True)
        for name in filenames:
            path = _check_special(current / name)
            actual[path.relative_to(data).as_posix()] = path
    if set(actual) != set(entries):
        raise VerificationError("snapshot manifest does not cover the exact data files")
    for relative, path in actual.items():
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            while chunk := stream.read(CHUNK_SIZE):
                digest.update(chunk)
        if digest.hexdigest() != entries[relative]:
            raise VerificationError(f"snapshot checksum mismatch: data/{relative}")
    return {"verified": True, "file_count": len(entries), "snapshot": str(snapshot)}
