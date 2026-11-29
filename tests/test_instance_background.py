"""Production daemon/CLI/IPC integration with isolated non-Java workloads.

The production scripts are copied byte-for-byte into a temporary deployment.
A fixture-only Python sitecustomize replaces compatibility policy and supplies
a disposable child. Background spawning, leases, durable state, authentication,
CLI parsing, readiness waiting and shutdown use the production implementation.
There is no test bypass in production code and no installed server is accessed.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import textwrap
import time
import unittest
import venv

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from instance_process import alive, process_identity
from tests import scratch


REPOSITORY = Path(__file__).resolve().parents[1]
PYTHON = sys._base_executable

BOOTSTRAP = r'''
import json
import os
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
import uuid

root = Path(os.environ["INSTANCE_BACKGROUND_FIXTURE_ROOT"])
sys.path.insert(0, str(root / "scripts"))
import instance_context
import instance_lifecycle
from instance_lifecycle import Prepared, RuntimeFailure
from instance_process import alive, atomic_json, launch, process_identity
from verify_runtime import VerificationError
from backup_policy import decode_backup_policy


class Deployment:
    def __init__(self):
        self.repository = root
        self.control_dir = root / "control"
        self.catalog_path = root / "catalog.json"
        self.default_instance = "a"
        self.deployment_id = "90364093-9ae5-4f52-99cd-acf656f347b4"
        self.backup_policy = decode_backup_policy({"targets": ["backups"], "keep": 5,
            "require_all": False, "cold_start": {"enabled": False, "min_interval_minutes": 60}})
        self.backup_bases = (root / "backups",)
        self.timeouts = SimpleNamespace(announce=0, stop=5, ready=2)
        self.instances = {"a": self.select("a")}

    def select(self, instance=None, world=None, for_start=True):
        if instance not in (None, "a"):
            raise VerificationError("unknown fixture instance")
        return SimpleNamespace(
            repository=root, deployment_id=self.deployment_id, instance_id="a",
            data_dir=root / "data", control_dir=self.control_dir,
            catalog_path=self.catalog_path, timeouts=self.timeouts, managed=True,
            world=world or "world", minecraft_version="fixture-only",
            backup_policy=self.backup_policy, backup_bases=self.backup_bases,
        )


def preflight(context, owned=None, check_endpoints=False):
    return Prepared(
        context,
        (sys._base_executable, "-B", str(root / "fixture_child.py"), str(root)),
        str(uuid.uuid4()), "fixture-critical", None, None,
    )


class Readiness:
    def __init__(self, child):
        self.child = child
        self.started = threading.Event()

    def feed(self, line):
        if line == "READY":
            self.started.set()

    def ready(self):
        return self.started.is_set() and alive(self.child.identity)


class Services:
    def cold_backup_enabled(self, context):
        return context.backup_policy.cold_enabled

    def prepare(self, deployment, instance, world, owned=None):
        return preflight(deployment.select(instance, world), owned)

    def revalidate(self, prepared, owned=None):
        pass

    def endpoints_free(self, context):
        pass

    def bind(self, context):
        pass

    def snapshot(self, prepared, lease, required=False, cold=False):
        return []

    def spawn(self, prepared, leases):
        if (root / "fail-spawn").exists():
            raise RuntimeFailure("injected background spawn failure")
        return launch(
            prepared.argv, prepared.context.data_dir, leases,
            root / "control/launch.json",
            evidence_paths=(root / "data/.instance-control/launch.json",),
            generation=prepared.generation,
        )

    def readiness(self, context, child):
        return Readiness(child)


instance_context.load_deployment = lambda *args, **kwargs: Deployment()
instance_context.load_control_reference = lambda *args, **kwargs: Deployment()
instance_lifecycle.Services = Services
instance_lifecycle.preflight = preflight

# Publish a fixture-only stale identity during the real daemon bootstrap.
# The PID matches the just-created process but creation identity must not.
if "_owner" in sys.argv and os.environ.get("REQUIRE_VENV_MARKER"):
    import asp_venv_marker
    (root / "owner-environment.json").write_text(json.dumps({
        "executable": sys.executable, "prefix": sys.prefix, "pid": os.getpid(),
        "launcher": process_identity(os.getppid()),
        "marker": asp_venv_marker.VALUE, "generation": sys.argv[sys.argv.index("--owner-generation") + 1],
    }))

if "_owner" in sys.argv and (root / "stale-generation").exists():
    atomic_json(root / "control/state.json", {
        "owner": process_identity(os.getpid()), "owner_generation": str(uuid.uuid4()),
        "deployment_id": Deployment().deployment_id, "phase": "RUNNING", "instance": "a", "world": "world",
        "child": None, "last_failure": None,
    })
    time.sleep(0.8)

if "_owner" in sys.argv and (root / "stale-owner").exists():
    stale = dict(process_identity(os.getpid()))
    stale["created"] += "-earlier-generation"
    atomic_json(root / "control/state.json", {
        "owner": stale, "deployment_id": Deployment().deployment_id, "phase": "RUNNING", "instance": "a", "world": "world",
        "child": None, "last_failure": None,
    })
    time.sleep(0.8)
'''

CHILD = r'''
import json
import os
from pathlib import Path
import sys
import threading
import time

root = Path(sys.argv[1])
with (root / "child-launches.jsonl").open("a", encoding="utf-8") as stream:
    stream.write(json.dumps({"pid": os.getpid()}) + "\n")
    stream.flush()
stopped = threading.Event()

def console():
    for line in sys.stdin:
        value = line.rstrip("\r\n")
        with (root / "child-console.txt").open("a", encoding="utf-8") as stream:
            stream.write(value + "\n")
        if value == "stop":
            stopped.set()
            return

threading.Thread(target=console, daemon=True).start()
if not (root / "fail-readiness").exists():
    print("READY", flush=True)
deadline = time.monotonic() + int(os.environ.get("INSTANCE_FIXTURE_LIFETIME", "60"))
while not stopped.wait(0.02):
    if (root / "helper-exit").exists() or time.monotonic() > deadline:
        break
'''


def wait_until(predicate, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.03)
    raise AssertionError("timed out waiting for isolated background lifecycle")


class InstanceBackgroundTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.strict_directory("instance-background-"))
        shutil.copytree(REPOSITORY / "scripts", self.root / "scripts",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (self.root / "data").mkdir()
        (self.root / "unrelated-cwd").mkdir()
        bootstrap = self.root / "bootstrap"
        bootstrap.mkdir()
        (bootstrap / "sitecustomize.py").write_text(textwrap.dedent(BOOTSTRAP), encoding="utf-8")
        (self.root / "fixture_child.py").write_text(textwrap.dedent(CHILD), encoding="utf-8")
        self.environment = dict(os.environ, INSTANCE_BACKGROUND_FIXTURE_ROOT=str(self.root),
                                PYTHONPATH=str(bootstrap))
        self.controller = self.root / "scripts/serverctl.py"
        self.addCleanup(self.stop_fixture)

    def command(self, *arguments):
        return [getattr(self, "python", PYTHON), "-B", str(self.controller), *arguments]

    def cli(self, *arguments):
        result = subprocess.run(self.command(*arguments), env=self.environment,
                                cwd=self.root / "unrelated-cwd", capture_output=True,
                                text=True, encoding="utf-8", timeout=75,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        self.assertNotIn("Traceback", result.stderr, result.stderr)
        document = json.loads(result.stdout) if result.stdout.strip() else None
        return result, document

    def state(self):
        path = self.root / "control/state.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def launches(self):
        path = self.root / "child-launches.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def stop_fixture(self):
        state = self.state()
        if state is None:
            return
        if alive(state["owner"]):
            # Request graceful shutdown through production IPC before using the
            # fixture's independent exit marker to clean up an assertion failure.
            try:
                self.cli("stop")
            finally:
                (self.root / "helper-exit").touch()
        wait_until(lambda: not alive(state["owner"]), timeout=12)
        if state["child"] is not None:
            wait_until(lambda: not alive(state["child"]), timeout=12)
        observation = self.root / "owner-environment.json"
        if os.name == "nt" and observation.exists():
            launcher = json.loads(observation.read_text())["launcher"]
            if launcher is not None:
                wait_until(lambda: not alive(launcher), timeout=12)

    def test_start_returns_detached_ready_owner_status_stop_and_stale_status(self):
        result, started = self.cli("start", "a", "--world=alternate")
        self.assertEqual(0, result.returncode, (result.stdout, result.stderr))
        self.assertEqual("RUNNING", started["status"]["phase"])
        owner, child = started["status"]["owner"], started["status"]["child"]
        self.assertNotEqual(owner["pid"], child["pid"])
        self.assertNotEqual(os.getpid(), owner["pid"])
        self.assertTrue(alive(owner))
        self.assertTrue(alive(child))
        self.assertEqual([{"pid": child["pid"]}], self.launches())

        result, current = self.cli("status")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(owner, current["status"]["owner"])
        self.assertEqual(child, current["status"]["child"])
        self.assertEqual("alternate", current["status"]["world"])

        duplicate, _ = self.cli("start", "a")
        self.assertNotEqual(0, duplicate.returncode)
        self.assertEqual(1, len(self.launches()))
        self.assertTrue(alive(owner))
        self.assertTrue(alive(child))

        result, stopped = self.cli("stop")
        self.assertEqual(0, result.returncode, (result.stdout, result.stderr))
        self.assertEqual("STOPPED", stopped["status"]["phase"])
        wait_until(lambda: not alive(owner))
        self.assertFalse(alive(child))
        self.assertEqual(["save-all flush", "stop"],
                         (self.root / "child-console.txt").read_text().splitlines())
        self.assertEqual("exited", json.loads((self.root / "control/launch.json").read_text())["phase"])

        result, final = self.cli("status")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("STOPPED", final["status"]["phase"])

    def test_two_background_clients_launch_only_one_child(self):
        # The losing request may legitimately consume ready+60 seconds while
        # waiting for its own generation. Keep the disposable winner alive
        # until both request clients finish and explicit fixture stop occurs.
        self.environment["INSTANCE_FIXTURE_LIFETIME"] = "180"
        clients = [subprocess.Popen(self.command("start", "a"), env=self.environment,
                                    cwd=self.root / "unrelated-cwd", stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                   for _ in range(2)]
        try:
            outputs = [client.communicate(timeout=75) for client in clients]
            self.assertEqual(1, sum(client.returncode == 0 for client in clients), outputs)
            self.assertEqual(1, len(self.launches()))
            state = self.state()
            self.assertEqual("RUNNING", state["phase"])
            self.assertTrue(alive(state["owner"]))
            self.assertTrue(alive(state["child"]))
        finally:
            for client in clients:
                if client.poll() is None:
                    client.kill()  # only the disposable request client, never a server
                    client.wait(8)
                if client.stdout:
                    client.stdout.close()
                if client.stderr:
                    client.stderr.close()

    def test_background_wait_rejects_same_pid_with_stale_creation_identity(self):
        (self.root / "stale-owner").touch()
        result, response = self.cli("start", "a")
        self.assertEqual(0, result.returncode, (result.stdout, result.stderr))
        owner = response["status"]["owner"]
        self.assertEqual(process_identity(owner["pid"]), owner)
        self.assertIsNotNone(response["status"]["child"])
        self.assertEqual(1, len(self.launches()))

    def test_real_venv_preserves_marker_and_rejects_stale_generation(self):
        environment = self.root / "venv marker environment"
        venv.EnvBuilder(with_pip=False, symlinks=os.name != "nt").create(environment)
        self.python = str(environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
        site = subprocess.check_output([self.python, "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                                       text=True).strip()
        (Path(site) / "asp_venv_marker.py").write_text("VALUE = 'venv-only-observation'\n")
        self.environment["REQUIRE_VENV_MARKER"] = "1"
        (self.root / "stale-generation").touch()
        result, response = self.cli("start", "a")
        self.assertEqual(0, result.returncode, (result.stdout, result.stderr, self.state(),
                         (self.root / "control/owner.log").read_text(encoding="utf-8")))
        state = response["status"]
        observed = json.loads((self.root / "owner-environment.json").read_text())
        self.assertEqual(self.python, observed["executable"])
        self.assertEqual(str(environment), observed["prefix"])
        self.assertEqual("venv-only-observation", observed["marker"])
        self.assertEqual(observed["generation"], state["owner_generation"])
        self.assertEqual(observed["pid"], state["owner"]["pid"])
        self.assertEqual(process_identity(observed["pid"]), state["owner"])
        self.assertIsNotNone(state["child"])
        # This venv intentionally has no PyYAML; narrow control remains usable.
        result, current = self.cli("status")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(state["owner"], current["status"]["owner"])
        result, stopped = self.cli("stop")
        self.assertEqual(0, result.returncode, result.stderr)
        wait_until(lambda: not alive(state["owner"]))
        self.assertFalse(alive(state["child"]))
        if os.name == "nt" and observed["launcher"] is not None:
            wait_until(lambda: not alive(observed["launcher"]), timeout=12)

    def test_background_spawn_failure_never_reports_ready(self):
        (self.root / "fail-spawn").touch()
        result, response = self.cli("start", "a")
        self.assertEqual(1, result.returncode, (result.stdout, result.stderr))
        self.assertEqual(1, response["code"])
        self.assertEqual([], self.launches())
        state = self.state()
        wait_until(lambda: not alive(state["owner"]))
        self.assertIsNone(state["child"])
        self.assertIn("injected background spawn failure", (self.root / "control/owner.log").read_text())

    def test_background_readiness_failure_stops_real_child_then_owner(self):
        (self.root / "fail-readiness").touch()
        result, response = self.cli("start", "a")
        self.assertEqual(1, result.returncode, (result.stdout, result.stderr))
        self.assertEqual(1, response["code"])
        self.assertEqual(1, len(self.launches()))
        state = self.state()
        wait_until(lambda: not alive(state["owner"]))
        evidence = json.loads((self.root / "control/launch.json").read_text())
        self.assertEqual("exited", evidence["phase"])
        self.assertFalse(alive(evidence["child"]))
        self.assertEqual(["save-all flush", "stop"],
                         (self.root / "child-console.txt").read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
