"""OS-backed instance ownership; never infer ownership from a bare PID.

These primitives are deliberately independent of catalog and lifecycle policy.
Callers hold the deployment lease and every reserved instance lease throughout
their transaction. A lease file is permanent: unlinking it would split owners.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import uuid


class ProcessSafetyError(RuntimeError):
    """Ownership cannot be proved; refuse to launch or mutate."""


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

    In particular, do NOT call flock(LOCK_UN): the child inherits the same
    open file description on Linux and must retain the lease after owner loss.
    Windows locks are non-inherited; the atomically assigned Job contains the
    child while durable launch evidence closes the asynchronous-exit window.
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
            elif sys.platform == "linux":
                import fcntl

                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise LeaseBusy(f"lease busy: {self.path}") from exc
            else:
                raise ProcessSafetyError("instance ownership supports Windows and Linux only")
            self.fd = fd
        except BaseException:
            os.close(fd)
            raise
        return self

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


def _validate_identity(identity):
    if (
        not isinstance(identity, dict)
        or set(identity) != {"pid", "created", "platform"}
        or type(identity["pid"]) is not int
        or identity["pid"] <= 0
        or not isinstance(identity["created"], str)
        or not identity["created"]
        or identity["platform"] != ("windows" if os.name == "nt" else sys.platform)
    ):
        raise ProcessSafetyError("invalid process creation identity")
    return identity


def process_identity(pid):
    """Return live PID + OS creation identity, None only for proven exit.

    Permission errors and unavailable /proc metadata are never treated as exit.
    Linux's boot UUID prevents a PID/start-tick match after reboot.
    """
    if type(pid) is not int or pid <= 0:
        raise ProcessSafetyError("process PID must be a positive integer")
    try:
        if os.name == "nt":
            import instance_process_windows as windows

            return windows.process_identity(pid)
        if sys.platform != "linux":
            raise ProcessSafetyError("process identity supports Windows and Linux only")
        try:
            text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        except FileNotFoundError:
            # Missing procfs itself must not masquerade as a dead process.
            if not Path("/proc/self/stat").is_file():
                raise ProcessSafetyError("process evidence unavailable: /proc is not mounted")
            return None
        fields = text[text.rindex(")") + 2:].split()
        if fields[0] in {"Z", "X"}:
            return None
        boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
        return {"pid": pid, "created": f"{boot}:{int(fields[19])}", "platform": "linux"}
    except (OSError, ValueError, IndexError) as exc:
        raise ProcessSafetyError(f"cannot inspect process {pid}: {exc}") from exc


def alive(identity):
    identity = _validate_identity(identity)
    current = process_identity(identity["pid"])
    return current == identity


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProcessSafetyError(f"duplicate process-state key: {key}")
        result[key] = value
    return result


def ensure_previous_exited(state_path):
    """Refuse incomplete intent or a live recorded child, even after lock loss.

    Call only while holding the same deployment lease as the earlier launch.
    A missing identity after an intent cannot prove that creation never happened.
    Such a crash needs explicit offline operator investigation, not a timeout.
    """
    path = _checked_path(state_path)
    try:
        with path.open(encoding="utf-8") as stream:
            state = json.load(stream, object_pairs_hook=_unique_object)
    except FileNotFoundError:
        return
    except (OSError, ValueError) as exc:
        raise ProcessSafetyError(f"cannot read launch evidence: {path}") from exc
    required = {"schema_version", "generation", "phase", "owner", "child", "cwd", "argv"}
    if not isinstance(state, dict) or set(state) != required or state["schema_version"] != 1:
        raise ProcessSafetyError("invalid launch evidence; recovery required")
    _validate_identity(state["owner"])
    if state["phase"] not in {"intent", "created", "exited"}:
        raise ProcessSafetyError("unknown launch phase; recovery required")
    if state["phase"] == "intent" or state["child"] is None:
        raise ProcessSafetyError("incomplete launch intent; offline recovery required")
    if alive(state["child"]):
        raise ProcessSafetyError("previous child still exists; recovery required")


class OwnedChild:
    """Private stdin and stable process handle for one launch generation."""

    def __init__(self, process, identity, state_paths, state):
        self._process = process
        self.identity = identity
        self.pid = identity["pid"]
        self.stdin = process.stdin
        self.stdout = process.stdout
        self._state_paths = state_paths
        self._state = state
        self._stdin_lock = threading.Lock()
        self._exit_recorded = False

    def _record_exit(self, result):
        if result is not None and not self._exit_recorded:
            self._state["phase"] = "exited"
            for path in self._state_paths:
                atomic_json(path, self._state)
            self._exit_recorded = True
        return result

    def poll(self):
        return self._record_exit(self._process.poll())

    def wait(self, timeout=None):
        return self._record_exit(self._process.wait(timeout))

    def send(self, line):
        if not isinstance(line, str) or any(c in line for c in "\r\n\x00"):
            raise ValueError("console input must be a single line")
        with self._stdin_lock:
            if self.poll() is not None:
                raise ProcessSafetyError("cannot write to an exited child")
            self.stdin.write((line + "\n").encode("utf-8"))
            self.stdin.flush()

    def close(self):
        """Release handles after confirmed exit; never force a normal stop."""
        if self.poll() is None:
            raise ProcessSafetyError("cannot close a live child; request graceful stop first")
        for stream in (self.stdin, self.stdout):
            if stream is not None:
                stream.close()
        if os.name == "nt":
            self._process.close()


def launch(argv, cwd, leases, state_path, hook=None, evidence_paths=(), generation=None):
    """Launch with two lifetime leases and durable intent/creation publication.

    ``hook(stage)`` is an in-process test fault hook, never a catalog setting.
    On Linux exec retains both leases, including if the owner dies before PID
    publication. On Windows the Job is attached atomically while suspended.
    """
    leases = tuple(leases)
    if len(leases) < 2 or any(not item.held for item in leases):
        raise ProcessSafetyError("launch requires acquired deployment and instance leases")
    if len({os.path.normcase(str(item.path)) for item in leases}) != len(leases):
        raise ProcessSafetyError("launch leases must be distinct")
    if not isinstance(argv, (list, tuple)) or not argv or any(
        not isinstance(arg, str) or "\x00" in arg for arg in argv
    ):
        raise ProcessSafetyError("launch requires a nonempty argv array")
    cwd = _checked_path(cwd)
    if not cwd.is_dir():
        raise ProcessSafetyError("launch cwd must be an existing directory")
    state_paths = tuple(dict.fromkeys(_checked_path(path) for path in (state_path, *evidence_paths)))
    for path in state_paths:
        ensure_previous_exited(path)
    invoke = hook if hook is not None else lambda _stage: None
    invoke("before_intent")
    if generation is not None and (not isinstance(generation, str) or str(uuid.UUID(generation)) != generation):
        raise ProcessSafetyError("launch generation must be a canonical UUID")
    state = {
        "schema_version": 1,
        "generation": generation or str(uuid.uuid4()),
        "phase": "intent",
        "owner": process_identity(os.getpid()),
        "child": None,
        "cwd": str(cwd),
        "argv": list(argv),
    }
    if state["owner"] is None:
        raise ProcessSafetyError("owner process identity unavailable")
    # Construct and validate Windows attributes before publishing an intent.
    # An unsupported atomic Job API must refuse before any child is created.
    if os.name == "nt":
        import instance_process_windows as windows

        process = windows.SuspendedProcess()
    else:
        process = None
    try:
        for path in state_paths:
            atomic_json(path, state)
        invoke("after_intent")
        if os.name == "nt":
            process.create(argv, cwd)
        else:
            process = subprocess.Popen(
                argv, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, pass_fds=tuple(item.fd for item in leases),
                close_fds=True, start_new_session=True,
            )
        invoke("after_create")
        identity = process_identity(process.pid)
        if identity is None:
            # A child that exited before publication has no recoverable identity.
            # Preserve the intent and refuse rather than inventing evidence.
            raise ProcessSafetyError("child exited before identity publication; recovery required")
        state["child"] = identity
        state["phase"] = "created"
        for path in state_paths:
            atomic_json(path, state)
        invoke("after_publish")
        invoke("before_resume")
        if os.name == "nt":
            process.resume()
        invoke("after_resume")
        return OwnedChild(process, identity, state_paths, state)
    except BaseException:
        if os.name == "nt" and process is not None:
            # Failed launch containment, not normal stop or timeout handling.
            process.abort_launch()
        # Linux children retain their leases. Never kill or release their locks
        # because launch publication failed; evidence remains recovery-required.
        raise
