"""OS-backed offline exclusion; never infer exclusion from a bare PID.

These primitives are deliberately independent of catalog and lifecycle policy.
Callers hold the deployment lease and every reserved instance lease throughout
their transaction. A lease file is permanent: unlinking it would split owners.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tempfile


class ProcessSafetyError(RuntimeError):
    """A cooperating process cannot be excluded; refuse to launch or mutate."""


class LeaseBusy(ProcessSafetyError):
    """Another cooperating process holds a lease."""


def _checked_path(value):
    path = Path(value)
    if not path.is_absolute():
        path = Path.cwd() / path
    # Inspect lexical ancestors before resolve() can hide a link followed by .. .
    cursor = Path(path.anchor)
    for part in path.parts[1:]:
        cursor /= part
        try:
            info = cursor.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        ):
            raise ProcessSafetyError(f"links and junctions are not allowed: {cursor}")
    return path.resolve()


def root_lease_path(root):
    return _checked_path(root) / ".instance-control" / "lease.lock"


def deployment_lease_path(control_dir):
    return _checked_path(control_dir) / "deployment.lock"


class Lease:
    """Nonblocking exclusive OS lease, held until the last handle closes.

    In particular, do NOT call flock(LOCK_UN): a Linux launch marks the file
    descriptor inheritable and the replaced JVM retains the lease until exit.
    Windows launchers hold the lease for the foreground child's full lifetime.
    """

    def __init__(self, path):
        self.path = _checked_path(path)
        self.fd = None

    @property
    def held(self):
        return self.fd is not None

    def acquire(self):
        if self.held:
            raise ProcessSafetyError(f"lease already acquired: {self.path}")
        _checked_path(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(self.path, flags, 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ProcessSafetyError(f"lease must be a regular unaliased file: {self.path}")
            _checked_path(self.path)
            if os.stat(self.path).st_ino != info.st_ino:
                raise ProcessSafetyError(f"lease file changed while opening: {self.path}")
            if os.name == "nt":
                import instance_process_windows as windows

                try:
                    windows.lock(fd)
                except OSError as exc:
                    if exc.winerror in (32, 33, 158):
                        raise LeaseBusy(f"lease busy: {self.path}") from exc
                    raise
            elif os.name == "posix":
                import fcntl

                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise LeaseBusy(f"lease busy: {self.path}") from exc
            else:
                raise ProcessSafetyError("instance exclusion supports Windows and POSIX only")
            self.fd = fd
        except BaseException:
            os.close(fd)
            raise
        return self

    def set_inheritable(self):
        if not self.held:
            raise ProcessSafetyError(f"lease is not held: {self.path}")
        if os.name != "nt":
            os.set_inheritable(self.fd, True)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *_):
        self.close()


def atomic_json(path, document):
    """Persist JSON before publication, with same-directory atomic replacement."""
    path = _checked_path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(document, stream, sort_keys=True, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "nt":
            import instance_process_windows as windows

            windows.durable_replace(temporary, path)
        else:
            os.replace(temporary, path)
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)
