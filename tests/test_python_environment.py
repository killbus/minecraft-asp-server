"""Real entry selection boundaries."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import venv

from tests import scratch
from tests.test_instance_entrypoints import SHELL

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import instance_lifecycle
import python_environment
import serverctl


PROBE = '''import json, os, sys
from pathlib import Path
Path(os.environ['PYTHON_PROBE']).write_text(json.dumps({
    'executable': sys.executable, 'prefix': sys.prefix, 'argv': sys.argv[1:],
    'selected': os.environ.get('ASP_PYTHON'),
}), encoding='utf-8')
raise SystemExit(17)
'''


class EnvironmentSelectionTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("python-selection-"))
        scripts = self.root / "scripts"
        scripts.mkdir()
        (self.root / "settings").mkdir()
        for name in ("start.sh", "start.cmd", "python-env.sh", "python-env.cmd", "python_environment.py"):
            shutil.copyfile(ROOT / "scripts" / name, scripts / name)
        shutil.copyfile(ROOT / "requirements.txt", self.root / "requirements.txt")
        (scripts / "serverctl.py").write_text(PROBE, encoding="utf-8")
        self.probe = self.root / "probe.json"
        self.env = dict(os.environ, PYTHON_PROBE=str(self.probe))
        self.env.pop("ASP_PYTHON", None)
        self.env.pop("ASP_PYTHON_SOURCE", None)
        self.pointer = self.root / "settings/python.path"

    def run_entry(self, shell="sh", control=False):
        self.probe.unlink(missing_ok=True)
        path = self.root / "scripts" / ("start.sh" if shell == "sh" else "start.cmd")
        if control:
            path.write_text(path.read_text().replace("runtime", "control"), newline="\r\n" if shell == "cmd" else "\n")
        if shell == "sh":
            if SHELL is None:
                self.skipTest("Bash unavailable")
            command = [SHELL, path.as_posix()]
        else:
            command = f'"{os.environ.get("COMSPEC", "cmd.exe")}" /d /s /c ""{path}""'
        return subprocess.run(command, env=self.env, cwd=self.root.parent, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=35)

    def shells(self):
        return ("sh", "cmd") if os.name == "nt" else ("sh",)

    def make_venv(self, path, yaml=False):
        # Match the POSIX venv CLI default; portable Python copies can lose
        # their origin-relative shared library. Windows keeps its launcher copy.
        venv.EnvBuilder(with_pip=False, symlinks=os.name != "nt").create(path)
        executable = path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if yaml:
            import yaml as installed
            site = subprocess.check_output([str(executable), "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                                           text=True).strip()
            shutil.copytree(Path(installed.__file__).parent, Path(site) / "yaml")
        return executable

    def test_pointer_and_override_precedence_from_unrelated_cwd(self):
        for shell in self.shells():
            for ending in ("", "\n", "\r\n"):
                with self.subTest(shell=shell, ending=ending):
                    self.pointer.write_bytes((sys.executable + ending).encode("utf-8"))
                    result = self.run_entry(shell)
                    self.assertEqual(17, result.returncode, result.stdout + result.stderr)
                    self.assertEqual(sys.executable, json.loads(self.probe.read_text())["executable"])
            self.pointer.write_bytes(b"invalid pointer")
            self.env["ASP_PYTHON"] = sys.executable
            result = self.run_entry(shell)
            self.assertEqual(17, result.returncode, result.stdout + result.stderr)
            self.env.pop("ASP_PYTHON")

    def test_bad_selected_sources_never_fall_back_to_available_python(self):
        invalid = [b"", b"\xef\xbb\xbf" + sys.executable.encode(),
                   (sys.executable + "\n\n").encode(), (sys.executable + "\nother").encode(),
                   b"relative/python", b"\xff", (sys.executable + "\r").encode()]
        for shell in self.shells():
            for payload in invalid:
                with self.subTest(shell=shell, payload=payload):
                    self.pointer.write_bytes(payload)
                    result = self.run_entry(shell)
                    self.assertEqual(2, result.returncode, result.stdout + result.stderr)
                    self.assertFalse(self.probe.exists())
            self.pointer.write_text(sys.executable, encoding="utf-8")
            for value in ("", "python", str(self.root / "absent-python")):
                with self.subTest(shell=shell, override=value):
                    self.env["ASP_PYTHON"] = value
                    result = self.run_entry(shell)
                    self.assertEqual(2, result.returncode, result.stdout + result.stderr)
                    self.assertFalse(self.probe.exists())
            self.env.pop("ASP_PYTHON")
            self.pointer.unlink()
            result = self.run_entry(shell)
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertFalse(self.probe.exists())

    def test_default_real_venv_and_missing_runtime_dependency_control_split(self):
        executable = self.make_venv(self.root / ".venv")
        for shell in self.shells():
            result = self.run_entry(shell)
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertIn("PyYAML", result.stderr)
            self.assertFalse(self.probe.exists())
            result = self.run_entry(shell, control=True)
            self.assertEqual(17, result.returncode, result.stdout + result.stderr)
            observed = json.loads(self.probe.read_text())
            self.assertEqual(executable, Path(observed["executable"]))
            self.assertEqual(self.root / ".venv", Path(observed["prefix"]))

    def test_literal_spaces_unicode_and_punctuation_preserve_venv(self):
        # These characters previously crossed CMD CALL/tmux shell expansion.
        executable = self.make_venv(self.root / "环境 %NAME% ! & (literal) ' $ `", yaml=True)
        self.env["NAME"] = "EXPANSION-WOULD-BE-A-BUG"
        self.env["ASP_PYTHON"] = str(executable)
        for shell in self.shells():
            result = self.run_entry(shell)
            self.assertEqual(17, result.returncode, result.stdout + result.stderr)
            observed = json.loads(self.probe.read_text())
            self.assertEqual(executable, Path(observed["executable"]))
            self.assertEqual(str(executable), observed["selected"])
            self.assertEqual(["run"], observed["argv"])

    def test_wrong_yaml_pin_is_rejected(self):
        self.env["ASP_PYTHON"] = sys.executable
        (self.root / "requirements.txt").write_text("PyYAML==0.0.0\n")
        result = self.run_entry()
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("pin", result.stderr)
        self.assertFalse(self.probe.exists())


@unittest.skipUnless(os.name != "nt" and shutil.which("tmux"), "real POSIX tmux required")
class RealTmuxEnvironmentTests(unittest.TestCase):
    def test_existing_server_environment_cannot_replace_selected_venv(self):
        from tests.test_frpc_scene_manifest import install_scene_fixture
        root = self.enterContext(scratch.directory("python-tmux-"))
        scenes = install_scene_fixture(root)
        for name in ("start.sh", "serve-packs.sh"):
            shutil.copyfile(ROOT / "scripts" / name, root / "scripts" / name)
            (root / "scripts" / name).chmod(0o755)
        environment = root / "venv chosen environment"
        venv.EnvBuilder(with_pip=False, symlinks=os.name != "nt").create(environment)
        executable = environment / "bin/python"
        import yaml
        site = subprocess.check_output([str(executable), "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                                       text=True).strip()
        shutil.copytree(Path(yaml.__file__).parent, Path(site) / "yaml")
        (Path(site) / "asp_tmux_marker.py").write_text("VALUE = 'selected-venv'\n")
        probe = '''import asp_tmux_marker, json, os, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
(root / (Path(__file__).stem + '.observation')).write_text(json.dumps({
    'executable': sys.executable, 'prefix': sys.prefix, 'selected': os.environ['ASP_PYTHON'],
    'marker': asp_tmux_marker.VALUE,
}))
'''
        for name in ("serverctl.py", "serve_packs.py", "check_scene.py"):
            (root / "scripts" / name).write_text(probe)
        (root / "public/packs").mkdir(parents=True)
        config = root / "frpc.toml"
        config.write_text("serverAddr = 'example.invalid'\n")
        socket_name = "asp-env-" + uuid.uuid4().hex
        tmux = shutil.which("tmux")
        stale_env = dict(os.environ, ASP_PYTHON="/nonexistent/stale-tmux-python", PATH="/usr/bin:/bin")
        subprocess.run([tmux, "-L", socket_name, "-f", "/dev/null", "new-session", "-d", "-s", "probe", "sleep 120"],
                       env=stale_env, check=True, capture_output=True)
        self.addCleanup(subprocess.run, [tmux, "-L", socket_name, "kill-server"], capture_output=True)
        selected_env = dict(os.environ, ASP_PYTHON=str(executable))
        result = subprocess.run([SHELL, str(scenes / "frpc-shared-tcp.sh"), "up", "--config", str(config),
                                 "--serve-packs", "--dry-run"], env=selected_env, capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        commands = [line.split("-t ", 1)[1].split(" ", 1)[1] for line in result.stdout.splitlines()
                    if line.startswith("tmux respawn-window") and "ASP_PYTHON=" in line]
        self.assertEqual(2, len(commands), result.stdout)
        for index, command in enumerate(commands):
            subprocess.run([tmux, "-L", socket_name, "new-window", "-d", "-t", "probe", "-n", f"env{index}",
                            "-c", str(root), command], env=stale_env, check=True, capture_output=True)
        deadline = time.monotonic() + 15
        paths = [root / f"{name}.observation" for name in ("check_scene", "serverctl", "serve_packs")]
        while time.monotonic() < deadline and not all(path.exists() for path in paths):
            time.sleep(0.05)
        for path in paths:
            self.assertTrue(path.exists(), f"missing observation: {path.name}")
            observed = json.loads(path.read_text())
            self.assertEqual(str(executable), observed["executable"])
            self.assertEqual(str(executable), observed["selected"])
            self.assertEqual(str(environment), observed["prefix"])
            self.assertEqual("selected-venv", observed["marker"])


if __name__ == "__main__":
    unittest.main()
