"""Bounded admission observations; preserving bytes never grants runtime admission.

The evaluator is pure. Its live adapter establishes positive and negative file
observations, while the archive adapter proves only their internal consistency.
"""

from dataclasses import dataclass
import hashlib
import json
import os
import sys

from admission_evidence import (REPORT_LIMIT, TOTAL_REPORT_LIMIT, SHA256,
                                evidence_payload_name, read_regular_bytes,
                                report_path, validate_admission_shape)
from safe_paths import checked_path
from verify_runtime import VerificationError, unique_json_object

RECORD_LIMIT = 1024 * 1024


def _encoded(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _interpret(raw):
    if raw is None:
        return None, "none", {"record-absent"}
    if not isinstance(raw, bytes) or len(raw) > RECORD_LIMIT:
        raise VerificationError("admission observation exceeds the raw record limit")
    try:
        def invalid_constant(_):
            raise ValueError("non-JSON number")
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_json_object,
                              parse_constant=invalid_constant)
    except (ValueError, UnicodeError, VerificationError, RecursionError):
        return None, "raw-only", {"invalid-json"}
    if (not isinstance(document, dict) or type(document.get("schema_version")) is not int
            or document["schema_version"] != 2):
        return None, "raw-only", {"unsupported-schema"}
    reasons = set()
    try:
        validate_admission_shape(document)
    except VerificationError:
        reasons.add("invalid-schema")
    return document, "schema2", reasons


def recognized_reports(document):
    """Enumerate all interpretable schema2 references, even with other bad fields."""
    result, aliases = {}, {}
    evidence = document.get("evidence") if document is not None else None
    if isinstance(evidence, dict):
        for item in evidence.values():
            if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                continue
            path = item["path"]
            report_path(path)  # Unsafe recognizable references must never be skipped.
            folded = path.casefold()
            if folded in aliases and aliases[folded] != path:
                raise VerificationError("admission observation has aliased report paths")
            aliases[folded] = path
            expected = item.get("sha256")
            if path in result and _encoded(result[path]) != _encoded(expected):
                raise VerificationError("admission observation has conflicting report digests")
            result[path] = expected
    return result


def evaluate_observation(raw, reports, sources, *, platform, validate_path=None):
    """Derive the exact observation document from immutable source/report bytes."""
    if platform not in ("linux", "windows"):
        raise VerificationError("admission observation platform is unsupported")
    document, mode, reasons = _interpret(raw)
    references = recognized_reports(document)
    if set(reports) != set(references):
        raise VerificationError("admission observation report coverage differs")
    rows, payloads = [], {}
    for path, expected in sorted(references.items()):
        if validate_path is not None:
            validate_path(path)
        payload = reports[path]
        if payload is None:
            reasons.add("report-missing")
            rows.append({"path": path, "presence": "missing", "payload": None, "sha256": None, "size": None})
            continue
        if not isinstance(payload, bytes) or len(payload) > REPORT_LIMIT:
            raise VerificationError("admission report observation exceeds byte limit")
        digest = hashlib.sha256(payload).hexdigest()
        name = evidence_payload_name(path, digest)
        payloads[name] = payload
        rows.append({"path": path, "presence": "present", "payload": name, "sha256": digest, "size": len(payload)})
        if not payload:
            reasons.add("report-empty")
        if isinstance(expected, str) and SHA256.fullmatch(expected) and digest != expected:
            reasons.add("report-digest-mismatch")
    if sum(map(len, payloads.values())) > TOTAL_REPORT_LIMIT:
        raise VerificationError("admission report observations exceed total byte limit")
    if document is not None:
        for key, name in (("profile_sha256", "profile.json"), ("runtime_lock_sha256", "runtime.lock.json"),
                          ("config_lock_sha256", "config.lock.json")):
            expected = document.get(key)
            if isinstance(expected, str) and SHA256.fullmatch(expected):
                if hashlib.sha256(sources[name]).hexdigest() != expected:
                    reasons.add("source-digest-mismatch")
        platforms = document.get("platforms")
        if (isinstance(platforms, list) and platforms and
                all(isinstance(value, str) and value in ("linux", "windows") for value in platforms)
                and platform not in platforms):
            reasons.add("platform-not-admitted")
    if raw is None:
        status = "absent"
    elif reasons & {"invalid-json", "unsupported-schema", "invalid-schema", "report-missing", "report-empty"}:
        status = "invalid"
    elif reasons & {"source-digest-mismatch", "report-digest-mismatch"}:
        status = "stale"
    elif "platform-not-admitted" in reasons:
        status = "platform-unadmitted"
    else:
        status = "valid"
    return {"schema_version": 1, "platform": platform, "presence": "absent" if raw is None else "present",
            "evidence_mode": mode, "status": status, "reasons": sorted(reasons), "reports": rows}


@dataclass(frozen=True)
class AdmissionObservation:
    payload: bytes
    raw: bytes | None
    reports: tuple[tuple[str, bytes | None], ...]

    def document(self):
        return json.loads(self.payload)

    def source_files(self):
        files = {"admission-observation.json": self.payload}
        if self.raw is not None:
            files["admission.json"] = self.raw
        for path, payload in self.reports:
            if payload is not None:
                files[evidence_payload_name(path, hashlib.sha256(payload).hexdigest())] = payload
        return files


def read_optional_regular(path, *, limit, label):
    """Only a safely inspected, confirmed absent path becomes a negative fact."""
    try:
        path = checked_path(path, directory=False)
        path.lstat()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise VerificationError("cannot inspect " + label) from error
    # A disappearance between lstat and read is drift, never a missing observation.
    return read_regular_bytes(path, limit=limit, label=label)


def _report_source(context, name):
    from instance_context import _evidence_exclusions, overlaps
    relative = report_path(name)
    path = checked_path(context.repository / relative, directory=False)
    if (not path.is_relative_to(context.repository) or
            any(overlaps(path, protected) for protected in _evidence_exclusions(context))):
        raise VerificationError("admission observation report overlaps protected sources")
    return path


def observe_admission(context, sources, *, platform=None):
    platform = platform or ("windows" if os.name == "nt" else "linux" if sys.platform.startswith("linux") else sys.platform)
    raw = read_optional_regular(context.admission_path, limit=RECORD_LIMIT, label="admission")
    document, _, _ = _interpret(raw)
    reports, unique = {}, {}
    total = 0
    for name in recognized_reports(document):
        payload = read_optional_regular(_report_source(context, name), limit=REPORT_LIMIT,
                                        label="admission evidence report")
        if payload is not None:
            key = evidence_payload_name(name, hashlib.sha256(payload).hexdigest())
            if key not in unique:
                total += len(payload)
                if total > TOTAL_REPORT_LIMIT:
                    raise VerificationError("admission report observations exceed total byte limit")
                unique[key] = payload
            payload = unique[key]
        reports[name] = payload
    result = evaluate_observation(raw, reports, sources, platform=platform)
    return AdmissionObservation(_encoded(result), raw, tuple(sorted(reports.items())))


def recheck_admission_observation(context, observation):
    if read_optional_regular(context.admission_path, limit=RECORD_LIMIT, label="admission") != observation.raw:
        raise VerificationError("admission presence or bytes changed during capture")
    for name, payload in observation.reports:
        actual = read_optional_regular(_report_source(context, name), limit=REPORT_LIMIT,
                                       label="admission evidence report")
        if actual != payload:
            raise VerificationError("admission report presence or bytes changed during capture")


def validate_archived_observation(observation, raw, files, sources, *, validate_path):
    """Recompute every claim; historical negative facts have no host-side probe."""
    keys = {"schema_version", "platform", "presence", "evidence_mode", "status", "reasons", "reports"}
    if (not isinstance(observation, dict) or set(observation) != keys or
            type(observation["schema_version"]) is not int or observation["schema_version"] != 1 or
            not isinstance(observation["reports"], list)):
        raise VerificationError("admission observation fields differ from schema1")
    reports, names = {}, set()
    for row in observation["reports"]:
        if (not isinstance(row, dict) or set(row) != {"path", "presence", "payload", "sha256", "size"}
                or not isinstance(row["path"], str) or row["path"] in reports):
            raise VerificationError("admission observation report row is invalid")
        if row["presence"] == "missing":
            if any(row[key] is not None for key in ("payload", "sha256", "size")):
                raise VerificationError("missing admission report cannot claim bytes")
            reports[row["path"]] = None
        elif row["presence"] == "present":
            if (not isinstance(row["sha256"], str) or not SHA256.fullmatch(row["sha256"]) or
                    type(row["size"]) is not int or row["size"] < 0 or
                    row["payload"] != evidence_payload_name(row["path"], row["sha256"])):
                raise VerificationError("present admission report metadata is invalid")
            name = row["payload"]
            if name not in files:
                raise VerificationError("admission observation report payload is missing")
            reports[row["path"]] = files[name]
            names.add(name)
        else:
            raise VerificationError("admission report presence is invalid")
    expected = evaluate_observation(raw, reports, sources, platform=observation["platform"], validate_path=validate_path)
    if _encoded(expected) != _encoded(observation):
        raise VerificationError("admission observation claims differ from captured bytes")
    return names
