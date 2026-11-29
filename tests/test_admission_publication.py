"""Synthetic evidence tests exercise publication mechanics, never native admission."""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from tests import scratch
from tests.test_instance_context import fixture, write_json
from tests import native_instance_acceptance as harness

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import admission
from admission_evidence import EVIDENCE_CATEGORIES
from instance_context import load_deployment, validate_admission
from instance_guard import bind_identity
from instance_process import Lease, LeaseBusy, deployment_lease_path, root_lease_path, ProcessSafetyError
from verify_runtime import VerificationError


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


class AdmissionPublicationTests(unittest.TestCase):
    def setUp(self):
        self.base = self.enterContext(scratch.directory("admission-publication-"))
        self.root = self.base / "target"
        self.root.mkdir()
        fixture(self.root, render_native=False)
        self.context = load_deployment(self.root).select(for_start=False)
        with Lease(root_lease_path(self.context.data_dir)):
            bind_identity(self.context)
        self.native = self.base / "native"
        self.native.mkdir()
        self.original_report = self.native / "reviewed.md"
        self.original_report.write_bytes(b"Synthetic combined report fixture, not native evidence.\r\n")
        self.staged = self.context.admission_path.parent / "evidence/fixture.md"
        self.staged.parent.mkdir(parents=True)
        self.staged.write_bytes(self.original_report.read_bytes())
        self.observation_path = self.native / "observation.json"
        candidate = harness.candidate_record(self.context)
        self.observation = {
            "schema_version": 1, "platform": admission._platform(), "kind": admission.LABEL,
            "production_admission": False, "observation_failed": False,
            "pending": candidate["pending"], "candidate": candidate,
            "observations": [{"phase": "RUNNING", "deployment_id": candidate["deployment_id"],
                              "instance": candidate["instance_id"], "last_failure": None, "generation": "fixture-generation"},
                             {"phase": "STOPPED", "last_failure": None,
                              "deployment_id": candidate["deployment_id"], "instance": candidate["instance_id"],
                              "generation": "fixture-generation"}]}
        write_json(self.observation_path, self.observation)
        self.review = {"schema_version": 1, "instance_id": "legacy", "reviewer_statement":
                       "Synthetic transaction fixture. Tests do not establish gameplay or settings correspondence.",
                       "evidence": {category: {"path": self.staged.relative_to(self.root).as_posix(),
                                               "sha256": digest(self.staged.read_bytes())}
                                    for category in EVIDENCE_CATEGORIES},
                       "platforms": [{"platform": admission._platform(),
                                      "observation": self.ref(self.observation_path),
                                      "reports": {category: self.ref(self.original_report)
                                                  for category in EVIDENCE_CATEGORIES}}]}
        self.review_path = self.base / "review.json"
        self.bundle = self.base / "review-bundle"
        self.enterContext(patch("instance_inspect.assert_no_foreign_game"))

    def ref(self, path):
        return {"path": str(path), "sha256": digest(path.read_bytes())}

    def prepare(self):
        write_json(self.review_path, self.review)
        return admission.prepare(self.root, "legacy", self.review_path, self.bundle)

    def publish(self, prepared):
        return admission.publish(self.root, "legacy", self.bundle, prepared["reviewed_sha256"])

    def rewrite_observation(self):
        write_json(self.observation_path, self.observation)
        self.review["platforms"][0]["observation"] = self.ref(self.observation_path)

    def mutate_bundle(self, mutate):
        path = self.bundle / "manifest.json"
        manifest = json.loads(path.read_bytes())
        mutate(manifest)
        payload = admission._encoded(manifest)
        path.write_bytes(payload)
        return {"reviewed_sha256": digest(payload)}

    def test_prepare_preserves_absence_and_publish_uses_exact_bytes_after_native_source_loss(self):
        with patch.object(admission, "_write_new", wraps=admission._write_new) as writer:
            prepared = self.prepare()
        self.assertFalse(self.context.admission_path.exists())
        self.assertEqual("prepared", prepared["status"])
        self.assertEqual(10, prepared["evidence_categories"])
        self.assertEqual(1, prepared["report_files"])
        manifest = json.loads((self.bundle / "manifest.json").read_bytes())
        self.assertEqual({"presence": "absent", "payload": None}, manifest["original_admission"])
        self.assertIsNone(manifest["sources"]["profile.json"]["path"])
        self.assertEqual(self.context.profile_bytes, (self.bundle / "sources/profile.json").read_bytes())
        for child in self.native.iterdir():
            child.unlink()
        self.native.rmdir()
        self.review_path.unlink()
        before = {path.relative_to(self.bundle): path.read_bytes() for path in self.bundle.rglob("*") if path.is_file()}
        result = self.publish(prepared)
        self.assertEqual("published", result["status"])
        self.assertEqual((self.bundle / "candidate.json").read_bytes(), self.context.admission_path.read_bytes())
        validate_admission(self.context)
        self.assertEqual(before, {path.relative_to(self.bundle): path.read_bytes() for path in self.bundle.rglob("*") if path.is_file()})
        self.assertGreater(writer.call_count, 5)

    def test_exact_original_opaque_bytes_are_retained_without_interpretation(self):
        original = b"old opaque invalid admission\x00\xff\r\n"
        self.context.admission_path.write_bytes(original)
        prepared = self.prepare()
        self.assertEqual(original, self.context.admission_path.read_bytes())
        self.assertEqual(original, (self.bundle / "original-admission.bin").read_bytes())
        self.publish(prepared)
        validate_admission(self.context)

    def test_both_leases_are_held_during_write_and_publish(self):
        original_write = admission._write_new
        def write(path, payload):
            for target in (deployment_lease_path(self.context.control_dir), root_lease_path(self.context.data_dir)):
                with self.assertRaises(LeaseBusy), Lease(target):
                    pass
            original_write(path, payload)
        with patch.object(admission, "_write_new", side_effect=write):
            prepared = self.prepare()
        original_validate = admission.validate_admission
        def validate(context):
            for target in (deployment_lease_path(context.control_dir), root_lease_path(context.data_dir)):
                with self.assertRaises(LeaseBusy), Lease(target):
                    pass
            return original_validate(context)
        with patch.object(admission, "validate_admission", side_effect=validate):
            self.publish(prepared)

    def test_multi_platform_requires_actual_separate_observations_and_combined_report_equality(self):
        other = "linux" if admission._platform() == "windows" else "windows"
        observation = json.loads(json.dumps(self.observation))
        observation["platform"] = observation["candidate"]["platform"] = other
        other_path = self.native / "other-platform.json"
        write_json(other_path, observation)
        self.review["platforms"].append({"platform": other, "observation": self.ref(other_path),
                                         "reports": self.review["platforms"][0]["reports"]})
        self.review["platforms"].sort(key=lambda row: row["platform"])
        prepared = self.prepare()
        self.assertEqual(["linux", "windows"], prepared["platforms"])
        self.publish(prepared)
        validate_admission(self.context, platform=other)

    def test_wrong_platform_unversioned_failed_or_unobserved_candidate_refuses(self):
        mutations = [lambda row: row.pop("schema_version"),
                     lambda row: row.update(schema_version=True),
                     lambda row: row.pop("platform"),
                     lambda row: row.update(platform="linux" if admission._platform() == "windows" else "windows"),
                     lambda row: row.update(observation_failed=True), lambda row: row.pop("candidate"),
                     lambda row: row["candidate"].update(platform="bogus"),
                     lambda row: row["candidate"].update(runtime_lock_sha256="0" * 64),
                     lambda row: row["candidate"].update(profile_sha256="0" * 64),
                     lambda row: row["candidate"].update(config_lock_sha256="0" * 64),
                     lambda row: row.update(pending=[]),
                     lambda row: row.update(observations=[{"phase": "FAILED", "last_failure": "readiness"}]),
                     lambda row: row["observations"][-1].update(last_failure="not successful"),
                     lambda row: row["observations"][-1].update(generation="different-generation"),
                     lambda row: row["observations"][0].update(instance="other-candidate"),
                     lambda row: row["observations"][-1].update(instance="other-candidate")]
        baseline = json.loads(json.dumps(self.observation))
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                self.observation = json.loads(json.dumps(baseline))
                mutation(self.observation)
                self.rewrite_observation()
                with self.assertRaises(VerificationError):
                    self.prepare()
                self.assertFalse(self.bundle.exists())
                self.assertFalse(self.context.admission_path.exists())

    def test_exact_review_schema_categories_types_and_paths(self):
        baseline = json.loads(json.dumps(self.review))
        mutations = [lambda row: row.update(extra=True), lambda row: row.update(schema_version=True),
                     lambda row: row.update(instance_id="other"), lambda row: row.update(reviewer_statement=" \n"),
                     lambda row: row.update(reviewer_statement="a" * (16 * 1024 + 1)),
                     lambda row: row["evidence"].pop("packs"),
                     lambda row: row["platforms"][0]["reports"].pop("packs"),
                     lambda row: row["platforms"][0].update(extra=True),
                     lambda row: row.update(platforms=[]),
                     lambda row: row["platforms"].append(row["platforms"][0]),
                     lambda row: row["platforms"][0]["observation"].update(path="relative.json"),
                     lambda row: row["evidence"]["packs"].update(path="../escape.md"),
                     lambda row: row["evidence"]["packs"].update(sha256="A" * 64),
                     lambda row: row["platforms"][0]["observation"].update(sha256="0" * 64)]
        for mutation in mutations:
            self.review = json.loads(json.dumps(baseline))
            mutation(self.review)
            with self.subTest(mutation=mutation), self.assertRaises(VerificationError):
                self.prepare()
            self.assertFalse(self.bundle.exists())

    def test_staged_copy_must_equal_original_even_with_fresh_staged_hash(self):
        self.staged.write_bytes(b"different synthetic report")
        for ref in self.review["evidence"].values():
            ref["sha256"] = digest(self.staged.read_bytes())
        with self.assertRaisesRegex(VerificationError, "staged report bytes"):
            self.prepare()

    def test_wrong_digest_extra_member_and_modified_candidate_refuse(self):
        prepared = self.prepare()
        with self.assertRaisesRegex(VerificationError, "manifest digest"):
            self.publish({"reviewed_sha256": "0" * 64})
        extra = self.bundle / "unreviewed.txt"
        extra.write_bytes(b"unexpected")
        with self.assertRaisesRegex(VerificationError, "unmanifested"):
            self.publish(prepared)
        extra.unlink()
        (self.bundle / "candidate.json").write_bytes(b"{}")
        with self.assertRaisesRegex(VerificationError, "payload"):
            self.publish(prepared)
        self.assertFalse(self.context.admission_path.exists())

    def test_rehashed_semantic_bundle_tampering_refuses(self):
        self.prepare()
        original_manifest = (self.bundle / "manifest.json").read_bytes()
        mutations = [lambda row: row.update(extra=True), lambda row: row["binding"].update(extra=True),
                     lambda row: row.update(schema_version=True),
                     lambda row: row["original_admission"].update(presence="absent", payload="candidate.json"),
                     lambda row: row["sources"].pop("settings.json"),
                     lambda row: row["sources"]["profile.json"].update(path=str(self.root / "profile.json")),
                     lambda row: row["reports"].update({"report/extra.md": "candidate.json"}),
                     lambda row: row["imports"].clear(),
                     lambda row: row["files"]["candidate.json"].update(size=True),
                     lambda row: row["files"].update({"CON.bin": {"sha256": "0" * 64, "size": 0}})]
        for mutation in mutations:
            (self.bundle / "manifest.json").write_bytes(original_manifest)
            prepared = self.mutate_bundle(mutation)
            with self.subTest(mutation=mutation), self.assertRaises(VerificationError):
                self.publish(prepared)
        self.assertFalse(self.context.admission_path.exists())

    def test_rehashed_candidate_platform_cannot_exceed_reviewed_correspondence(self):
        self.prepare()
        candidate_path = self.bundle / "candidate.json"
        candidate = json.loads(candidate_path.read_bytes())
        candidate["platforms"] = ["linux", "windows"]
        candidate_path.write_bytes(admission._encoded(candidate))
        prepared = self.mutate_bundle(lambda row: row["files"].update({"candidate.json": {
            "sha256": digest(candidate_path.read_bytes()), "size": candidate_path.stat().st_size}}))
        with self.assertRaisesRegex(VerificationError, "candidate differs"):
            self.publish(prepared)

    def test_original_absence_and_present_bytes_are_rechecked(self):
        prepared = self.prepare()
        self.context.admission_path.write_bytes(b"independent admission")
        with self.assertRaisesRegex(VerificationError, "original admission"):
            self.publish(prepared)
        self.assertEqual(b"independent admission", self.context.admission_path.read_bytes())

    def test_target_report_and_source_drift_refuse_without_repair(self):
        prepared = self.prepare()
        original = self.staged.read_bytes()
        self.staged.write_bytes(b"changed")
        with self.assertRaisesRegex(VerificationError, "staged report"):
            self.publish(prepared)
        self.staged.write_bytes(original)
        self.context.settings_path.write_bytes(self.context.settings_path.read_bytes() + b"\n")
        with self.assertRaisesRegex(VerificationError, "target source"):
            self.publish(prepared)
        self.assertFalse(self.context.admission_path.exists())

    def test_missing_staged_report_refuses_after_prepare(self):
        prepared = self.prepare()
        self.staged.unlink()
        with self.assertRaises(VerificationError):
            self.publish(prepared)
        self.assertFalse(self.staged.exists())
        self.assertFalse(self.context.admission_path.exists())

    def test_busy_owner_unregistered_and_unproven_child_refuse(self):
        prepared = self.prepare()
        with Lease(deployment_lease_path(self.context.control_dir)):
            with self.assertRaises(LeaseBusy):
                self.publish(prepared)
        with patch("backup_instance._live_owner", return_value=True):
            with self.assertRaises(ProcessSafetyError):
                self.publish(prepared)
        with patch.object(admission, "registered_context", return_value=None):
            with self.assertRaisesRegex(VerificationError, "registered"):
                self.publish(prepared)
        with patch.object(admission, "ensure_previous_exited", side_effect=ProcessSafetyError("unknown child")):
            with self.assertRaises(ProcessSafetyError):
                self.publish(prepared)
        self.assertFalse(self.context.admission_path.exists())

    def test_prewrite_failure_preserves_original_and_checkpoint(self):
        original = b"old admission\r\n"
        self.context.admission_path.write_bytes(original)
        prepared = self.prepare()
        replacement = "instance_process_windows.durable_replace" if os.name == "nt" else "admission.os.replace"
        with patch(replacement, side_effect=OSError("replace failure")):
            with self.assertRaises(OSError):
                self.publish(prepared)
        self.assertEqual(original, self.context.admission_path.read_bytes())
        self.assertTrue((self.bundle / "manifest.json").is_file())

    def test_replacement_uses_platform_durability_for_candidate_and_rollback(self):
        original = b"original admission bytes\r\n"
        candidate = b"candidate admission bytes\n"
        self.context.admission_path.write_bytes(original)
        if os.name == "nt":
            from instance_process_windows import durable_replace
            replacement = "instance_process_windows.durable_replace"
            native_replace = durable_replace
        else:
            replacement = "admission.os.replace"
            native_replace = os.replace
        staged_payloads = []

        def replace(source, destination):
            self.assertEqual(self.context.admission_path, destination)
            self.assertEqual(destination.parent, source.parent)
            staged_payloads.append(admission.read_regular_bytes(source))
            native_replace(source, destination)

        with contextlib.ExitStack() as guards:
            guards.enter_context(patch(replacement, side_effect=replace))
            directory_sync = guards.enter_context(patch.object(
                admission, "_fsync_directory", wraps=admission._fsync_directory))
            if os.name == "nt":
                guards.enter_context(patch.object(admission.os, "replace", side_effect=AssertionError(
                    "Windows admission replacement must use WRITE_THROUGH")))
            admission._replace_bytes(self.context.admission_path, candidate)
            self.assertEqual(candidate, self.context.admission_path.read_bytes())
            admission._replace_bytes(self.context.admission_path, original)
            self.assertEqual(original, self.context.admission_path.read_bytes())
            self.assertEqual(0 if os.name == "nt" else 2, directory_sync.call_count)
        self.assertEqual([candidate, original], staged_payloads)

    def test_postwrite_failure_restores_absence(self):
        prepared = self.prepare()
        with patch.object(admission, "validate_admission", side_effect=VerificationError("injected failure")):
            with self.assertRaisesRegex(VerificationError, "injected"):
                self.publish(prepared)
        self.assertFalse(self.context.admission_path.exists())
        self.assertEqual(self.original_report.read_bytes(), self.staged.read_bytes())
        self.assertTrue((self.bundle / "manifest.json").is_file())

    def test_postwrite_failure_restores_exact_original_bytes(self):
        original = b"opaque prior bytes\x00\xff\r\n"
        self.context.admission_path.write_bytes(original)
        prepared = self.prepare()
        with patch.object(admission, "validate_admission", side_effect=VerificationError("injected failure")):
            with self.assertRaisesRegex(VerificationError, "injected"):
                self.publish(prepared)
        self.assertEqual(original, self.context.admission_path.read_bytes())
        self.assertEqual(self.original_report.read_bytes(), self.staged.read_bytes())

    def test_unrelated_replacement_is_preserved_on_postwrite_failure(self):
        prepared = self.prepare()
        foreign = b"unrelated replacement"
        def replace_and_fail(context):
            context.admission_path.write_bytes(foreign)
            raise VerificationError("injected failure")
        with patch.object(admission, "validate_admission", side_effect=replace_and_fail):
            with self.assertRaisesRegex(VerificationError, "changed independently"):
                self.publish(prepared)
        self.assertEqual(foreign, self.context.admission_path.read_bytes())

    def test_source_drift_during_validation_rolls_back(self):
        prepared = self.prepare()
        original = admission.validate_admission
        def validate(context):
            result = original(context)
            self.staged.write_bytes(b"report changed during validation")
            return result
        with patch.object(admission, "validate_admission", side_effect=validate):
            with self.assertRaisesRegex(VerificationError, "staged report"):
                self.publish(prepared)
        self.assertFalse(self.context.admission_path.exists())
        self.assertEqual(b"report changed during validation", self.staged.read_bytes())

    def test_prepare_refuses_overwrite_and_protected_bundle_locations(self):
        self.prepare()
        with self.assertRaises(FileExistsError):
            self.prepare()
        for output in (self.root / "server/review", self.root / "profiles/review",
                       self.root / "settings/review", self.root / "public/packs/review",
                       self.root / "backups/review", self.context.control_dir / "review"):
            with self.subTest(output=output), self.assertRaises(VerificationError):
                admission.prepare(self.root, "legacy", self.review_path, output)

    def test_unsafe_hardlinked_import_and_bundle_payload_refuse(self):
        linked = self.native / "hardlink.md"
        try:
            os.link(self.original_report, linked)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaisesRegex(VerificationError, "hard links"):
            self.prepare()
        linked.unlink()
        prepared = self.prepare()
        os.link(self.bundle / "candidate.json", linked)
        with self.assertRaisesRegex(VerificationError, "hard links"):
            self.publish(prepared)

    def test_private_bundle_permissions_and_limits(self):
        with patch.object(admission, "REPORT_LIMIT", 8):
            with self.assertRaisesRegex(VerificationError, "byte limit"):
                self.prepare()
        with patch.object(admission, "TOTAL_REPORT_LIMIT", 8):
            with self.assertRaisesRegex(VerificationError, "byte limit"):
                self.prepare()
        parent_mode = self.bundle.parent.stat().st_mode
        previous_umask = os.umask(0)
        try:
            self.prepare()
        finally:
            os.umask(previous_umask)
        self.assertEqual(parent_mode, self.bundle.parent.stat().st_mode)
        if os.name != "nt":
            self.assertEqual(0o700, self.bundle.stat().st_mode & 0o777)
            for path in self.bundle.rglob("*"):
                self.assertEqual(0o700 if path.is_dir() else 0o600, path.stat().st_mode & 0o777,
                                 path.relative_to(self.bundle))

    def test_cli_emits_sanitized_digest_counts_without_report_or_secret_contents(self):
        write_json(self.review_path, self.review)
        output = io.StringIO()
        with patch.object(admission, "REPOSITORY", self.root), contextlib.redirect_stdout(output):
            code = admission.main(["prepare", "legacy", "--review-input", str(self.review_path), "--output", str(self.bundle)])
        self.assertEqual(0, code)
        result = json.loads(output.getvalue())
        self.assertEqual("prepared", result["status"])
        self.assertNotIn("Synthetic", output.getvalue())
        self.assertNotIn(str(self.original_report), output.getvalue())


if __name__ == "__main__":
    unittest.main()
