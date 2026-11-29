"""Optional evidence across ordinary preflight, scenes and generation protection."""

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
from tests.test_instance_context import fixture, fixture_plan, write_admission, write_json
import check_scene
import instance_backup as backup
import instance_context as contexts
import instance_guard as guards
import instance_lifecycle as lifecycle
import serverctl
from verify_runtime import VerificationError


class OptionalAdmissionStartupTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("optional-admission-"))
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
        # Runtime bytes, semantics, registration, observation and ports are real;
        # this synthetic fixture cannot execute Java or establish native acceptance.
        with patch.object(lifecycle, "_java"):
            return lifecycle.preflight(contexts.load_deployment(self.root).select())

    def files(self):
        return {path.relative_to(self.root): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file()}

    def test_absent_scene_and_cli_preflight_are_readonly_and_report_observation(self):
        before = self.files()
        with patch.object(lifecycle, "_java"), patch.object(check_scene, "REPOSITORY", self.root):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(0, check_scene.main(["--instance", "legacy", "--world", "world"]))
            self.assertIn("admission_status=absent", output.getvalue())
        for action in ("run", "start", "switch"):
            with self.subTest(action=action), patch.object(lifecycle, "_java"), \
                    patch.object(serverctl, "REPOSITORY", self.root):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(0, serverctl.main(["--check", action, "legacy"]))
                result = json.loads(output.getvalue())
                self.assertEqual("absent", result["admission_status"])
                self.assertEqual(["record-absent"], result["admission_reasons"])
        self.assertEqual(before, self.files())
        self.assertFalse(self.context.admission_path.exists())

    def test_safe_invalid_stale_and_other_platform_records_are_observed_not_rewritten(self):
        for status in ("invalid", "stale", "platform-unadmitted"):
            with self.subTest(status=status):
                document = write_admission(self.root)
                if status == "invalid":
                    self.context.admission_path.write_bytes(b"invalid raw record\xff")
                else:
                    if status == "stale":
                        document["config_lock_sha256"] = "0" * 64
                    else:
                        document["platforms"] = ["linux" if os.name == "nt" else "windows"]
                    write_json(self.context.admission_path, document)
                original = self.context.admission_path.read_bytes()
                prepared = self.prepare()
                files = dict(prepared.provenance.files)
                self.assertEqual(status, json.loads(files["admission-observation.json"])["status"])
                self.assertEqual(original, files["admission.json"])
                self.assertEqual(original, self.context.admission_path.read_bytes())
                with self.assertRaises(VerificationError):
                    contexts.validate_admission(self.context)
                result = backup.create_snapshot(backup.snapshot_request(self.context, prepared.provenance))
                self.assertTrue(result.success, result.failures)
                self.assertEqual("generation", backup.verify_snapshot(result.paths[0])["provenance_source"])

    def test_absent_generation_stays_frozen_when_evidence_appears_after_launch(self):
        prepared = self.prepare()
        self.assertIsNotNone(prepared.provenance.generation)
        write_admission(self.root)
        result = backup.create_snapshot(backup.snapshot_request(self.context, prepared.provenance))
        self.assertTrue(result.success, result.failures)
        metadata = backup.verify_snapshot(result.paths[0])
        self.assertEqual("generation", metadata["provenance_source"])
        observation = json.loads((result.paths[0] / "provenance/admission-observation.json").read_bytes())
        self.assertEqual("absent", observation["status"])
        self.assertFalse((result.paths[0] / "provenance/admission.json").exists())
        with patch.object(lifecycle, "_java"), self.assertRaisesRegex(VerificationError, "provenance changed"):
            lifecycle.Services().revalidate(prepared)

    def test_unsafe_known_report_and_hardlinked_record_still_refuse_preflight(self):
        document = write_admission(self.root)
        document["evidence"]["build"]["path"] = "settings/private.md"
        write_json(self.context.admission_path, document)
        with self.assertRaisesRegex(VerificationError, "protected"):
            self.prepare()
        write_admission(self.root)
        os.link(self.context.admission_path, self.root / "aliased-admission.json")
        with self.assertRaisesRegex(VerificationError, "hard links"):
            self.prepare()

    def test_appearance_during_generation_capture_refuses(self):
        original = backup.capture_provenance
        def appear(**kwargs):
            result = original(**kwargs)
            write_admission(self.root)
            return result
        with patch.object(backup, "capture_provenance", side_effect=appear), \
                self.assertRaisesRegex(VerificationError, "presence or bytes"):
            self.prepare()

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
