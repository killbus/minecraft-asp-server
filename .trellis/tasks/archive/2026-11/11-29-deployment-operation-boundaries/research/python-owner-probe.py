"""Disposable research probe: actual owner identity through a Windows venv shim.

Not a production launcher or native Minecraft acceptance. Requires an existing
disposable venv; uses only a marker module, bounded helper, and private state.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


ROOT = Path(__file__).absolute().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
from instance_process import atomic_json, process_identity


def child(directory, generation):
    import entry_probe_marker
    actual = process_identity(os.getpid())
    for observed in ("stale-generation", generation):
        atomic_json(directory / "state.json", {
            "owner_generation": observed, "owner": actual,
            "prefix": sys.prefix, "executable": sys.executable,
            "marker": entry_probe_marker.VALUE,
        })
        time.sleep(0.3)
    deadline = time.monotonic() + 8
    while not (directory / "stop").exists() and time.monotonic() < deadline:
        time.sleep(0.02)


def parent(directory):
    executable = directory / "venv/Scripts/python.exe"
    (directory / "venv/Lib/site-packages/entry_probe_marker.py").write_text(
        "VALUE = 'venv-only'\n", encoding="utf-8")
    generation = str(uuid.uuid4())
    command = [str(executable), "-B", str(Path(__file__).absolute()), "child", str(directory), generation]
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    stale_rejected = False
    state = None
    deadline = time.monotonic() + 6
    try:
        while time.monotonic() < deadline and process.poll() is None:
            try:
                candidate = json.loads((directory / "state.json").read_text(encoding="utf-8"))
                if candidate["owner_generation"] != generation:
                    stale_rejected = True
                elif process_identity(candidate["owner"]["pid"]) == candidate["owner"]:
                    state = candidate
                    break
            except FileNotFoundError:
                pass
            time.sleep(0.02)
        assert state is not None, "no matching live owner"
        assert stale_rejected, "did not observe stale generation refusal"
        assert state["prefix"] == str(directory / "venv"), state
        assert state["marker"] == "venv-only", state
        result = {"launcher_pid": process.pid, "actual_owner_pid": state["owner"]["pid"],
                  "different_pid": process.pid != state["owner"]["pid"],
                  "actual_identity_verified": True, "stale_generation_rejected": stale_rejected,
                  "selected_environment_preserved": True}
        print(json.dumps(result))
        (directory / "owner-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    finally:
        (directory / "stop").touch()
        stdout, stderr = process.communicate(timeout=12)
        assert process.returncode == 0, (stdout, stderr)


if __name__ == "__main__":
    if sys.argv[1] == "child":
        child(Path(sys.argv[2]), sys.argv[3])
    else:
        parent(Path(sys.argv[1]).absolute())
