"""Retired admission paths are irrelevant to normal startup and backup."""

import contextlib
import hashlib
import io
import json
import os
import shutil
import socket
import unittest
from unittest.mock import patch

from tests import scratch
from tests.test_instance_context import fixture, fixture_plan, write_json
import check_scene
import instance_backup as backup
import instance_context as contexts
import instance_guard as guards
import instance_lifecycle as lifecycle
import serverctl
from verify_runtime import VerificationError


class RemovedAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("removed-admission-"))
        catalog = fixture(self.root, render_native=False)
        profile = self.root / "profiles/test"
        profile.mkdir(parents=True)
        shutil.copytree(self.root / "config", profile / "config")
        shutil.copyfile(self.root / "config.lock.json", profile / "config.lock.json")
        write_json(profile / "profile.json", contexts.baseline_profile())
        lock = json.loads((self.root / "runtime.lock.json").read_bytes())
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
        write_json(self.root / "settings/instances.json", catalog)
        context = contexts.load_deployment(self.root).select(for_start=False)
        for _, _, destination, payload in fixture_plan(context):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        self.context = contexts.load_deployment(self.root).select()
        guards.bind_identity(self.context)

    def prepare(self):
        # Runtime bytes, semantics, registration and ports are real;
        # only the external Java version probe is replaced for this fixture.
        with patch.object(lifecycle, "_java"):
            return lifecycle.preflight(contexts.load_deployment(self.root).select())

    def files(self):
        return {path.relative_to(self.root): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file()}

    def assert_no_admission(self, captured):
        files = dict(captured.files)
        self.assertFalse(any("admission" in name or name.startswith("evidence/") for name in files))
        recovery = json.loads(files["recovery.json"])
        self.assertEqual(3, recovery["schema_version"])
        self.assertNotIn("admission", recovery)
        self.assertNotIn("admission", recovery["binding"])

    def test_scene_and_cli_preflight_are_readonly_without_acceptance_output(self):
        before = self.files()
        with patch.object(lifecycle, "_java"), patch.object(check_scene, "REPOSITORY", self.root):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(0, check_scene.main(["--instance", "legacy", "--world", "world"]))
            self.assertEqual("[scene] preflight passed\n", output.getvalue())
        for action in ("run", "start", "switch"):
            with self.subTest(action=action), patch.object(lifecycle, "_java"), \
                    patch.object(serverctl, "REPOSITORY", self.root):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(0, serverctl.main(["--check", action, "legacy"]))
                self.assertEqual({"code": 0, "instance": "legacy", "message": "preflight passed"},
                                 json.loads(output.getvalue()))
        self.assertEqual(before, self.files())
        self.assertFalse(hasattr(self.context, "admission_path"))

    def test_generation_and_offline_backup_ignore_malformed_or_unsafe_report_references(self):
        retired = self.context.profile_dir / "admission.json"
        for raw in (b"malformed\xff", b'{"schema_version":2,"evidence":{"build":{"path":"settings/private.json"}}}'):
            with self.subTest(raw=raw):
                retired.write_bytes(raw)
                prepared = self.prepare()
                self.assert_no_admission(prepared.provenance)
                offline = backup.capture_context_provenance(self.context, generation=None, argv=("java",))
                self.assert_no_admission(offline)
                for captured in (prepared.provenance, offline):
                    result = backup.create_snapshot(backup.snapshot_request(self.context, captured))
                    self.assertTrue(result.success, result.failures)
                    self.assertEqual(6, backup.verify_snapshot(result.paths[0])["layout_version"])
                self.assertEqual(raw, retired.read_bytes())

    def test_hardlinked_and_unreadable_retired_record_is_never_opened(self):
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
            self.assert_no_admission(self.prepare().provenance)
            self.assert_no_admission(backup.capture_context_provenance(self.context, generation=None, argv=("java",)))

    def test_linked_retired_record_and_report_are_ignored(self):
        retired = self.context.profile_dir / "admission.json"
        report = self.context.profile_dir / "evidence"
        try:
            retired.symlink_to(self.root / "missing-record.json")
            report.symlink_to(self.root / "settings", target_is_directory=True)
        except OSError:
            self.skipTest("OS does not permit symlink creation")
        self.assert_no_admission(self.prepare().provenance)
        self.assert_no_admission(backup.capture_context_provenance(self.context, generation=None, argv=("java",)))
        self.assertTrue(retired.is_symlink())
        self.assertTrue(report.is_symlink())

    def test_appearance_during_capture_and_change_after_prepare_are_ignored(self):
        original = backup.capture_provenance
        retired = self.context.profile_dir / "admission.json"
        def appear(**kwargs):
            result = original(**kwargs)
            retired.write_bytes(b"appeared during capture")
            return result
        with patch.object(backup, "capture_provenance", side_effect=appear):
            prepared = self.prepare()
        self.assert_no_admission(prepared.provenance)
        retired.write_bytes(b"later obsolete edit")
        with patch.object(lifecycle, "_java"):
            lifecycle.Services().revalidate(prepared)
        result = backup.create_snapshot(backup.snapshot_request(self.context, prepared.provenance))
        self.assertTrue(result.success, result.failures)

    def test_automatic_runtime_semantic_save_java_and_registration_checks_remain(self):
        runtime = self.context.data_dir / "paper-server.jar"
        original = runtime.read_bytes()
        runtime.write_bytes(b"changed runtime")
        with self.assertRaisesRegex(VerificationError, "runtime differs"):
            self.prepare()
        runtime.write_bytes(original)
        properties = self.context.data_dir / "server.properties"
        original = properties.read_bytes()
        properties.write_bytes(original + b"\nonline-mode=true\n")
        with self.assertRaisesRegex(VerificationError, "online-mode"):
            self.prepare()
        properties.write_bytes(original)
        marker = self.context.data_dir / "world/level.dat"
        original = marker.read_bytes()
        marker.unlink()
        with self.assertRaisesRegex(VerificationError, "marker"):
            self.prepare()
        marker.write_bytes(original)
        with self.assertRaisesRegex(VerificationError, "selected Java"):
            lifecycle.preflight(contexts.load_deployment(self.root).select())
        guards.marker_path(self.context.data_dir).unlink()
        with self.assertRaisesRegex(VerificationError, "adopted offline"):
            self.prepare()


if __name__ == "__main__":
    unittest.main()
