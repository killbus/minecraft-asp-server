"""Archival admission facts, unsafe sources and negative-observation races."""

import copy
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from tests import scratch
from tests.test_instance_context import fixture, write_admission, write_json
import admission_observation as observation
import admission_evidence
import instance_context
from verify_runtime import VerificationError


class AdmissionObservationTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("admission-observation-"))
        fixture(self.root)
        self.admission = write_admission(self.root)
        self.context = instance_context.load_deployment(self.root).select(for_start=False)
        self.sources = {"profile.json": self.context.profile_bytes,
                        "runtime.lock.json": self.context.runtime_lock_path.read_bytes(),
                        "config.lock.json": self.context.config_lock_path.read_bytes()}

    def capture(self, **kwargs):
        result = observation.observe_admission(self.context, self.sources, **kwargs)
        files = result.source_files()
        observation.validate_archived_observation(result.document(), result.raw, files, self.sources,
                                                   validate_path=lambda name: None)
        return result

    def save(self, document):
        write_json(self.context.admission_path, document)

    def test_absence_and_raw_invalid_bytes_remain_distinct_and_never_authorize_runtime(self):
        self.context.admission_path.unlink()
        result = self.capture()
        self.assertEqual("absent", result.document()["status"])
        self.assertNotIn("admission.json", result.source_files())
        with self.assertRaises(VerificationError):
            instance_context.validate_admission(self.context)
        for raw, reason in ((b"", "invalid-json"), (b"\xff", "invalid-json"),
                            (b'{"schema_version":2,"schema_version":2}', "invalid-json"),
                            (b"[" * 100000 + b"0" + b"]" * 100000, "invalid-json"),
                            (b'{"schema_version":1}', "unsupported-schema")):
            self.context.admission_path.write_bytes(raw)
            result = self.capture()
            self.assertEqual(raw, result.source_files()["admission.json"])
            self.assertEqual("raw-only", result.document()["evidence_mode"])
            self.assertEqual([reason], result.document()["reasons"])
            with self.assertRaises(VerificationError):
                instance_context.validate_admission(self.context)

    def test_missing_empty_and_changed_report_have_truthful_actual_payloads(self):
        report = self.root / "reports/fixture.md"
        expected = self.admission["evidence"]["build"]["sha256"]
        report.unlink()
        missing = self.capture()
        self.assertEqual("missing", missing.document()["reports"][0]["presence"])
        self.assertEqual(["report-missing"], missing.document()["reasons"])
        report.write_bytes(b"")
        empty = self.capture()
        self.assertEqual("present", empty.document()["reports"][0]["presence"])
        self.assertEqual(0, empty.document()["reports"][0]["size"])
        self.assertEqual("invalid", empty.document()["status"])
        self.assertEqual(["report-digest-mismatch", "report-empty"], empty.document()["reasons"])
        report.write_bytes(b"current different report")
        changed = self.capture()
        self.assertEqual("stale", changed.document()["status"])
        actual = changed.document()["reports"][0]
        self.assertNotEqual(expected, actual["sha256"])
        self.assertEqual(b"current different report", changed.source_files()[actual["payload"]])
        self.assertEqual(expected, json.loads(changed.raw)["evidence"]["build"]["sha256"])

    def test_source_stale_platform_and_invalid_precedence_collect_reasons(self):
        self.admission["profile_sha256"] = "0" * 64
        self.admission["platforms"] = ["linux"]
        self.save(self.admission)
        stale = self.capture(platform="windows").document()
        self.assertEqual("stale", stale["status"])
        self.assertEqual(["platform-not-admitted", "source-digest-mismatch"], stale["reasons"])
        self.admission["profile_sha256"] = hashlib.sha256(self.sources["profile.json"]).hexdigest()
        self.save(self.admission)
        self.assertEqual("platform-unadmitted", self.capture(platform="windows").document()["status"])
        self.admission["extra"] = True
        self.save(self.admission)
        self.assertEqual("invalid", self.capture(platform="windows").document()["status"])

    def test_schema2_extra_categories_are_observed_but_unsafe_references_refuse(self):
        self.admission["evidence"]["extra"] = {"path": "reports/missing.txt", "sha256": "0" * 64}
        self.save(self.admission)
        result = self.capture().document()
        self.assertEqual(["invalid-schema", "report-missing"], result["reasons"])
        self.assertEqual(2, len(result["reports"]))
        for name in ("../escape.md", "server/secret.md", "settings/private.json", "public/packs/private.md"):
            self.admission["evidence"]["extra"]["path"] = name
            self.save(self.admission)
            with self.subTest(path=name), self.assertRaises(VerificationError):
                self.capture()

    def test_aliases_conflicting_digests_hardlinks_and_oversize_are_not_invalid_observations(self):
        for change in ({"path": "reports/FIXTURE.md"}, {"sha256": "0" * 64}):
            bad = copy.deepcopy(self.admission)
            bad["evidence"]["java"].update(change)
            self.save(bad)
            with self.assertRaises(VerificationError):
                self.capture()
        self.save(self.admission)
        with patch.object(observation, "RECORD_LIMIT", 2), self.assertRaisesRegex(VerificationError, "limit"):
            self.capture()
        with patch.object(observation, "REPORT_LIMIT", 2), self.assertRaisesRegex(VerificationError, "limit"):
            self.capture()
        os.link(self.root / "reports/fixture.md", self.root / "reports/alias.md")
        with self.assertRaisesRegex(VerificationError, "hard links"):
            self.capture()

    def test_negative_observations_and_byte_replacements_are_rechecked(self):
        old = self.context.admission_path.read_bytes()
        self.context.admission_path.unlink()
        absent = self.capture()
        self.context.admission_path.write_bytes(old)
        with self.assertRaisesRegex(VerificationError, "presence or bytes"):
            observation.recheck_admission_observation(self.context, absent)
        report = self.root / "reports/fixture.md"
        original = report.read_bytes()
        report.unlink()
        missing = self.capture()
        report.write_bytes(original)
        with self.assertRaisesRegex(VerificationError, "presence or bytes"):
            observation.recheck_admission_observation(self.context, missing)
        present = self.capture()
        report.unlink()
        with self.assertRaisesRegex(VerificationError, "presence or bytes"):
            observation.recheck_admission_observation(self.context, present)

    def test_forged_status_reason_rows_size_and_platform_reject_without_host_reads(self):
        result = self.capture()
        changes = [lambda doc: doc.update(status="absent"), lambda doc: doc.update(reasons=["report-missing"]),
                   lambda doc: doc.update(reports=[]), lambda doc: doc["reports"][0].update(size=True),
                   lambda doc: doc.update(platform="alien")]
        for change in changes:
            doc = result.document()
            change(doc)
            with self.assertRaises(VerificationError):
                observation.validate_archived_observation(doc, result.raw, result.source_files(), self.sources,
                                                           validate_path=lambda name: None)
        with patch.object(Path, "stat", side_effect=AssertionError("must not probe recorded host")):
            observation.validate_archived_observation(result.document(), result.raw, result.source_files(), self.sources,
                                                       validate_path=lambda name: None)

    def test_unreadable_file_is_not_missing(self):
        original = Path.lstat
        def denied(path):
            if path == self.context.admission_path:
                raise PermissionError("fixture")
            return original(path)
        with patch.object(Path, "lstat", denied), self.assertRaises(VerificationError):
            self.capture()


class BoundedEvidenceReadTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("evidence-read-"))
        self.path = self.root / "report.md"
        self.path.write_bytes(b"original")

    def test_opened_replacement_is_rejected_before_reading_any_bytes(self):
        incoming = self.root / "replacement.md"
        incoming.write_bytes(b"replacement")
        original_open, original_fdopen = os.open, os.fdopen

        def substitute(path, flags):
            os.replace(incoming, self.path)
            return original_open(path, flags)

        class UnreadableStream:
            def __init__(self, descriptor, mode):
                self.stream = original_fdopen(descriptor, mode)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.stream.close()

            def fileno(self):
                return self.stream.fileno()

            def read(self, *args):
                raise AssertionError("replacement content must never be read")

        with patch.object(admission_evidence.os, "open", substitute), \
                patch.object(admission_evidence.os, "fdopen", UnreadableStream), \
                self.assertRaisesRegex(VerificationError, "changed while opening"):
            admission_evidence.read_regular_bytes(self.path, limit=1024)

    @unittest.skipUnless(os.name == "posix", "FIFO opening is POSIX-only")
    def test_fifo_substitution_cannot_block_the_bounded_read(self):
        original_open = os.open

        def substitute(path, flags):
            self.assertTrue(flags & os.O_NONBLOCK)
            self.assertTrue(flags & os.O_NOFOLLOW)
            self.path.unlink()
            os.mkfifo(self.path)
            return original_open(path, flags)

        with patch.object(admission_evidence.os, "open", substitute), \
                self.assertRaisesRegex(VerificationError, "changed while opening"):
            admission_evidence.read_regular_bytes(self.path, limit=1024)


if __name__ == "__main__":
    unittest.main()
