"""Execute the documented manual recipe; never authorize real native admission."""

import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import unittest
from unittest.mock import patch

from tests import scratch
from tests.test_instance_context import fixture

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import instance_context
from apply_config import capture_sources
from instance_process import Lease, LeaseBusy, deployment_lease_path, root_lease_path
from verify_runtime import VerificationError


def recipe():
    document = (ROOT / "docs/INSTANCE-SOP.md").read_text(encoding="utf-8")
    section = document.split("<!-- admission-migration-recipe:start -->", 1)[1].split(
        "<!-- admission-migration-recipe:end -->", 1)[0]
    source = section.split("```python\n", 1)[1].split("```", 1)[0]
    namespace = {}
    exec(compile(source, "docs/INSTANCE-SOP.md:admission-migration-recipe", "exec"), namespace)
    return namespace["migrate_reviewed_admission"]


class AdmissionMigrationRecipeTests(unittest.TestCase):
    def setUp(self):
        self.scratch = self.enterContext(scratch.directory("admission-migration-recipe-"))
        self.root = self.scratch / "deployment"
        self.root.mkdir()
        fixture(self.root, render_native=False)
        self.context = instance_context.load_deployment(self.root).select(for_start=False)
        self.report = self.root / "reports/native-fixture.md"
        self.report.parent.mkdir()
        self.report.write_bytes(b"Synthetic reviewed report; not native admission.\r\n")
        self.old = {
            "schema_version": 1, "profile_sha256": self.context.profile_sha256,
            "runtime_lock_sha256": hashlib.sha256(self.context.runtime_lock_path.read_bytes()).hexdigest(),
            "config_lock_sha256": hashlib.sha256(self.context.config_lock_path.read_bytes()).hexdigest(),
            "platforms": ["windows", "linux"], "readiness_adapter": instance_context.READINESS_ADAPTER,
            "evidence": {category: "reports/native-fixture.md" for category in instance_context.EVIDENCE_CATEGORIES},
        }
        self.context.admission_path.parent.mkdir(parents=True)
        self.original = json.dumps(self.old, indent=2).encode() + b"\r\n"
        self.context.admission_path.write_bytes(self.original)
        self.reviewed = {**capture_sources(self.context).files,
                         self.report: self.report.read_bytes(), self.context.admission_path: self.original}
        self.retained = self.scratch / "private-checkpoint"
        self.migrate = recipe()
        self.enterContext(patch("instance_inspect.assert_no_foreign_game"))

    def execute(self, approve=lambda path: True):
        return self.migrate(self.context, self.retained, self.reviewed, approve)

    def assert_original(self):
        self.assertEqual(self.original, self.context.admission_path.read_bytes())

    def test_exact_semantics_private_checkpoint_and_both_held_leases(self):
        def review(path):
            self.assertEqual(self.retained / "candidate.json", path)
            self.assert_original()
            for lease_path in (deployment_lease_path(self.context.control_dir), root_lease_path(self.context.data_dir)):
                with self.assertRaises(LeaseBusy), Lease(lease_path):
                    self.fail("migration did not retain its lease through review")
            candidate = json.loads(path.read_bytes())
            self.assertEqual(2, candidate["schema_version"])
            for key in set(self.old) - {"schema_version", "evidence"}:
                self.assertEqual(self.old[key], candidate[key])
            for category, item in candidate["evidence"].items():
                self.assertEqual(self.old["evidence"][category], item["path"])
                self.assertEqual(hashlib.sha256(self.report.read_bytes()).hexdigest(), item["sha256"])
            if os.name != "nt":
                self.assertEqual(0o700, stat.S_IMODE(self.retained.stat().st_mode))
                for file in self.retained.iterdir():
                    self.assertEqual(0o600, stat.S_IMODE(file.stat().st_mode))
            return True

        self.execute(review)
        instance_context.validate_admission(self.context)
        self.assertEqual(self.original, (self.retained / "admission1.json").read_bytes())
        index = json.loads((self.retained / "sources.json").read_bytes())
        restored = {Path(item["source"]): (self.retained / item["file"]).read_bytes() for item in index}
        self.assertEqual(self.reviewed, restored)
        for item in index:
            self.assertEqual(item["sha256"], hashlib.sha256(restored[Path(item["source"])]).hexdigest())

    def test_no_approval_keeps_original(self):
        with self.assertRaisesRegex(VerificationError, "approved"):
            self.execute(lambda path: False)
        self.assert_original()

    def test_busy_deployment_and_root_refuse_before_checkpoint(self):
        for path in (deployment_lease_path(self.context.control_dir), root_lease_path(self.context.data_dir)):
            with self.subTest(path=path), Lease(path):
                with self.assertRaises(LeaseBusy):
                    self.execute()
            self.assert_original()
            self.assertFalse(self.retained.exists())

    def test_missing_admission_or_report_never_synthesizes(self):
        for path in (self.context.admission_path, self.report):
            payload = path.read_bytes()
            path.unlink()
            with self.subTest(path=path), self.assertRaises(VerificationError):
                self.execute()
            self.assertFalse(self.retained.exists())
            path.write_bytes(payload)

    def test_stale_lock_digest_is_not_fixed_by_rehashing_reports(self):
        document = {**self.old, "config_lock_sha256": "0" * 64}
        payload = json.dumps(document).encode()
        self.context.admission_path.write_bytes(payload)
        self.reviewed[self.context.admission_path] = payload
        with self.assertRaisesRegex(VerificationError, "stale"):
            self.execute()
        self.assertEqual(payload, self.context.admission_path.read_bytes())
        self.assertFalse(self.retained.exists())

    def test_changed_original_after_old_review_refuses(self):
        self.report.write_bytes(b"new report is not the approved old report")
        with self.assertRaisesRegex(VerificationError, "reviewed old copies"):
            self.execute()
        self.assert_original()
        self.assertFalse(self.retained.exists())

    def test_report_and_candidate_drift_during_review_refuse(self):
        def change_report(path):
            self.report.write_bytes(b"changed during review")
            return True

        with self.assertRaisesRegex(VerificationError, "changed during migration"):
            self.execute(change_report)
        self.assert_original()
        self.report.write_bytes(self.reviewed[self.report])
        self.retained = self.scratch / "second-checkpoint"

        def change_candidate(path):
            path.write_bytes(b"{}")
            return True

        with self.assertRaisesRegex(VerificationError, "candidate changed"):
            self.execute(change_candidate)
        self.assert_original()

    def test_old_platform_set_is_preserved_and_validation_failure_rolls_back(self):
        platform = "linux" if os.name == "nt" else "windows"
        self.old["platforms"] = [platform]
        self.original = json.dumps(self.old).encode()
        self.context.admission_path.write_bytes(self.original)
        self.reviewed[self.context.admission_path] = self.original
        with self.assertRaisesRegex(VerificationError, "not admitted"):
            self.execute()
        self.assert_original()
        self.assertEqual([platform], json.loads((self.retained / "candidate.json").read_bytes())["platforms"])

    def test_post_replace_validation_failure_restores_exact_original(self):
        with patch("instance_context.validate_admission", side_effect=VerificationError("validation refused")):
            with self.assertRaisesRegex(VerificationError, "validation refused"):
                self.execute()
        self.assert_original()
        self.assertEqual(self.original, (self.retained / "admission1.json").read_bytes())
        self.assertFalse(list(self.context.admission_path.parent.glob(".admission-review-*")))

    def test_atomic_replace_failure_keeps_original(self):
        replacement = "instance_process_windows.durable_replace" if os.name == "nt" else "os.replace"
        with patch(replacement, side_effect=OSError("replace refused")):
            with self.assertRaisesRegex(OSError, "replace refused"):
                self.execute()
        self.assert_original()
        self.assertFalse(list(self.context.admission_path.parent.glob(".admission-review-*")))

    def test_private_permission_failure_never_installs_candidate(self):
        with patch("instance_private.protect", side_effect=VerificationError("permissions refused")):
            with self.assertRaisesRegex(VerificationError, "permissions refused"):
                self.execute()
        self.assert_original()

    def test_checkpoint_must_be_new_and_outside_active_paths(self):
        self.retained = self.root / "checkpoint"
        with self.assertRaisesRegex(VerificationError, "overlaps"):
            self.execute()
        self.assert_original()
        self.retained = self.scratch / "existing"
        self.retained.mkdir()
        (self.retained / "keep").write_bytes(b"untouched")
        with self.assertRaises(FileExistsError):
            self.execute()
        self.assertEqual(b"untouched", (self.retained / "keep").read_bytes())
        self.assert_original()


if __name__ == "__main__":
    unittest.main()
