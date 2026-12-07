"""Entrypoint routing and pre-sidecar refusal without launching a game JVM."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import scratch
from tests.test_instance_context import fixture, write_json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_scene
import instance_context
import serve_packs
from verify_runtime import VerificationError

GIT_BASH = Path("D:/Applications/Scoop/apps/git/current/bin/bash.exe")
SHELL = str(GIT_BASH) if os.name == "nt" and GIT_BASH.is_file() else shutil.which("bash")

RECORDER = '''import json, os, pathlib, sys
with pathlib.Path(os.environ['CONTROL_LOG']).open('a', encoding='utf-8') as stream:
    stream.write(json.dumps([pathlib.Path(__file__).name, *sys.argv[1:]]) + '\\n')
raise SystemExit(int(os.environ.get('CONTROL_EXIT', '0')))
'''


class InstanceEntrypointTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("instance-entrypoints-"))
        scripts = self.root / "scripts"
        scripts.mkdir()
        for name in ("start.sh", "start.cmd", "python-env.sh", "python-env.cmd", "python_environment.py"):
            path = scripts / name
            path.write_text((ROOT / "scripts" / name).read_text(encoding="utf-8"), encoding="utf-8",
                            newline="\r\n" if name.endswith(".cmd") else "\n")
        for name in ("serverctl.py", "check_scene.py"):
            (scripts / name).write_text(RECORDER, encoding="utf-8")
        self.log = self.root / "control.jsonl"
        self.environment = dict(os.environ, CONTROL_LOG=str(self.log), ASP_PYTHON=sys.executable)
        shutil.copyfile(ROOT / "requirements.txt", self.root / "requirements.txt")

    def run_launcher(self, shell, *arguments):
        path = self.root / "scripts" / f"start.{shell}"
        if shell == "sh":
            if SHELL is None:
                self.skipTest("bash unavailable")
            command = [SHELL, path.as_posix(), *arguments]
        else:
            if os.name != "nt":
                self.skipTest("CMD available only on Windows")
            invocation = " ".join(f'"{argument}"' for argument in (str(path), *arguments))
            command = f'"{os.environ.get("COMSPEC", "cmd.exe")}" /d /s /c "{invocation}"'
        return subprocess.run(command, cwd=self.root.parent, env=self.environment,
                              input="\n", capture_output=True, text=True, timeout=30, check=False)

    def test_shell_forwards_selection_and_exit_without_owning_java(self):
        self.environment["CONTROL_EXIT"] = "17"
        result = self.run_launcher("sh", "--instance", "legacy")
        self.assertEqual(17, result.returncode, result.stdout + result.stderr)
        self.assertEqual(["serverctl.py", "run", "legacy"], json.loads(self.log.read_text()))

    def test_shell_rejects_retired_world_option(self):
        result = self.run_launcher("sh", "--world", "trial", "--instance", "legacy")
        self.assertEqual(2, result.returncode, result.stdout + result.stderr)
        self.assertIn("--world is retired", result.stderr)
        self.assertFalse(self.log.exists())

    def test_shell_rejects_retired_world_assignment_form(self):
        result = self.run_launcher("sh", "--world=trial")
        self.assertEqual(2, result.returncode, result.stdout + result.stderr)
        self.assertIn("--world is retired", result.stderr)
        self.assertFalse(self.log.exists())

    @unittest.skipUnless(os.name == "nt", "Windows CMD")
    def test_cmd_pause_forwards_selection_and_exit(self):
        self.environment["CONTROL_EXIT"] = "19"
        result = self.run_launcher("cmd", "-pause", "--instance", "legacy")
        self.assertEqual(19, result.returncode, result.stdout + result.stderr)
        self.assertEqual(["serverctl.py", "run", "legacy"], json.loads(self.log.read_text()))

    @unittest.skipUnless(os.name == "nt", "Windows CMD")
    def test_cmd_rejects_retired_world_option(self):
        result = self.run_launcher("cmd", "-pause", "--instance", "legacy", "--world", "trial")
        self.assertEqual(2, result.returncode, result.stdout + result.stderr)
        self.assertIn("--world is retired", result.stderr)
        self.assertFalse(self.log.exists())

    def test_wrappers_reject_invalid_duplicate_and_shell_separator_arguments(self):
        for shell in ("sh", "cmd") if os.name == "nt" else ("sh",):
            for arguments in (("--instance", ""), ("--instance", "Legacy"),
                              ("--instance", "a", "--instance", "b")):
                with self.subTest(shell=shell, arguments=arguments):
                    result = self.run_launcher(shell, *arguments)
                    self.assertEqual(2, result.returncode, result.stdout + result.stderr)
                    self.assertFalse(self.log.exists())

    def scene_fixture(self):
        directory = self.root / "scripts/scenes"
        directory.mkdir()
        for name in ("frpc.sh", "frpc-shared-tcp.sh"):
            path = directory / name
            path.write_text((ROOT / "scripts/scenes" / name).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            path.chmod(0o755)
        config = self.root / "frpc.toml"
        config.write_text("serverAddr = 'example.com'\n", encoding="utf-8")
        stubs = self.root / "bin"
        stubs.mkdir()
        self.tmux_log = self.root / "tmux.log"
        tmux = stubs / "tmux"
        tmux.write_text('''#!/bin/sh
printf '%s\\n' "$*" >> "$TMUX_LOG"
case "$1" in
  has-session) exit 0 ;;
  show-options) printf '0\\n' ;;
  list-panes)
    case "$*" in
      *"fixture:server"*) ;;
      *) printf '0\\n'; exit 0 ;;
    esac
    if [ "${PANE_DEAD:-1}" = 1 ] || { [ "${PANE_EXIT:-0}" = 1 ] && grep -q "send-keys" "$TMUX_LOG"; }; then
      printf '1\\n'
    else
      printf '0\\n'
    fi
    ;;
esac
''', encoding="utf-8", newline="\n")
        tmux.chmod(0o755)
        self.environment.update(PATH=str(stubs) + os.pathsep + self.environment["PATH"],
                                TMUX_LOG=str(self.tmux_log), FRPC_STOP_TIMEOUT="1", FRPC_SESSION="fixture")
        return directory, config

    @unittest.skipIf(SHELL is None, "POSIX shell unavailable")
    def test_scene_preflight_receives_instance_before_any_sidecar(self):
        scenes, config = self.scene_fixture()
        self.environment["CONTROL_EXIT"] = "2"
        for name in ("frpc.sh", "frpc-shared-tcp.sh"):
            result = subprocess.run([SHELL, (scenes / name).as_posix(), "up", "--config", config.as_posix(),
                                     "--instance", "trials", "--no-attach"],
                                    env=self.environment, capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertFalse(self.tmux_log.exists())
        records = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(["check_scene.py", "--instance", "trials"], records[0])
        self.assertIn("--java-target", records[1])
        self.assertIn("--instance", records[1])
        self.assertIn("trials", records[1])

    @unittest.skipIf(SHELL is None, "POSIX shell unavailable")
    def test_scenes_reject_retired_world_option(self):
        scenes, config = self.scene_fixture()
        for name in ("frpc.sh", "frpc-shared-tcp.sh"):
            result = subprocess.run([SHELL, (scenes / name).as_posix(), "up", "--config", config.as_posix(),
                                     "--instance", "trials", "--world", "trial", "--no-attach"],
                                    env=self.environment, capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(2, result.returncode, result.stdout + result.stderr)
            self.assertIn("--world is retired", result.stderr)
            self.assertFalse(self.tmux_log.exists())
        self.assertFalse(self.log.exists())

    @unittest.skipIf(SHELL is None, "POSIX shell unavailable")
    def test_shared_scene_runs_preflight_once_when_deferring_frpc_server(self):
        scenes, config = self.scene_fixture()
        self.environment["CONTROL_EXIT"] = "0"
        result = subprocess.run(
            [SHELL, (scenes / "frpc-shared-tcp.sh").as_posix(), "up", "--config", config.as_posix(),
             "--instance", "trials", "--dry-run"],
            env=self.environment, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        records = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(1, len(records), records)
        self.assertIn("--java-target", records[0])
        self.assertIn("--instance", records[0])

    @unittest.skipIf(SHELL is None, "POSIX shell unavailable")
    def test_scene_down_sends_native_stop_and_waits_without_python(self):
        scenes, _ = self.scene_fixture()
        for pane_dead, expected in (("0", 0), ("1", 0)):
            with self.subTest(pane_dead=pane_dead):
                self.environment.update(PANE_DEAD=pane_dead, PANE_EXIT="1")
                if pane_dead == "1":
                    self.environment.update(PANE_EXIT="0")
                self.tmux_log.write_text("", encoding="utf-8")
                result = subprocess.run([SHELL, (scenes / "frpc.sh").as_posix(), "down"],
                                        env=self.environment, capture_output=True, text=True, timeout=30, check=False)
                self.assertEqual(expected, result.returncode, result.stdout + result.stderr)
                calls = self.tmux_log.read_text()
                self.assertEqual(pane_dead == "0", "send-keys" in calls)
                self.assertEqual(pane_dead == "0", "stop" in calls)
                self.assertIn("kill-session", calls)

    @unittest.skipIf(SHELL is None, "POSIX shell unavailable")
    def test_scene_down_timeout_leaves_session_without_force_kill(self):
        scenes, _ = self.scene_fixture()
        self.environment.update(PANE_DEAD="0", TMUX_NO_EXIT="1")
        self.tmux_log.write_text("", encoding="utf-8")
        result = subprocess.run([SHELL, (scenes / "frpc.sh").as_posix(), "down"],
                                env=self.environment, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn("send-keys", self.tmux_log.read_text())
        self.assertNotIn("kill-session", self.tmux_log.read_text())


class EntryContractTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("entry-contract-"))
        fixture(self.root)
        self.context = instance_context.load_deployment(self.root).select(for_start=False)

    def test_shared_scene_requires_matching_targets_proxy_and_generated_config(self):
        check_scene.validate_entry(self.context, "127.0.0.1:25565", "127.0.0.1:19132", True)
        cases = (("127.0.0.1:25567", "127.0.0.1:19132", True, False),
                 ("127.0.0.1:25565", "127.0.0.1:19133", True, False),
                 ("127.0.0.1:25565", "127.0.0.1:19132", False, False),
                 ("127.0.0.1:25565", "127.0.0.1:19132", True, True))
        for arguments in cases:
            with self.subTest(arguments=arguments), self.assertRaises(VerificationError):
                check_scene.validate_entry(self.context, *arguments)

    def test_catalog_render_environment_still_rejects_reserved_entry_names(self):
        from entry_config import RESERVED_ENTRY_NAMES
        path = self.root / "settings/minecraft-server.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        settings["values"].update({name: "" for name in RESERVED_ENTRY_NAMES})
        write_json(path, settings)
        with self.assertRaisesRegex(VerificationError, "entry|reserved"):
            instance_context.load_deployment(self.root)
        before = {path.relative_to(self.root): path.read_bytes()
                  for path in self.root.rglob("*") if path.is_file()}
        with patch.dict(os.environ, {name: "" for name in RESERVED_ENTRY_NAMES}), \
                self.assertRaisesRegex(VerificationError, "entry|reserved"):
                instance_context.load_deployment(self.root)
        self.assertEqual(before, {path.relative_to(self.root): path.read_bytes()
                                  for path in self.root.rglob("*") if path.is_file()})
        self.assertFalse(self.context.control_dir.exists())

    def test_catalog_pack_assets_use_fixed_deployment_directory(self):
        shared = self.root / "public/packs"
        shared.mkdir(parents=True)
        (shared / "sha256-pack.zip").write_bytes(b"pack fixture")
        self.assertEqual(shared, serve_packs.validate_directory(self.root, shared))
        self.assertEqual(shared, serve_packs.validate_directory(self.root))
        for raw in ("public-packs", "server", "server/plugins", "settings", "config", "profiles", "."):
            with self.subTest(directory=raw), self.assertRaises(VerificationError):
                serve_packs.validate_directory(self.root, raw)

    def test_pack_asset_symlink_cannot_expose_private_instance_data(self):
        shared = self.root / "public/packs"
        shared.mkdir(parents=True)
        try:
            (shared / "secret").symlink_to(self.root / "settings/minecraft-server.json")
        except OSError:
            self.skipTest("symlink creation unavailable")
        with self.assertRaisesRegex(VerificationError, "links|junctions"):
            serve_packs.validate_directory(self.root, shared)


if __name__ == "__main__":
    unittest.main()
