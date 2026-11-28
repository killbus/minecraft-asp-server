"""Real OS process/lock proof using isolated disposable helpers on both OSes."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import instance_process as process

HELPER = Path(__file__).parent / "fixtures" / "instance_process_helper.py"
PYTHON = sys._base_executable


def eventually(predicate, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("timed out waiting for disposable process observation")


def lease_available(path):
    try:
        with process.Lease(path):
            return True
    except process.LeaseBusy:
        return False


class InstanceProcessTests(unittest.TestCase):
    def setUp(self):
        self.temporary = self.enterContext(tempfile.TemporaryDirectory(prefix="instance-process-"))
        self.root = Path(self.temporary)
        (self.root / "data").mkdir()
        self.state = self.root / "control" / "launch.json"
        self.deployment_path = process.deployment_lease_path(self.root / "control")
        self.instance_path = process.root_lease_path(self.root / "data")

    def leases(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        return [stack.enter_context(process.Lease(path))
                for path in (self.deployment_path, self.instance_path)]

    def start_child(self, hook=None):
        return process.launch(
            [PYTHON, "-B", str(HELPER), "child", str(self.root)],
            self.root, self.leases(), self.state, hook,
        )

    def cleanup_child(self, child):
        (self.root / "helper-exit").touch()
        child.wait(8)
        child.close()

    def test_owned_stdin_real_identity_exit_and_no_forced_close(self):
        child = self.start_child()
        self.addCleanup(self.cleanup_child, child)
        self.assertEqual(b"READY\n", child.stdout.readline().replace(b"\r", b""))
        self.assertEqual(child.pid, json.loads((self.root / "helper-started.json").read_text())["pid"])
        self.assertTrue(process.alive(child.identity))
        with self.assertRaises(process.ProcessSafetyError):
            child.close()
        with self.assertRaises(process.ProcessSafetyError):
            process.ensure_previous_exited(self.state)
        with self.assertRaises(ValueError):
            child.send("one\ntwo")
        child.send("say isolated helper")
        self.assertEqual(b"INPUT:say isolated helper\n", child.stdout.readline().replace(b"\r", b""))
        child.send("stop")
        self.assertEqual(0, child.wait(8))
        self.assertFalse(process.alive(child.identity))
        process.ensure_previous_exited(self.state)
        self.assertEqual("exited", json.loads(self.state.read_text())["phase"])

    def test_lease_contention_and_release_across_processes(self):
        with process.Lease(self.instance_path):
            command = (
                "import sys; sys.path.insert(0,sys.argv[1]); "
                "from instance_process import Lease; Lease(sys.argv[2]).acquire()"
            )
            contender = subprocess.run(
                [PYTHON, "-B", "-c", command,
                 str(HELPER.parents[2] / "scripts"), str(self.instance_path)],
                capture_output=True, timeout=8,
            )
            self.assertNotEqual(0, contender.returncode)
            self.assertIn(b"LeaseBusy", contender.stderr)
        with process.Lease(self.instance_path):
            pass

    def test_canonical_aliases_share_lease(self):
        alias = self.root / "data" / ".." / "data" / ".instance-control" / "lease.lock"
        with process.Lease(self.instance_path):
            with self.assertRaises(process.LeaseBusy):
                process.Lease(alias).acquire()

    def test_pid_reuse_does_not_identify_a_live_unrelated_process(self):
        current = process.process_identity(os.getpid())
        stale = dict(current, created=current["created"] + "-old")
        self.assertFalse(process.alive(stale))
        self.assertTrue(process.alive(current))
        with patch.object(process, "process_identity", side_effect=process.ProcessSafetyError("denied")):
            with self.assertRaises(process.ProcessSafetyError):
                process.alive(current)

    def test_missing_invalid_and_incomplete_intents_fail_closed(self):
        process.ensure_previous_exited(self.state)
        self.state.parent.mkdir()
        for content in ("{", '{}', '{"schema_version":1,"schema_version":1}'):
            self.state.write_text(content)
            with self.assertRaises(process.ProcessSafetyError):
                process.ensure_previous_exited(self.state)
        self.state.unlink()
        with self.assertRaisesRegex(RuntimeError, "injected"):
            self.start_child(lambda stage: (_ for _ in ()).throw(RuntimeError("injected"))
                             if stage == "after_intent" else None)
        with self.assertRaisesRegex(process.ProcessSafetyError, "incomplete"):
            process.ensure_previous_exited(self.state)
        self.assertFalse((self.root / "helper-started.json").exists())

    def test_launch_refuses_missing_or_duplicate_leases(self):
        with self.assertRaises(process.ProcessSafetyError):
            process.launch([sys.executable], self.root, [], self.state)
        with process.Lease(self.instance_path) as instance:
            with self.assertRaises(process.ProcessSafetyError):
                process.launch([sys.executable], self.root, [instance, instance], self.state)
        self.assertFalse(self.state.exists())

    def test_deployment_and_instance_evidence_publish_before_resume(self):
        secondary = self.root / "data" / ".instance-control" / "launch.json"

        def inspect(stage):
            if stage in ("after_intent", "after_publish"):
                documents = [json.loads(path.read_text()) for path in (self.state, secondary)]
                self.assertEqual(documents[0], documents[1])
                self.assertEqual("intent" if stage == "after_intent" else "created", documents[0]["phase"])

        child = process.launch(
            [PYTHON, "-B", str(HELPER), "child", str(self.root)],
            self.root, self.leases(), self.state, inspect, evidence_paths=[secondary],
        )
        self.addCleanup(self.cleanup_child, child)
        child.send("stop")
        child.wait(8)
        self.assertEqual("exited", json.loads(secondary.read_text())["phase"])

    def test_held_locks_do_not_authorize_overwriting_live_evidence(self):
        child = self.start_child()
        self.addCleanup(self.cleanup_child, child)
        eventually(lambda: (self.root / "helper-started.json").exists())
        other = self.root / "other"
        other.mkdir()
        with process.Lease(other / "one") as first, process.Lease(other / "two") as second:
            with self.assertRaisesRegex(process.ProcessSafetyError, "previous child"):
                process.launch([sys.executable], other, [first, second], self.state)

    def test_owner_termination_at_every_launch_boundary(self):
        stages = ("before_intent", "after_intent", "after_create", "after_publish", "before_resume", "after_resume")
        for stage in stages:
            with self.subTest(stage=stage), tempfile.TemporaryDirectory(prefix="instance-crash-") as temporary:
                root = Path(temporary)
                (root / "data").mkdir()
                log = (root / "owner.log").open("wb")
                owner = subprocess.Popen(
                    [PYTHON, "-B", str(HELPER), "owner", str(root), stage],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                identity = None
                try:
                    eventually(lambda: (root / "boundary").exists())
                    observed = root / "observed-child.json"
                    if observed.exists():
                        identity = json.loads(observed.read_text())
                        self.assertTrue(process.alive(identity))
                    owner.kill()  # fixture controller only; simulates unavoidable loss
                    owner.wait(8)
                    state = root / "control" / "launch.json"
                    deployment = process.deployment_lease_path(root / "control")
                    instance = process.root_lease_path(root / "data")
                    if os.name != "nt" and identity:
                        for lease in (deployment, instance):
                            with self.assertRaises(process.LeaseBusy):
                                process.Lease(lease).acquire()
                        self.assertTrue(process.alive(identity))
                    if identity:
                        if os.name == "nt":
                            # Even when LockFileEx releases first, persisted
                            # child evidence must refuse until Job exit finishes.
                            try:
                                process.ensure_previous_exited(state)
                            except process.ProcessSafetyError:
                                pass
                            else:
                                # Job termination may finish between our two
                                # observations; permission is valid only at exit.
                                self.assertFalse(process.alive(identity))
                        else:
                            with self.assertRaises(process.ProcessSafetyError):
                                process.ensure_previous_exited(state)
                        (root / "helper-exit").touch()
                        eventually(lambda: not process.alive(identity))
                    for lease in (deployment, instance):
                        # A Linux helper may have an exiting daemon thread:
                        # /proc leader exit precedes the final shared-file-table
                        # release. The OS lease remains authoritative throughout.
                        eventually(lambda: lease_available(lease))
                        with process.Lease(lease):
                            pass
                    if stage in ("after_intent", "after_create"):
                        with self.assertRaisesRegex(process.ProcessSafetyError, "incomplete"):
                            process.ensure_previous_exited(state)
                    else:
                        process.ensure_previous_exited(state)
                finally:
                    (root / "helper-exit").touch()
                    if owner.poll() is None:
                        owner.kill()
                        owner.wait(8)
                    if identity:
                        eventually(lambda: not process.alive(identity))
                    log.close()

    @unittest.skipUnless(os.name == "nt", "Windows atomic Job proof")
    def test_windows_suspension_atomic_job_and_no_assign_fallback(self):
        import ctypes as C
        from ctypes import wintypes as W
        import instance_process_windows as windows

        native = windows.SuspendedProcess()
        try:
            native.create([PYTHON, "-B", str(HELPER), "child", str(self.root)], self.root)
            self.assertFalse((self.root / "helper-started.json").exists())
            member = W.BOOL()
            query = windows._api("IsProcessInJob", W.BOOL, W.HANDLE, W.HANDLE, C.POINTER(W.BOOL))
            self.assertTrue(query(native.info.hProcess, native.job, C.byref(member)))
            self.assertTrue(member.value)
            native.resume()
            eventually(lambda: (self.root / "helper-started.json").exists())
            identity = process.process_identity(native.pid)
            native.abort_launch()
            eventually(lambda: not process.alive(identity))
        finally:
            native.abort_launch()
        with patch.object(windows, "UpdateProcThreadAttribute", return_value=False):
            with self.assertRaises(OSError):
                windows.SuspendedProcess()


if __name__ == "__main__":
    unittest.main()
