"""Disposable process used only by lease-handoff tests; never launches Java."""

import json
import os
import sys
import threading
import time
from pathlib import Path


def child(root, lifetime=30):
    root = Path(root)
    (root / "helper-started.json").write_text(json.dumps({"pid": os.getpid()}))
    print("READY", flush=True)
    stopped = threading.Event()

    def read_console():
        for line in sys.stdin:
            value = line.rstrip("\r\n")
            print(f"INPUT:{value}", flush=True)
            if value == "stop":
                stopped.set()
                return

    threading.Thread(target=read_console, daemon=True).start()
    deadline = time.monotonic() + lifetime
    while not stopped.wait(0.02):
        if (root / "helper-exit").exists() or time.monotonic() > deadline:
            break


def lease_holder(root, lifetime):
    repository = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(repository))
    sys.path.insert(0, str(repository / "scripts"))
    from instance_process import Lease, deployment_lease_path, root_lease_path

    root = Path(root)
    with Lease(deployment_lease_path(root / "control")) as deployment:
        with Lease(root_lease_path(root / "data")) as instance:
            deployment.set_inheritable()
            instance.set_inheritable()
            (root / "ready").write_text("ready")
            command = [sys._base_executable, "-B", str(Path(__file__).resolve()),
                       "child", str(root), lifetime]
            if os.name == "nt":
                from subprocess import run
                code = run(command, cwd=root).returncode
            else:
                os.chdir(root)
                os.execv(command[0], command)
    raise SystemExit(code)


if __name__ == "__main__":
    if sys.argv[1] == "child":
        child(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 30)
    elif sys.argv[1] == "holder":
        lease_holder(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "30")
    else:
        raise SystemExit("unknown fixture mode")
