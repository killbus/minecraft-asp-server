#!/usr/bin/env python3
"""Select one isolated Paper instance; Velocity remains deferred."""

import argparse
import codecs
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import uuid

from instance_context import load_deployment, load_control_reference, read_json
from backup_policy import policy_document, policy_fingerprint, reject_backup_environment
from instance_lifecycle import ControlServer, Owner, preflight, request
from instance_private import private_directory
from instance_process import LeaseBusy, ProcessSafetyError, alive, ensure_previous_exited
from verify_runtime import VerificationError


REPOSITORY = Path(__file__).resolve().parents[1]


def _console(owner):
    """Poll raw stdin so an IPC stop never leaves a daemon holding its buffer."""
    fd = sys.stdin.fileno()
    decoder = codecs.getincrementaldecoder(sys.stdin.encoding or "utf-8")(errors="replace")
    buffered = ""
    generation = None
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        import msvcrt
        native = ctypes.WinDLL("kernel32", use_last_error=True)
        native.PeekNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                        ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        handle = msvcrt.get_osfhandle(fd)
    while not owner.finished.is_set():
        if os.name == "nt" and sys.stdin.isatty():
            if not msvcrt.kbhit():
                owner.finished.wait(0.05)
                continue
            text = msvcrt.getwch()
            if text in ("\x00", "\xe0"):
                msvcrt.getwch()
                continue
            if text == "\x03":
                owner.execute("stop")
                continue
            if text == "\x08":
                buffered = buffered[:-1]
                continue
            msvcrt.putwch(text)
            text = "\n" if text == "\r" else text
        else:
            if os.name == "nt":
                available = wintypes.DWORD()
                if not native.PeekNamedPipe(handle, None, 0, None, ctypes.byref(available), None):
                    if ctypes.get_last_error() in (109, 232):
                        return
                    # Redirected disk files are finite and safe for a raw read.
                    if not os.isatty(fd) and ctypes.get_last_error() != 1:
                        return
                elif not available.value:
                    owner.finished.wait(0.05)
                    continue
            else:
                import select
                if not select.select([fd], [], [], 0.1)[0]:
                    continue
            payload = os.read(fd, 4096)
            if not payload:
                return
            text = decoder.decode(payload)
        if not buffered:
            generation = (owner.prepared.generation if owner.prepared is not None
                          and owner.phase in ("RUNNING", "SWITCH_FAILED_RECOVERED") else None)
        buffered += text
        while "\n" in buffered:
            line, buffered = buffered.split("\n", 1)
            if not owner.console(line.rstrip("\r"), generation):
                print("WARN: console command refused during lifecycle transition.", file=sys.stderr, flush=True)


def run_owner(deployment, instance=None, world=None, foreground=True, owner_generation=None):
    owner = Owner(deployment, foreground=foreground, owner_generation=owner_generation).acquire()
    server = ControlServer(owner)
    serving = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    serving.start()
    stop_requested = threading.Event()
    windows_handler = None
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        handler_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

        @handler_type
        def on_console_close(event):
            if event not in (0, 1, 2, 5, 6):
                return False
            stop_requested.set()
            # The OS grants only a bounded close-handler grace period. Try the
            # normal stop; unavoidable termination then invokes Job containment.
            if event in (2, 5, 6):
                owner.finished.wait(4)
            return True

        windows_handler = on_console_close
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.SetConsoleCtrlHandler.argtypes = [handler_type, wintypes.BOOL]
        if not kernel.SetConsoleCtrlHandler(windows_handler, True):
            raise ProcessSafetyError("cannot register normal Windows console shutdown handler")
    old_handlers = {}
    shutdown_signals = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGHUP"):
        shutdown_signals.append(signal.SIGHUP)
    for name in shutdown_signals:
        old_handlers[name] = signal.signal(name, lambda *_: stop_requested.set())
    try:
        result = owner.execute("run", instance, world)
        if result["code"]:
            print(f"ERROR: {result['message']}", file=sys.stderr, flush=True)
        if foreground and not owner.finished.is_set():
            threading.Thread(target=_console, args=(owner,), daemon=True).start()
        while not owner.finished.wait(0.1):
            if stop_requested.is_set():
                stop_requested.clear()
                stopped = owner.execute("stop")
                if stopped["code"]:
                    print(f"ERROR: {stopped['message']}", file=sys.stderr, flush=True)
            owner.monitor()
        return owner.exit_code
    finally:
        # A normal return requires proven child exit. Unexpected crashes retain
        # Linux leases / invoke Windows Job containment and durable recovery.
        server.shutdown()
        server.server_close()
        for name, handler in old_handlers.items():
            signal.signal(name, handler)
        if windows_handler is not None:
            kernel.SetConsoleCtrlHandler(windows_handler, False)
        owner.close()


def background_start(deployment, instance, world):
    # Read-only refusal before spawning a second controller; the new owner
    # repeats all checks while holding the authoritative OS deployment lease.
    context = deployment.select(instance, world)
    preflight(context)
    ensure_previous_exited(deployment.control_dir / "launch.json")
    private_directory(deployment.control_dir)
    generation = str(uuid.uuid4())
    command = [sys.executable, "-B", str(Path(__file__).resolve()), "_owner",
               "--owner-generation", generation]
    if instance is not None:
        command.append(instance)
    if world is not None:
        command.append(f"--world={world}")
    with (deployment.control_dir / "owner.log").open("ab") as log:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                 creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                 start_new_session=os.name != "nt", close_fds=True)
    deadline = time.monotonic() + deployment.timeouts.ready + 60
    matched_owner = None
    while time.monotonic() < deadline:
        try:
            state = read_json(deployment.control_dir / "state.json")
            if (state.get("deployment_id") == deployment.deployment_id and
                    state.get("owner_generation") == generation and alive(state["owner"])):
                matched_owner = state["owner"]
                result = request(deployment, "status", deadline=deadline)
                status = result.get("status", {})
                if (status.get("owner") == matched_owner and status.get("owner_generation") == generation
                        and status.get("deployment_id") == deployment.deployment_id and alive(matched_owner)):
                    if result.get("code") == 0 and status.get("phase") == "RUNNING":
                        return {"code": 0, "message": "ready", "status": status}
                    if status.get("phase") in ("FAILED", "RECOVERY_REQUIRED", "BACKUP_FAILED"):
                        return {"code": 1, "message": status.get("last_failure") or status["phase"], "status": status}
        except (OSError, VerificationError, ProcessSafetyError, ValueError, KeyError, TypeError, AttributeError):
            pass
        # Windows venv launchers can have a different PID and exit before their
        # Python owner. Published actual identity takes precedence over poll().
        if matched_owner is not None and not alive(matched_owner):
            return {"code": 1,
                    "message": "owner readiness unconfirmed; inspect status and owner.log before retrying"}
        child.poll()  # Reap a finished redirector without treating it as the owner.
        time.sleep(min(0.1, max(0, deadline - time.monotonic())))
    return {"code": 1, "message": "owner readiness wait expired; inspect status before retrying"}


def _status(deployment):
    # ControlReference intentionally has no policy/settings. Reuse the same
    # process-evidence gate as backup dispatch so missing state cannot conceal
    # a live IPC owner, and a dead owner cannot conceal a surviving child.
    from backup_instance import _live_owner
    if _live_owner(deployment):
        return request(deployment, "status")
    path = deployment.control_dir / "state.json"
    if not path.exists():
        ensure_previous_exited(deployment.control_dir / "launch.json")
        return {"code": 0, "status": {"phase": "STOPPED", "instance": None, "child": None}}
    state = read_json(path)
    if not isinstance(state, dict) or state.get("deployment_id") != deployment.deployment_id:
        raise ProcessSafetyError("owner status belongs to a different deployment or has invalid identity")
    if alive(state["owner"]):
        return request(deployment, "status")
    try:
        ensure_previous_exited(deployment.control_dir / "launch.json")
        phase = "STOPPED"
    except ProcessSafetyError:
        phase = "RECOVERY_REQUIRED"
    return {"code": 0, "status": dict(state, phase=phase, last_failure="previous owner exited")}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VerificationError(message)


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("list", "status", "stop"):
        commands.add_parser(action)
    for action in ("run", "start", "switch", "backup", "adopt", "_owner"):
        command = commands.add_parser(action)
        command.add_argument("instance", nargs=None if action in ("switch", "backup", "adopt") else "?")
        if action not in ("backup", "adopt"):
            command.add_argument("--world")
        command.add_argument("--check", dest="command_check", action="store_true")
        if action == "_owner":
            command.add_argument("--owner-generation", type=lambda value: str(uuid.UUID(value)), required=True,
                                 help=argparse.SUPPRESS)
    try:
        args = parser.parse_args(argv)
        deployment = (load_control_reference(REPOSITORY) if args.action in ("status", "stop")
                      else load_deployment(REPOSITORY))
        if args.action not in ("list", "status", "stop"):
            reject_backup_environment()
        instance, world = getattr(args, "instance", None), getattr(args, "world", None)
        if args.check or getattr(args, "command_check", False):
            if args.action not in ("run", "start", "switch"):
                raise VerificationError("--check supports run/start/switch only")
            context = deployment.select(instance, world)
            prepared = preflight(context)
            observation = json.loads(dict(prepared.provenance.files)["admission-observation.json"])
            result = {"code": 0, "message": "preflight passed", "instance": context.instance_id,
                      "admission_status": observation["status"], "admission_reasons": observation["reasons"]}
        elif args.action == "list":
            result = {"code": 0, "default_instance": deployment.default_instance,
                      "backup": policy_document(deployment.backup_policy),
                      "backup_resolved_targets": [str(path) for path in deployment.backup_bases],
                      "backup_policy_fingerprint": policy_fingerprint(deployment.backup_policy, deployment.backup_bases),
                      "instances": [{"id": name, "directory": str(context.data_dir),
                                     "version": context.minecraft_version, "managed": context.managed}
                                    for name, context in deployment.instances.items()]}
        elif args.action == "status":
            result = _status(deployment)
        elif args.action in ("run", "_owner"):
            return run_owner(deployment, instance, world, foreground=args.action == "run",
                             owner_generation=getattr(args, "owner_generation", None))
        elif args.action == "start":
            result = background_start(deployment, instance, world)
        elif args.action == "adopt":
            from instance_guard import adopt_context
            context = deployment.select(instance, for_start=False)
            adopt_context(context)
            result = {"code": 0, "message": "offline instance identity adopted", "instance": context.instance_id}
        elif args.action == "backup":
            from backup_instance import dispatch_backup
            result = dispatch_backup(deployment.select(instance, for_start=False))
        else:
            result = request(deployment, args.action, instance, world)
        print(json.dumps(result, ensure_ascii=False))
        return result["code"]
    except LeaseBusy as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3
    except (VerificationError, ProcessSafetyError, OSError, ValueError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
