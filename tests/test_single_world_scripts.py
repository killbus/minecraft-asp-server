"""Current backup wrappers preserve literal arguments and require migration."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from tests import scratch
from tests.test_instance_context import declare
from tests.test_instance_entrypoints import RECORDER, SHELL

ROOT = Path(__file__).resolve().parents[1]


class SingleWorldScriptsTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("backup-wrappers-"))
        self.scripts = self.root / "scripts"
        shutil.copytree(ROOT / "scripts", self.scripts, ignore=shutil.ignore_patterns("__pycache__"))
        self.log = self.root / "calls.jsonl"
        self.environment = dict(os.environ, CONTROL_LOG=str(self.log), ASP_PYTHON=sys.executable)
        shutil.copyfile(ROOT / "requirements.txt", self.root / "requirements.txt")
        for name in ("KEEP", "BACKUP_REQUIRE_ALL", "BACKUP_MIN_INTERVAL", "ASP_SKIP_BACKUP",
                     "ALLOW_ONLINE", "SETTINGS_DIR", "BACKUP_ROOT", "BACKUP_TARGETS"):
            self.environment.pop(name, None)

    def command(self, name, *arguments):
        script = self.scripts / name
        if name.endswith(".sh"):
            if SHELL is None:
                self.skipTest("bash unavailable")
            command = [SHELL, script.as_posix(), *arguments]
        else:
            if os.name != "nt":
                self.skipTest("CMD is Windows only")
            invocation = " ".join(f'"{argument}"' for argument in (str(script), *arguments))
            command = f'"{os.environ.get("COMSPEC", "cmd.exe")}" /d /s /c "{invocation}"'
        return subprocess.run(command, cwd=self.root.parent, env=self.environment,
                              input="\n", capture_output=True, text=True, timeout=30, check=False)

    def test_bash_forwards_selection_literal_path_and_exit_to_shared_gateway(self):
        (self.scripts / "backup_instance.py").write_text(RECORDER)
        self.environment["CONTROL_EXIT"] = "17"
        for args in (("--instance", "legacy"), (str(self.root / "server with spaces"),), ()):
            with self.subTest(args=args):
                self.log.unlink(missing_ok=True)
                result = self.command("backup.sh", *args)
                self.assertEqual(17, result.returncode, result.stderr)
                self.assertEqual(["backup_instance.py", *args, "--path-format", "sh"], json.loads(self.log.read_text()))

    @unittest.skipUnless(os.name == "nt", "CMD is Windows only")
    def test_cmd_and_debug_use_same_gateway(self):
        (self.scripts / "backup_instance.py").write_text(RECORDER)
        self.environment["CONTROL_EXIT"] = "19"
        for name in ("backup.cmd", "backup-debug.cmd"):
            self.log.unlink(missing_ok=True)
            result = self.command(name, "--instance", "legacy")
            self.assertEqual(19, result.returncode, result.stdout + result.stderr)
            self.assertEqual(["backup_instance.py", "--instance", "legacy", "--path-format", "cmd"],
                             json.loads(self.log.read_text()))

    def test_missing_and_v1_catalog_refuse_before_any_backup_or_identity_write(self):
        server = self.root / "server"
        server.mkdir()
        (server / "keep").write_bytes(b"instance data")
        for version in (None, 1):
            if version is not None:
                catalog = declare(self.root)
                catalog["schema_version"] = version
                (self.root / "settings/instances.json").write_text(json.dumps(catalog))
            before = {str(path.relative_to(server)): path.read_bytes() for path in server.rglob("*") if path.is_file()}
            for args in ((), (str(server),)):
                result = self.command("backup.sh", *args)
                self.assertNotEqual(0, result.returncode)
                self.assertRegex(result.stderr, "catalog|migrat|version")
            self.assertEqual(before, {str(path.relative_to(server)): path.read_bytes() for path in server.rglob("*") if path.is_file()})
            self.assertFalse((self.root / "backups").exists())
            self.assertFalse((server / ".instance-control").exists())

    def test_raw_and_id_selection_conflict_has_no_side_effects(self):
        result = self.command("backup.sh", "server", "--instance", "legacy")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("either", result.stderr)
        self.assertFalse((self.root / "var").exists())


if __name__ == "__main__":
    unittest.main()
