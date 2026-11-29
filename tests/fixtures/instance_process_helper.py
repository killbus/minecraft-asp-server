"""Disposable process used only by ownership tests; never launches Java."""

import json
import os
from pathlib import Path
import sys
import threading
import time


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
        # EOF simulates a game that remains alive after its owner disappears.

    threading.Thread(target=read_console, daemon=True).start()
    deadline = time.monotonic() + lifetime
    while not stopped.wait(0.02):
        if (root / "helper-exit").exists() or time.monotonic() > deadline:
            break


def owner(root, stage):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import instance_process as process

    root = Path(root)
    # This observer is fixture-only. It records the actual OS identity even in
    # the intentionally unpublished-identity fault window.
    if os.name == "nt":
        import instance_process_windows as windows

        original = windows.SuspendedProcess.create

        def observed_create(self, *args):
            original(self, *args)
            process.atomic_json(root / "observed-child.json", process.process_identity(self.pid))

        windows.SuspendedProcess.create = observed_create
    else:
        original = process.subprocess.Popen

        def observed_create(*args, **kwargs):
            result = original(*args, **kwargs)
            process.atomic_json(root / "observed-child.json", process.process_identity(result.pid))
            return result

        process.subprocess.Popen = observed_create

    def checkpoint(current):
        if current == stage:
            (root / "boundary").write_text(current)
            while not (root / "release-boundary").exists():
                time.sleep(0.02)

    with process.Lease(process.deployment_lease_path(root / "control")) as deployment:
        with process.Lease(process.root_lease_path(root / "data")) as instance:
            owned = process.launch(
                [sys._base_executable, "-B", str(Path(__file__).resolve()), "child", str(root)],
                root, [deployment, instance], root / "control" / "launch.json", checkpoint,
            )
            (root / "owner-ready").write_text("ready")
            owned.wait(35)
            owned.close()


def lifecycle_owner(root):
    repository = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(repository))
    sys.path.insert(0, str(repository / "scripts"))
    from tests.test_instance_lifecycle import FakeDeployment, HelperServices
    from instance_lifecycle import Owner
    import serverctl

    deployment = FakeDeployment(Path(root))
    services = HelperServices()
    serverctl.Owner = lambda declared, foreground=False, owner_generation=None: Owner(
        declared, services, foreground, owner_generation=owner_generation)
    raise SystemExit(serverctl.run_owner(deployment, "a", foreground=True))


if __name__ == "__main__":
    if sys.argv[1] == "child":
        child(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 30)
    elif sys.argv[1] == "owner":
        owner(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "lifecycle":
        lifecycle_owner(sys.argv[2])
    else:
        raise SystemExit("unknown fixture mode")
