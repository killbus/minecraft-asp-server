"""Real OS process/lock proof using isolated disposable helpers on both OSes."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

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


class InstanceProcessTests(unittest.TestCase):
    def setUp(self):
        self.temporary = self.enterContext(tempfile.TemporaryDirectory(prefix="instance-process-"))
        self.root = Path(self.temporary)
        (self.root / "data").mkdir()
        self.deployment_path = process.deployment_lease_path(self.root / "control")
        self.instance_path = process.root_lease_path(self.root / "data")

    def test_disposable_handoff_blocks_and_then_releases(self):
        (self.root / "control").mkdir()
        holder = subprocess.Popen(
            [PYTHON, "-B", str(HELPER), "holder", str(self.root), "1"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            eventually(lambda: (self.root / "ready").exists())
            eventually(lambda: (self.root / "helper-started.json").exists())
            for lease in (self.deployment_path, self.instance_path):
                with self.assertRaises(process.LeaseBusy):
                    process.Lease(lease).acquire()
            (self.root / "helper-exit").touch()
            self.assertEqual(0, holder.wait(8))
            for lease in (self.deployment_path, self.instance_path):
                with process.Lease(lease):
                    pass
        finally:
            (self.root / "helper-exit").touch()
            if holder.poll() is None:
                holder.kill()
                holder.wait(8)
            holder.stdout.close()
            holder.stderr.close()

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

    @unittest.skipUnless(os.name == "nt", "Windows adapter imports msvcrt")
    def test_windows_only_exports_lock_and_durable_replace(self):
        import instance_process_windows as windows

        self.assertEqual({"lock", "durable_replace"}, {
            name for name, value in vars(windows).items()
            if callable(value) and not name.startswith("_") and not isinstance(value, type)
            and getattr(value, "__module__", "") == "instance_process_windows"
        })
