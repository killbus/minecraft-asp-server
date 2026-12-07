"""Retired admission paths and verbs are irrelevant to normal startup and backup."""

import contextlib
import hashlib
import io
import json
import os
import shutil
import socket
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import check_scene
import instance_backup as backup
import instance_context as contexts
import instance_lifecycle as lifecycle
import serverctl
from verify_runtime import VerificationError

from tests import scratch
from tests.test_instance_context import (
    BASELINE_PROFILE_REL,
    backup_document,
    baseline_profile,
    fixture,
    fixture_plan,
    write_json,
)


class RemovedAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("removed-admission-"))
        catalog = fixture(self.root, render_native=False)
        source_profile = self.root / BASELINE_PROFILE_REL
        profile = self.root / "profiles/test"
        profile.mkdir(parents=True)
        shutil.copytree(source_profile / "config", profile / "config")
        shutil.copyfile(source_profile / "config.lock.json", profile / "config.lock.json")
        write_json(profile / "profile.json", baseline_profile())
        lock = json.loads((source_profile / "runtime.lock.json").read_bytes())
        for artifact in lock["artifacts"]:
            path = self.root / "server" / artifact["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = ("disposable fixture: " + artifact["path"]).encode()
            path.write_bytes(payload)
            artifact["sha256"] = hashlib.sha256(payload).hexdigest()
        write_json(profile / "runtime.lock.json", lock)
        catalog["instances"]["legacy"]["profile"] = "profiles/test"
        with contextlib.ExitStack() as stack:
            for name, kind in (("java_target", socket.SOCK_STREAM), ("signalling_target", socket.SOCK_STREAM),
                               ("media_target", socket.SOCK_DGRAM)):
                channel = stack.enter_context(socket.socket(socket.AF_INET, kind))
                channel.bind(("127.0.0.1", 0))
                catalog["entry"][name] = f"127.0.0.1:{channel.getsockname()[1]}"
        catalog["backup"] = backup_document(targets=[str(self.root / "backups")])
        write_json(self.root / "settings/instances.json", catalog)
        context = contexts.load_deployment(self.root).select(for_start=False)
        for _, _, destination, payload in fixture_plan(context):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        self.context = contexts.load_deployment(self.root).select()

    def prepare(self):
        with patch.object(lifecycle, "_java"):
            return lifecycle.preflight(contexts.load_deployment(self.root).select())

    def files(self):
        return {path.relative_to(self.root): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file()}

    def test_scene_and_cli_preflight_are_readonly_without_adopt(self):
        before = self.files()
        with patch.object(lifecycle, "_java"), patch.object(check_scene, "REPOSITORY", self.root):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(0, check_scene.main(["--instance", "legacy"]))
            self.assertEqual("[scene] preflight passed\n", output.getvalue())
        with self.subTest(action="world"), \
                patch.object(serverctl, "REPOSITORY", self.root), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(2, serverctl.main(["run", "legacy", "--world", "world"]))
        with self.subTest(action="run"), patch.object(lifecycle, "_java"), \
                patch.object(serverctl, "REPOSITORY", self.root):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(0, serverctl.main(["--check", "run", "legacy"]))
            self.assertEqual({"code": 0, "instance": "legacy", "message": "preflight passed"},
                             json.loads(output.getvalue()))
        self.assertEqual(before, self.files())
        self.assertFalse(hasattr(self.context, "admission_path"))

    def test_retired_adopt_verb_exits_usage_without_preflight(self):
        before = self.files()
        with patch.object(serverctl, "REPOSITORY", self.root), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(2, serverctl.main(["adopt", "legacy"]))
        self.assertEqual(before, self.files())

    def test_retired_records_are_ignored_by_preflight_and_snapshot(self):
        retired = self.context.profile_dir / "admission.json"
        retired.write_bytes(b"malformed\xff")
        prepared = self.prepare()
        self.assertFalse(prepared.selected_properties.exists())
        with patch.object(backup, "create_snapshot", return_value=SimpleNamespace(
                success=True, paths=(), failures=(), revision=None)):
            self.prepare()
        self.assertEqual(b"malformed\xff", retired.read_bytes())

    def test_hardlinked_and_linked_retired_records_are_never_opened(self):
        retired = self.context.profile_dir / "admission.json"
        retired.write_bytes(b"obsolete")
        os.link(retired, self.root / "obsolete-copy.json")
        from pathlib import Path
        original_lstat = Path.lstat
        def refuse_retired(path, *args, **kwargs):
            if path == retired:
                raise PermissionError("retired file must never be read")
            return original_lstat(path, *args, **kwargs)
        with patch.object(Path, "lstat", refuse_retired):
            self.prepare()
        try:
            retired.symlink_to(self.root / "missing-record.json")
        except OSError:
            self.skipTest("symlink creation unavailable")
        self.prepare()
        self.assertTrue(retired.is_symlink())

    def test_runtime_semantic_save_and_java_checks_remain_without_registration(self):
        runtime = self.context.data_dir / "paper-server.jar"
        original = runtime.read_bytes()
        runtime.write_bytes(b"changed runtime")
        with self.assertRaisesRegex(VerificationError, "runtime differs"):
            self.prepare()
        runtime.write_bytes(original)
        properties = self.context.data_dir / "server.properties"
        original = properties.read_bytes()
        properties.write_bytes(original + b"\nonline-mode=true\n")
        properties.write_bytes(original)
        marker = self.context.data_dir / "world/level.dat"
        original = marker.read_bytes()
        marker.unlink()
        with self.assertRaisesRegex(VerificationError, "marker"):
            self.prepare()
        marker.write_bytes(original)
        with self.assertRaisesRegex(VerificationError, "selected Java"):
            lifecycle.preflight(contexts.load_deployment(self.root).select())


if __name__ == "__main__":
    unittest.main()
