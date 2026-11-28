"""Legacy flat snapshots under an already-held canonical root lease."""

from contextlib import ExitStack
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import time

from backup_settings import checked_path, targets, validate_snapshot, TIMESTAMP
from instance_backup import _collect_data
from instance_process import Lease, root_lease_path
from verify_runtime import VerificationError, fingerprint


def _integer(name, default):
    text = os.environ.get(name, str(default))
    if not text.isascii() or not text.isdecimal():
        raise VerificationError(f"{name} must be a nonnegative integer")
    return int(text)


def legacy_backup(context, held_lease, min_interval=0, *, path_format="sh"):
    """Preserve flat layout and mirror/freshness semantics without lease re-entry."""
    if not held_lease.held or held_lease.path != root_lease_path(context.data_dir):
        raise VerificationError("legacy snapshot requires the selected instance lease")
    server = checked_path(context.data_dir)
    if not (server / "paper-server.jar").is_file():
        raise VerificationError("not a server dir: paper-server.jar missing")
    settings = checked_path(os.environ.get("SETTINGS_DIR") or context.repository / "settings")
    files, directories = _collect_data(server)
    destinations = targets(context.repository, server, settings, format=path_format)
    if settings.exists():
        directories.add("settings")
        for current, subdirs, names in os.walk(settings, followlinks=False):
            current = Path(current)
            checked_path(current)
            for name in subdirs:
                path = checked_path(current / name)
                directories.add("settings/" + path.relative_to(settings).as_posix())
            for name in names:
                path = checked_path(current / name, directory=False)
                if not name.endswith(".example.json"):
                    files["settings/" + path.relative_to(settings).as_posix()] = path
    keep = _integer("KEEP", 5)
    require_all = os.environ.get("BACKUP_REQUIRE_ALL") == "1"
    if keep < 1:
        raise VerificationError("KEEP must be at least 1")
    with ExitStack() as locks:
        for target in sorted(destinations):
            locks.enter_context(Lease(target.parent / f".{target.name}.legacy-backup.lock"))
        histories = {target: _history(target) for target in destinations}
        if min_interval > 0 and all(any(
            (snapshot / "COMPLETE").is_file() and
            time.time() - (snapshot / "COMPLETE").stat().st_mtime < min_interval * 60
            for snapshot in history) for history in histories.values()):
            print(f"[backup] SKIP: every target has a complete backup younger than {min_interval}m")
            return 0
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        failures = []
        for index, target in enumerate(destinations):
            snapshot = None
            created = False
            try:
                snapshot = validate_snapshot(target, stamp, new=True)
                snapshot.mkdir(parents=True)
                created = True
                for name in sorted(directories):
                    (snapshot / name).mkdir(parents=True, exist_ok=True)
                hashes = []
                for name, source in sorted(files.items()):
                    checked_path(source, directory=False)
                    destination = snapshot / name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, destination)
                    digest = fingerprint(source)
                    if fingerprint(destination) != digest:
                        raise VerificationError(f"snapshot copy verification failed: {name}")
                    hashes.append(f"{digest}  ./{name}\n")
                (snapshot / "MANIFEST.txt").write_text(f"# Paper backup {stamp}\n" + "".join(hashes), encoding="utf-8", newline="\n")
                (snapshot / "COMPLETE").write_bytes(b"")
                _prune(target, keep)
                print(f"[backup] OK: {snapshot}")
            except (OSError, ValueError, VerificationError) as error:
                failures.append(index)
                print(f"[backup] ERROR: target failed: {target}: {error}")
                if created and snapshot is not None and not (snapshot / "COMPLETE").exists():
                    _remove(target, stamp)
        if 0 in failures or (require_all and failures):
            return 1
        if failures:
            print(f"[backup] WARN: {len(failures)} mirror targets failed")
        return 0


def _history(target):
    if not target.exists():
        return []
    return sorted((validate_snapshot(target, child.name) for child in target.iterdir()
                   if TIMESTAMP.fullmatch(child.name)), reverse=True)


def _remove(target, stamp):
    snapshot = validate_snapshot(target, stamp)
    if snapshot.parent != checked_path(target):
        raise VerificationError("snapshot removal escapes target")
    shutil.rmtree(snapshot)


def _prune(target, keep):
    complete = 0
    for snapshot in _history(target):
        if (snapshot / "COMPLETE").is_file():
            complete += 1
            if complete <= keep:
                continue
        _remove(target, snapshot.name)
