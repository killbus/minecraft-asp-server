"""Whole-instance offline restore: verify, stage, validate, then swap state.

The restore engine never writes a `.duplicacy` workspace into the instance
directory: every Duplicacy command runs from a disposable external preference
directory against a same-volume staging tree. In-place mode holds both canonical
leases (deployment + instance root), validates the staged copy (no links, one
readable native save, per-world per-instance invariant), then swaps state
entries through a same-volume stash while the lease file, runtime binaries and
top-level plugin JARs stay untouched in place. A swap failure rolls back the
already-moved state as far as possible and reports the stash path.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from backup_policy import reject_backup_environment
from instance_backup import (
    is_excluded_runtime_top_level,
    list_storage_revisions,
    resolve_duplicacy_binary,
    run_duplicacy,
    verify_environment,
    verify_storage,
)
from instance_process import Lease, LeaseBusy, deployment_lease_path, root_lease_path
from verify_runtime import VerificationError

RESTORE_STAGING_PREFIX = ".restore-staging-"
RESTORE_STASH_PREFIX = ".restore-stash-"
# Runtime entries restored snapshots never carry and in-place swaps never touch:
# top-level directories and files, plus the plugins' own top-level JAR files.
PRESERVED_TOP_LEVEL_DIRS = frozenset((
    ".instance-control", ".tmp", ".duplicacy", "logs", "crash-reports",
    "cache", "libraries", "versions",
))
PRESERVED_TOP_LEVEL_FILES = frozenset(("paper-server.jar",))


@dataclass(frozen=True)
class RestorePlan:
    instance_id: str
    storage: str
    target_index: int
    revision: int
    mode: str
    destination: str
    chunks_verified: bool
    stash_dir: str | None = None


@dataclass(frozen=True)
class RestoreResult:
    code: int
    instance_id: str
    storage: str
    target_index: int
    revision: int
    mode: str
    destination: str
    stash_path: str | None
    chunks_verified: bool
    level_name: str | None
    restored_entries: tuple[str, ...]
    preserved_runtime_entries: tuple[str, ...]


class RestoreFailure(RuntimeError):
    """A restore step failed after planning; the message is user-facing."""


def _utc_stamp():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def _catalog_storage(context, target_index):
    if type(target_index) is not int or not 0 <= target_index < len(context.backup_bases):
        raise VerificationError(
            f"backup target index is out of range: {target_index} (0..{len(context.backup_bases) - 1})")
    return str(context.backup_bases[target_index])


def _password_env(context):
    return verify_environment(context.backup_policy.password)


def _reject_overlap(candidate: Path, context):
    from instance_context import overlaps

    protected = [context.data_dir, context.control_dir, *context.protected_paths,
                 *(Path(base) for base in context.backup_bases if not re.match(r"^[a-z][a-z0-9+.-]*://", str(base)))]
    for path in protected:
        if overlaps(candidate, path):
            raise VerificationError(f"restore target overlaps a protected path: {candidate}")


def _validate_staging(staging: Path, *, strip_excluded: bool = False):
    """Four read-only gates before any state enters the instance directory."""
    from instance_context import read_native_level_name, validate_single_world

    # 1. zero .duplicacy and .instance-control: a dirty historical snapshot must
    # not leak its workspace or control state into the instance directory.
    for excluded in (".duplicacy", ".instance-control"):
        dirty = staging / excluded
        if dirty.exists():
            if not strip_excluded:
                raise RestoreFailure(f"staged snapshot carries a {excluded} workspace: {dirty}")
            shutil.rmtree(dirty)
    # 2. file safety: no links, junctions, shared hard links or special files.
    # checked_path inspects every ancestor (Windows reparse points included);
    # the file hard-link rule applies to regular files only, because ordinary
    # POSIX directories always report st_nlink >= 2.
    from safe_paths import checked_path

    def refuse(error):
        raise error

    for directory, subdirectories, filenames in os.walk(staging, followlinks=False, onerror=refuse):
        current = Path(directory)
        for name in subdirectories:
            path = current / name
            try:
                checked_path(path, directory=True)
            except (OSError, RuntimeError, VerificationError) as error:
                raise RestoreFailure(f"staged snapshot directory is unsafe: {path}: {error}") from error
        for name in filenames:
            path = current / name
            try:
                metadata = checked_path(path, directory=False).lstat()
            except (OSError, RuntimeError, VerificationError) as error:
                raise RestoreFailure(f"staged snapshot entry is unsafe: {path}: {error}") from error
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
                raise RestoreFailure(f"staged snapshot entry is not a regular unshared file: {path}")
    level_name = read_native_level_name(staging)
    # 3. the primary save must carry a readable level.dat.
    save = staging / level_name
    if save.is_dir():
        marker = save / "level.dat"
        if not marker.exists():
            raise RestoreFailure(f"staged primary save is missing level.dat: {marker}")
        try:
            with gzip.open(marker, "rb") as stream:
                payload = stream.read(1)
        except (OSError, EOFError) as error:
            raise RestoreFailure(f"staged level.dat is not a valid gzip stream: {marker}: {error}") from error
        if not payload:
            raise RestoreFailure(f"staged level.dat is empty: {marker}")
    # 4. one native save per instance, even inside history.
    try:
        validate_single_world(staging, level_name)
    except VerificationError as error:
        raise RestoreFailure(f"staged snapshot violates the single-world invariant: {error}") from error
    return level_name


def _duplicacy_stage(binary, staging: Path, pref_root: Path, storage: str, instance_id: str,
                     revision: int, encrypted: bool, zstd: bool, environment):
    arguments = ["init", "-repository", str(staging.resolve())]
    if encrypted:
        arguments.append("-e")
    if zstd:
        arguments.append("-zstd")
    arguments.extend((instance_id, storage))
    try:
        run_duplicacy(binary, arguments, cwd=pref_root, environment=environment)
        run_duplicacy(binary, ["set", "-no-save-password"], cwd=pref_root, environment=environment)
        run_duplicacy(binary, ["restore", "-r", str(revision), "-hash", "-overwrite", "-delete"],
                      cwd=pref_root, environment=environment)
    except (OSError, VerificationError) as error:
        raise RestoreFailure(f"duplicacy restore failed: {error}") from error


def _plan(context, *, revision, target_index, to_dir, dry_run, chunks):
    reject_backup_environment()
    storage = _catalog_storage(context, target_index)
    if revision is not None and (type(revision) is not int or revision < 1):
        raise VerificationError("--revision must be a positive integer")
    if to_dir is not None:
        if dry_run:
            raise VerificationError("--dry-run supports the default in-place plan only; drop --to")
        from instance_context import checked_path

        candidate = Path(to_dir)
        if candidate.exists() and not candidate.is_dir():
            raise VerificationError(f"restore target is not a directory: {candidate}")
        if candidate.is_dir() and any(candidate.iterdir()):
            raise VerificationError(f"restore target must be an empty directory: {candidate}")
        # Absent or empty directory: bind it through the path safety contract.
        candidate = checked_path(candidate, directory=True)
        _reject_overlap(candidate, context)
    binary = resolve_duplicacy_binary(context.backup_policy)
    environment = _password_env(context)
    encrypted = context.backup_policy.password is not None
    revisions = list_storage_revisions(storage, context.instance_id, binary=binary,
                                       password_env=context.backup_policy.password)
    if not revisions:
        raise RestoreFailure(f"storage holds no snapshots for instance: {context.instance_id}")
    resolved = max(revisions) if revision is None else revision
    if resolved not in revisions:
        raise RestoreFailure(f"storage holds no revision {resolved} for instance: {context.instance_id}")
    verification = verify_storage(storage, context.instance_id, binary=binary, revision=resolved,
                                  chunks=chunks, password_env=context.backup_policy.password)
    return storage, binary, environment, encrypted, resolved, bool(verification["chunks_verified"])


def _in_place(context, *, revision, target_index, chunks, dry_run):
    storage, binary, environment, encrypted, resolved, chunks_verified = _plan(
        context, revision=revision, target_index=target_index, to_dir=None,
        dry_run=dry_run, chunks=chunks)
    if dry_run:
        return RestoreResult(0, context.instance_id, storage, target_index, resolved, "dry_run",
                             str(context.data_dir), None, chunks_verified, None, (), ())
    from instance_context import validate_policy_binding

    # Re-validate the deployment under both canonical leases, exactly like a backup.
    with Lease(deployment_lease_path(context.control_dir)) as deployment_lease, \
            Lease(root_lease_path(context.data_dir)) as root_lease:
        from instance_context import load_deployment

        fresh = load_deployment(context.repository, context.catalog_path)
        validate_policy_binding(context, fresh)
        current = fresh.select(context.instance_id, for_start=False)
        if current.catalog_instance != context.catalog_instance or current.profile_sha256 != context.profile_sha256:
            raise VerificationError("instance declaration changed; restart the owner before restore")
        storage, binary, environment, encrypted, resolved, chunks_verified = _plan(
            current, revision=revision, target_index=target_index, to_dir=None,
            dry_run=False, chunks=chunks)
        return _restore_in_place(current, binary, environment, encrypted, storage, resolved,
                                 chunks_verified, deployment_lease, root_lease)


def _restore_in_place(context, binary, environment, encrypted, storage, revision, chunks_verified,
                      deployment_lease, root_lease):
    del deployment_lease, root_lease  # held by the caller for the whole transaction
    parent = context.data_dir.parent
    stamp = _utc_stamp()
    staging = parent / f"{RESTORE_STAGING_PREFIX}{context.instance_id}-{stamp}-{os.getpid()}"
    pref_root = Path(tempfile.mkdtemp(prefix="asp-duplicacy-restore-pref-"))
    try:
        staging.mkdir(mode=0o700)
        _duplicacy_stage(binary, staging, pref_root, storage, context.instance_id,
                         revision, encrypted, context.backup_policy.zstd, environment)
        level_name = _validate_staging(staging, strip_excluded=True)
        stash_dir = parent / f"{RESTORE_STASH_PREFIX}{context.instance_id}-{stamp}-{os.getpid()}"
        restored, preserved = _swap_into_place(context.data_dir, staging, stash_dir)
        return RestoreResult(0, context.instance_id, storage, 0, revision, "in_place",
                             str(context.data_dir), str(stash_dir), chunks_verified, level_name,
                             tuple(restored), tuple(preserved))
    finally:
        # Success and failure both clean staging; the stash directory survives.
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(pref_root, ignore_errors=True)


def _preserved_top_level(name: str) -> bool:
    if is_excluded_runtime_top_level(name):
        return True
    return name.casefold() in PRESERVED_TOP_LEVEL_DIRS or name.casefold() in PRESERVED_TOP_LEVEL_FILES


def _swap_into_place(data_dir: Path, staging: Path, stash_dir: Path):
    """Move state entries out to the stash, then staged entries in; rollback on error."""
    restored, preserved = [], []
    moved_out, moved_in = [], []  # (source, destination) pairs for rollback
    stash_dir.mkdir(mode=0o700)

    def plugins_jars(directory):
        if not directory.is_dir():
            return []
        return [entry for entry in directory.iterdir()
                if entry.is_file() and entry.name.endswith(".jar")]

    try:
        # Phase A: move current state entries into the stash, in place names first.
        for entry in sorted(data_dir.iterdir(), key=lambda item: item.name):
            if entry.name.casefold() == "plugins" and entry.is_dir():
                for jar in plugins_jars(entry):
                    preserved.append(f"plugins/{jar.name}")
                children = [child for child in entry.iterdir()
                            if not (child.is_file() and child.name.endswith(".jar"))]
                for child in children:
                    destination = stash_dir / "plugins" / child.name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(child, destination)
                    moved_out.append((destination, child))
                continue
            if _preserved_top_level(entry.name):
                preserved.append(entry.name)
                continue
            destination = stash_dir / entry.name
            os.replace(entry, destination)
            moved_out.append((destination, entry))
        # Phase B: move staged state entries into the instance directory.
        for entry in sorted(staging.iterdir(), key=lambda item: item.name):
            if _preserved_top_level(entry.name):
                continue
            if entry.name.casefold() == "plugins" and entry.is_dir():
                target_plugins = data_dir / "plugins"
                target_plugins.mkdir(parents=True, exist_ok=True)
                for child in entry.iterdir():
                    if child.is_file() and child.name.endswith(".jar"):
                        continue
                    destination = target_plugins / child.name
                    if destination.exists():
                        raise OSError(f"restore destination already exists: {destination}")
                    os.replace(child, destination)
                    moved_in.append((destination, child))
                continue
            destination = data_dir / entry.name
            if destination.exists():
                raise OSError(f"restore destination already exists: {destination}")
            os.replace(entry, destination)
            moved_in.append((destination, entry))
            restored.append(entry.name)
    except OSError as error:
        # Rollback: staged entries back to staging, stashed originals back in place.
        rollback_errors = []
        for destination, child in moved_in:
            try:
                os.replace(destination, child)
            except OSError as rollback:
                rollback_errors.append(str(rollback))
        for destination, child in moved_out:
            try:
                os.replace(destination, child)
            except OSError as rollback:
                rollback_errors.append(str(rollback))
        detail = "; ".join(rollback_errors) if rollback_errors else "original state restored"
        raise RestoreFailure(
            f"restore swap failed: {error}; rolled back to the pre-restore state ({detail}); "
            f"inspect the stash directory: {stash_dir}") from error
    return restored, preserved


def _extract_to(context, *, revision, target_index, to_dir, chunks):
    from instance_context import checked_path

    storage, binary, environment, encrypted, resolved, chunks_verified = _plan(
        context, revision=revision, target_index=target_index, to_dir=to_dir,
        dry_run=False, chunks=chunks)
    destination = checked_path(to_dir, directory=True)
    parent = destination.parent
    parent.mkdir(parents=True, exist_ok=True)
    stamp = _utc_stamp()
    staging = parent / f"{RESTORE_STAGING_PREFIX}extract-{context.instance_id}-{stamp}-{os.getpid()}"
    pref_root = Path(tempfile.mkdtemp(prefix="asp-duplicacy-restore-pref-"))
    try:
        staging.mkdir(mode=0o700)
        _duplicacy_stage(binary, staging, pref_root, storage, context.instance_id,
                         resolved, encrypted, context.backup_policy.zstd, environment)
        level_name = _validate_staging(staging, strip_excluded=True)
        destination.mkdir(parents=True, exist_ok=True)
        for entry in sorted(staging.iterdir()):
            if _preserved_top_level(entry.name):
                continue  # staged runtime entries never enter the destination
            if entry.name.casefold() == "plugins" and entry.is_dir():
                destination.joinpath("plugins").mkdir(exist_ok=True)
                for child in sorted(entry.iterdir()):
                    if child.is_file() and child.name.endswith(".jar"):
                        continue
                    os.replace(child, destination / "plugins" / child.name)
                continue
            os.replace(entry, destination / entry.name)
        return RestoreResult(0, context.instance_id, storage, target_index, resolved, "extract",
                             str(destination), None, chunks_verified, level_name, (), ())
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(pref_root, ignore_errors=True)


def dispatch_restore(context, *, revision=None, target_index=0, to_dir=None,
                     dry_run=False, chunks=False) -> dict:
    """serverctl entry: plan, extract or swap one whole instance back into place."""
    if to_dir is not None:
        result = _extract_to(context, revision=revision, target_index=target_index,
                             to_dir=to_dir, chunks=chunks)
    else:
        result = _in_place(context, revision=revision, target_index=target_index,
                           chunks=chunks, dry_run=dry_run)
    return {"code": result.code, "instance_id": result.instance_id, "storage": result.storage,
            "target_index": result.target_index, "revision": result.revision, "mode": result.mode,
            "destination": result.destination, "stash_path": result.stash_path,
            "chunks_verified": result.chunks_verified, "level_name": result.level_name,
            "restored_entries": list(result.restored_entries),
            "preserved_runtime_entries": list(result.preserved_runtime_entries)}


def main(argv=None):
    import argparse

    from instance_context import load_deployment
    from instance_process import ProcessSafetyError

    repository = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance")
    parser.add_argument("--revision", type=int)
    parser.add_argument("--target", dest="target_index", type=int, default=0)
    parser.add_argument("--to", dest="to_dir")
    parser.add_argument("--dry-run", dest="dry_run", action="store_true")
    parser.add_argument("--chunks", action="store_true")
    args = parser.parse_args(argv)
    try:
        context = load_deployment(repository).select(args.instance, for_start=False)
        result = dispatch_restore(context, revision=args.revision,
                                  target_index=args.target_index, to_dir=args.to_dir,
                                  dry_run=args.dry_run, chunks=args.chunks)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except LeaseBusy as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3
    except ProcessSafetyError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    except (RestoreFailure, VerificationError, OSError, ValueError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
