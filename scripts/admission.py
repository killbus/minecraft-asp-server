#!/usr/bin/env python3
"""Prepare a private review bundle, then publish its explicitly reviewed admission."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

from admission_evidence import (EVIDENCE_CATEGORIES, READINESS_ADAPTER, REPORT_LIMIT,
                                SHA256, TOTAL_REPORT_LIMIT, decode_admission,
                                read_regular_bytes, report_path, validate_admission_shape)
from admission_observation import RECORD_LIMIT, read_optional_regular
from instance_context import (checked_path, load_deployment, overlaps, _read_report,
                              validate_admission, validate_profile_bundle)
from instance_guard import identity_for, registered_context
from instance_private import private_directory, protect
from instance_process import (Lease, LeaseBusy, ProcessSafetyError, deployment_lease_path,
                              ensure_previous_exited, root_lease_path)
from verify_runtime import VerificationError, relative_path, unique_json_object

REPOSITORY = Path(__file__).absolute().parents[1]
LABEL = "isolated-native-candidate-not-admitted"
SOURCE_LIMIT = 16 * 1024 * 1024
SOURCE_TOTAL_LIMIT = 64 * 1024 * 1024
MEMBER_LIMIT = 4096
MANIFEST_KEYS = {"schema_version", "deployment_id", "instance_id", "binding", "original_admission",
                 "candidate", "review_input", "sources", "reports", "imports", "files"}


def _fail(message):
    raise VerificationError(message)


def _digest(payload):
    return hashlib.sha256(payload).hexdigest()


def _json(payload):
    try:
        def invalid_constant(_):
            _fail("review JSON contains a non-JSON number")
        return json.loads(payload.decode("utf-8"), object_pairs_hook=unique_json_object,
                          parse_constant=invalid_constant)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise VerificationError("cannot decode review JSON") from error


def _encoded(document):
    return (json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def _object(document, keys, label):
    if not isinstance(document, dict) or set(document) != set(keys):
        _fail(label + " fields differ")


def _schema1(document, keys, label):
    _object(document, keys, label)
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        _fail(label + " schema_version must be integer 1")


def _platform():
    value = "windows" if os.name == "nt" else "linux" if sys.platform.startswith("linux") else sys.platform
    if value not in ("linux", "windows"):
        _fail("admission publication supports Linux and Windows only")
    return value


def _hash(value):
    if not isinstance(value, str) or not SHA256.fullmatch(value):
        _fail("review requires a lowercase SHA256 digest")
    return value


def _absolute(value):
    """Validate literal import syntax without probing the original host at publish."""
    if (not isinstance(value, str) or not value or any(ord(char) < 32 for char in value)
            or not Path(value).is_absolute() or ".." in Path(value).parts
            or str(Path(value)) != value):
        _fail("review source path must be an unaliased literal absolute path")
    # Apply the portable report component grammar to imported reports/observations.
    report_path("/".join(Path(value).parts[1:]))
    return Path(value)


def _reference(document, *, absolute=False):
    _object(document, {"path", "sha256"}, "review reference")
    (_absolute if absolute else report_path)(document["path"])
    _hash(document["sha256"])


def _unique_paths(paths):
    seen = {}
    for path in paths:
        if not isinstance(path, str):
            _fail("review path is not a string")
        folded = path.casefold()
        if folded in seen and seen[folded] != path:
            _fail("review contains aliased paths")
        seen[folded] = path


def _review(payload, instance):
    document = _json(payload)
    _schema1(document, {"schema_version", "instance_id", "evidence", "platforms", "reviewer_statement"}, "review input")
    if document["instance_id"] != instance:
        _fail("review input names another instance")
    statement = document["reviewer_statement"]
    if not isinstance(statement, str) or not statement.strip() or len(statement.encode("utf-8")) > 16 * 1024:
        _fail("reviewer statement must be nonblank and at most 16 KiB")
    _object(document["evidence"], EVIDENCE_CATEGORIES, "review evidence categories")
    for ref in document["evidence"].values():
        _reference(ref)
    claims = document["platforms"]
    if not isinstance(claims, list) or not claims or len(claims) > 2:
        _fail("review platforms must be a nonempty sorted unique array")
    platforms, refs = [], list(document["evidence"].values())
    for claim in claims:
        _object(claim, {"platform", "observation", "reports"}, "review platform")
        if claim["platform"] not in ("linux", "windows"):
            _fail("review platform is unsupported")
        platforms.append(claim["platform"])
        _reference(claim["observation"], absolute=True)
        _object(claim["reports"], EVIDENCE_CATEGORIES, "review platform report categories")
        for ref in claim["reports"].values():
            _reference(ref, absolute=True)
        refs += [claim["observation"], *claim["reports"].values()]
    if platforms != sorted(set(platforms)) or _platform() not in platforms:
        _fail("review platforms must be sorted, unique and include the current platform")
    _unique_paths(ref["path"] for ref in refs)
    bindings = {}
    for ref in refs:
        if ref["path"] in bindings and bindings[ref["path"]] != ref["sha256"]:
            _fail("review source has conflicting digests")
        bindings[ref["path"]] = ref["sha256"]
    return document


def _binding(context):
    return {"path_flavor": "windows" if os.name == "nt" else "posix",
            "repository": str(context.repository), "catalog": str(context.catalog_path),
            "profile_dir": str(context.profile_dir), "settings": str(context.settings_path),
            "data_dir": str(context.data_dir), "control_dir": str(context.control_dir),
            "admission": str(context.admission_path)}


def _source_paths(context):
    paths = {"catalog.json": context.catalog_path, "settings.json": context.settings_path,
             "profile.json": context.profile_path, "runtime.lock.json": context.runtime_lock_path,
             "config.lock.json": context.config_lock_path}
    for directory, directories, names in os.walk(context.config_dir, followlinks=False,
                                                 onerror=lambda error: _fail("cannot enumerate templates")):
        checked_path(directory)
        for name in directories:
            checked_path(Path(directory) / name)
        for name in names:
            path = checked_path(Path(directory) / name, directory=False)
            paths["templates/" + path.relative_to(context.config_dir).as_posix()] = path
            if len(paths) > MEMBER_LIMIT:
                _fail("too many review source files")
    return dict(sorted(paths.items()))


def _capture_sources(context):
    validate_profile_bundle(context)
    paths = _source_paths(context)
    payloads, total = {}, 0
    for name, path in paths.items():
        payload = context.profile_bytes if path is None else read_regular_bytes(path, limit=SOURCE_LIMIT, label="review source")
        total += len(payload)
        if total > SOURCE_TOTAL_LIMIT:
            _fail("review sources exceed total byte limit")
        payloads[name] = payload
    return paths, payloads


def _original(context):
    return read_optional_regular(context.admission_path, limit=RECORD_LIMIT, label="original admission")


def _bundle_location(context, value):
    path = checked_path(value)
    protected = (*context.protected_paths, *context.backup_bases, context.profile_dir if context.profile_path else context.admission_path.parent)
    # The root adapter's repository is not an active profile tree as a whole.
    if any(overlaps(path, source) for source in protected):
        _fail("review bundle overlaps protected deployment paths")
    return path


@contextmanager
def _offline(context):
    from backup_instance import _live_owner
    from instance_inspect import assert_no_foreign_game
    with Lease(deployment_lease_path(context.control_dir)), Lease(root_lease_path(context.data_dir)):
        if _live_owner(context):
            raise ProcessSafetyError("stop the deployment owner before admission maintenance")
        ensure_previous_exited(context.control_dir / "launch.json")
        ensure_previous_exited(context.data_dir / ".instance-control/launch.json")
        assert_no_foreign_game()
        registered = registered_context(context.data_dir)
        if registered is None or identity_for(registered) != identity_for(context):
            _fail("admission maintenance requires the registered selected instance")
        yield


def _expected_candidate(review, sources):
    return {"schema_version": 2, "readiness_adapter": READINESS_ADAPTER,
            "profile_sha256": _digest(sources["profile.json"]),
            "runtime_lock_sha256": _digest(sources["runtime.lock.json"]),
            "config_lock_sha256": _digest(sources["config.lock.json"]),
            "platforms": [claim["platform"] for claim in review["platforms"]],
            "evidence": review["evidence"]}


def _correspondence(review, sources, reports, imports):
    expected = _expected_candidate(review, sources)
    validate_admission_shape(expected)
    report_paths = {ref["path"] for ref in review["evidence"].values()}
    import_paths = {ref["path"] for claim in review["platforms"]
                    for ref in (claim["observation"], *claim["reports"].values())}
    if set(reports) != report_paths or set(imports) != import_paths:
        _fail("review report/import membership differs")
    unique = {_digest(payload): payload for payload in (*reports.values(), *imports.values())}
    if sum(map(len, unique.values())) > TOTAL_REPORT_LIMIT:
        _fail("review reports and imports exceed total byte limit")
    for ref in review["evidence"].values():
        payload = reports[ref["path"]]
        if not payload or len(payload) > REPORT_LIMIT or _digest(payload) != ref["sha256"]:
            _fail("staged report differs from reviewed digest")
    for claim in review["platforms"]:
        for ref in (claim["observation"], *claim["reports"].values()):
            payload = imports[ref["path"]]
            if not payload or len(payload) > REPORT_LIMIT or _digest(payload) != ref["sha256"]:
                _fail("reviewed import differs from reviewed digest")
        observation = _json(imports[claim["observation"]["path"]])
        if (not isinstance(observation, dict) or type(observation.get("schema_version")) is not int
                or observation["schema_version"] != 1 or observation.get("platform") != claim["platform"]
                or observation.get("kind") != LABEL or observation.get("production_admission") is not False
                or observation.get("observation_failed") is not False
                or not isinstance(observation.get("observations"), list) or not observation["observations"]):
            _fail("native observation is failed, unversioned or from another platform")
        candidate = observation.get("candidate")
        if (not isinstance(candidate, dict) or type(candidate.get("schema_version")) is not int
                or candidate["schema_version"] != 1 or candidate.get("platform") != claim["platform"]
                or candidate.get("kind") != LABEL or candidate.get("production_admission") is not False
                or candidate.get("readiness_adapter") != READINESS_ADAPTER):
            _fail("native observation lacks a matching final candidate")
        states = observation["observations"]
        if (any(not isinstance(state, dict) for state in states)
                or states[-1].get("phase") not in ("RUNNING", "STOPPED")
                or states[-1].get("last_failure") is not None
                or not isinstance(candidate.get("deployment_id"), str) or not candidate["deployment_id"]
                or not isinstance(candidate.get("instance_id"), str) or not candidate["instance_id"]
                or states[-1].get("deployment_id") != candidate["deployment_id"]
                or states[-1].get("instance") != candidate["instance_id"]
                or not isinstance(states[-1].get("generation"), str) or not states[-1]["generation"]
                or not any(state.get("phase") == "RUNNING"
                           and state.get("generation") == states[-1]["generation"]
                           and state.get("deployment_id") == candidate.get("deployment_id")
                           and state.get("instance") == candidate.get("instance_id")
                           for state in states)):
            _fail("native observation lacks successful final-candidate lifecycle evidence")
        for key in ("profile_sha256", "runtime_lock_sha256", "config_lock_sha256"):
            if candidate.get(key) != expected[key]:
                _fail("native candidate sources differ from target")
        # Native harness observations remain pending. Human review supplies the reports.
        for record in (candidate, observation):
            pending = record.get("pending")
            if (not isinstance(pending, list) or any(not isinstance(value, str) for value in pending)
                    or not (EVIDENCE_CATEGORIES | {"reconnect", "sidecar_lifetime"}) <= set(pending)):
                _fail("native observation must retain pending manual checks")
        for category, ref in claim["reports"].items():
            if imports[ref["path"]] != reports[review["evidence"][category]["path"]]:
                _fail("staged report bytes differ from reviewed original")
    return expected


def _write_new(path, payload):
    missing = []
    directory = checked_path(path.parent)
    while not directory.exists():
        missing.append(directory)
        directory = directory.parent
    # mkdir(parents=True) applies mode only to its final directory. Protect
    # each new level before creating descendants; leave existing parents alone.
    for directory in reversed(missing):
        directory.mkdir(mode=0o700)
        protect(directory)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        protect(path)
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    if read_regular_bytes(path, limit=max(len(payload), 1), label="private review copy") != payload:
        _fail("private review copy differs")


def _fsync_directory(path):
    if os.name != "nt":
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _summary(manifest, digest):
    return {"reviewed_sha256": digest, "instance_id": manifest["instance_id"],
            "evidence_categories": len(EVIDENCE_CATEGORIES), "report_files": len(manifest["reports"]),
            "import_files": len(manifest["imports"]), "source_files": len(manifest["sources"])}


def prepare(repository, instance, review_input, output):
    context = load_deployment(repository).select(instance, for_start=False)
    output = _bundle_location(context, output)
    review_bytes = read_regular_bytes(checked_path(review_input, directory=False), limit=RECORD_LIMIT, label="review input")
    review = _review(review_bytes, instance)
    with _offline(context):
        paths, sources = _capture_sources(context)
        original = _original(context)
        reports, imports, unique, total = {}, {}, set(), 0
        for ref in review["evidence"].values():
            if ref["path"] not in reports:
                payload = _read_report(context, ref["path"])
                reports[ref["path"]] = payload
                digest = _digest(payload)
                if digest not in unique:
                    total += len(payload)
                    unique.add(digest)
                    if total > TOTAL_REPORT_LIMIT:
                        _fail("review reports exceed total byte limit")
        for claim in review["platforms"]:
            for ref in (claim["observation"], *claim["reports"].values()):
                path = ref["path"]
                if path not in imports:
                    imports[path] = read_regular_bytes(checked_path(_absolute(path), directory=False),
                                                      limit=REPORT_LIMIT, label="reviewed native import")
                    digest = _digest(imports[path])
                    if digest not in unique:
                        total += len(imports[path])
                        unique.add(digest)
                        if total > TOTAL_REPORT_LIMIT:
                            _fail("review imports exceed total byte limit")
        candidate = _encoded(_correspondence(review, sources, reports, imports))
        payloads = {"candidate.json": candidate, "review-input.json": review_bytes}
        source_rows = {}
        for name, payload in sources.items():
            member = "sources/" + name
            payloads[member] = payload
            source_rows[name] = {"path": str(paths[name]) if paths[name] is not None else None, "payload": member}
        def retain(rows):
            result = {}
            for path, payload in sorted(rows.items()):
                member = "evidence/" + _digest(payload) + ".bin"
                payloads[member] = payload
                result[path] = member
            return result
        report_rows, import_rows = retain(reports), retain(imports)
        original_member = None if original is None else "original-admission.bin"
        if original is not None:
            payloads[original_member] = original
        manifest = {"schema_version": 1, "deployment_id": context.deployment_id, "instance_id": instance,
                    "binding": _binding(context), "original_admission": {
                        "presence": "absent" if original is None else "present", "payload": original_member},
                    "candidate": "candidate.json", "review_input": "review-input.json", "sources": source_rows,
                    "reports": report_rows, "imports": import_rows,
                    "files": {name: {"sha256": _digest(payload), "size": len(payload)}
                              for name, payload in sorted(payloads.items())}}
        _recheck(context, manifest, payloads, original=True)
        output.mkdir(mode=0o700)  # Exclusive: failed checkpoints remain inspectable.
        private_directory(output)
        for name, payload in payloads.items():
            _write_new(output / name, payload)
        manifest_bytes = _encoded(manifest)
        _write_new(output / "manifest.json", manifest_bytes)
        for directory in sorted((path for path in output.rglob("*") if path.is_dir()), reverse=True):
            _fsync_directory(directory)
        _fsync_directory(output)
        _fsync_directory(output.parent)
        _recheck(context, manifest, payloads, original=True)
        # Imports must still match at the capture boundary; later publication uses copies.
        for path, payload in imports.items():
            if read_regular_bytes(checked_path(path, directory=False), limit=REPORT_LIMIT, label="native import") != payload:
                _fail("native import changed during preparation")
        if read_regular_bytes(checked_path(review_input, directory=False), limit=RECORD_LIMIT, label="review input") != review_bytes:
            _fail("review input changed during preparation")
        digest = _digest(manifest_bytes)
        _load_bundle(context, output, digest)
        return {"status": "prepared", "platforms": [row["platform"] for row in review["platforms"]],
                **_summary(manifest, digest)}


def _member(name):
    relative = relative_path(name, "bundle member")
    # report_path supplies portable alias/device guards without constraining payload suffix.
    report_path(str(relative) + ".json")
    if name == "manifest.json":
        _fail("manifest cannot contain itself")
    return relative


def _load_bundle(context, bundle, reviewed_sha256):
    _hash(reviewed_sha256)
    bundle = _bundle_location(context, bundle)
    manifest_bytes = read_regular_bytes(bundle / "manifest.json", limit=REPORT_LIMIT, label="review manifest")
    if _digest(manifest_bytes) != reviewed_sha256:
        _fail("reviewed manifest digest differs")
    manifest = _json(manifest_bytes)
    _schema1(manifest, MANIFEST_KEYS, "review manifest")
    if (manifest["binding"] != _binding(context) or manifest["deployment_id"] != context.deployment_id
            or manifest["instance_id"] != context.instance_id):
        _fail("review bundle deployment binding differs")
    files = manifest["files"]
    if not isinstance(files, dict) or not files or len(files) > MEMBER_LIMIT or list(files) != sorted(files):
        _fail("review files must be a bounded sorted map")
    _unique_paths(files)
    allowed_dirs, total, payloads = set(), 0, {}
    for name, row in files.items():
        relative = _member(name)
        _object(row, {"sha256", "size"}, "review file")
        _hash(row["sha256"])
        if type(row["size"]) is not int or row["size"] < 0 or row["size"] > SOURCE_LIMIT:
            _fail("review payload size is invalid")
        total += row["size"]
        if total > SOURCE_TOTAL_LIMIT + TOTAL_REPORT_LIMIT + 3 * RECORD_LIMIT:
            _fail("review bundle exceeds byte limit")
        allowed_dirs.update(str(parent) for parent in relative.parents if str(parent) != ".")
        payload = read_regular_bytes(bundle / relative, limit=row["size"], label="review payload")
        if len(payload) != row["size"] or _digest(payload) != row["sha256"]:
            _fail("review payload differs from manifest")
        payloads[name] = payload
    actual = set()
    for directory, dirs, names in os.walk(bundle, followlinks=False,
                                          onerror=lambda error: _fail("cannot enumerate review bundle")):
        checked_path(directory)
        for name in dirs:
            path = checked_path(Path(directory) / name)
            if path.relative_to(bundle).as_posix() not in allowed_dirs:
                _fail("review bundle has an unmanifested directory")
        for name in names:
            path = checked_path(Path(directory) / name, directory=False)
            actual.add(path.relative_to(bundle).as_posix())
    if actual != set(files) | {"manifest.json"}:
        _fail("review bundle has missing or unmanifested members")
    referenced = set()
    def member(value):
        if not isinstance(value, str) or value not in payloads:
            _fail("review index refers to a missing payload")
        referenced.add(value)
        return payloads[value]
    candidate_bytes, review_bytes = member(manifest["candidate"]), member(manifest["review_input"])
    if len(candidate_bytes) > RECORD_LIMIT or len(review_bytes) > RECORD_LIMIT:
        _fail("review input or candidate exceeds byte limit")
    original = manifest["original_admission"]
    _object(original, {"presence", "payload"}, "original admission")
    if original["presence"] == "absent":
        if original["payload"] is not None:
            _fail("absent original admission cannot have a payload")
    elif original["presence"] == "present":
        if len(member(original["payload"])) > RECORD_LIMIT:
            _fail("original admission exceeds byte limit")
    else:
        _fail("original admission presence is invalid")
    paths = _source_paths(context)
    rows = manifest["sources"]
    if not isinstance(rows, dict) or set(rows) != set(paths):
        _fail("review source membership differs")
    sources = {}
    for name, path in paths.items():
        _object(rows[name], {"path", "payload"}, "review source")
        if rows[name]["path"] != (None if path is None else str(path)):
            _fail("review source binding differs")
        sources[name] = member(rows[name]["payload"])
    if sum(map(len, sources.values())) > SOURCE_TOTAL_LIMIT:
        _fail("review source total exceeds byte limit")
    mappings = []
    for key in ("reports", "imports"):
        rows = manifest[key]
        if not isinstance(rows, dict):
            _fail("review " + key + " must be a map")
        _unique_paths(rows)
        mappings.append({path: member(value) for path, value in rows.items()})
    review = _review(review_bytes, context.instance_id)
    expected = _correspondence(review, sources, *mappings)
    if decode_admission(candidate_bytes) != expected:
        _fail("candidate differs from reviewed correspondence")
    if referenced != set(files):
        _fail("review manifest contains unreferenced payloads")
    return manifest, payloads


def _recheck(context, manifest, payloads, *, original):
    current = load_deployment(context.repository, context.catalog_path).select(context.instance_id, for_start=False)
    if current != context:
        _fail("selected deployment changed after preparation")
    paths, sources = _capture_sources(current)
    if set(paths) != set(manifest["sources"]):
        _fail("review source membership changed")
    for name, path in paths.items():
        row = manifest["sources"][name]
        if row["path"] != (None if path is None else str(path)) or sources[name] != payloads[row["payload"]]:
            _fail("reviewed target source changed")
    for path, member in manifest["reports"].items():
        if _read_report(current, path) != payloads[member]:
            _fail("staged report changed after preparation")
    if original:
        row = manifest["original_admission"]
        expected = None if row["presence"] == "absent" else payloads[row["payload"]]
        if _original(current) != expected:
            _fail("original admission presence or bytes changed")


def _replace_bytes(path, payload):
    checked_path(path, directory=False)
    private_directory(checked_path(path.parent))
    descriptor, name = tempfile.mkstemp(prefix=".admission-review-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            protect(temporary)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if read_regular_bytes(temporary, limit=RECORD_LIMIT, label="staged admission") != payload:
            _fail("staged admission changed before replacement")
        checked_path(path, directory=False)
        if os.name == "nt":
            from instance_process_windows import durable_replace
            durable_replace(temporary, path)
        else:
            os.replace(temporary, path)
            _fsync_directory(path.parent)
    finally:
        # Never unlink a replacement left by an independent writer.
        if read_optional_regular(temporary, limit=RECORD_LIMIT, label="temporary admission") == payload:
            temporary.unlink()


def publish(repository, instance, bundle, reviewed_sha256):
    context = load_deployment(repository).select(instance, for_start=False)
    manifest, payloads = _load_bundle(context, bundle, reviewed_sha256)
    candidate = payloads[manifest["candidate"]]
    row = manifest["original_admission"]
    original = None if row["presence"] == "absent" else payloads[row["payload"]]
    with _offline(context):
        _recheck(context, manifest, payloads, original=True)
        if _load_bundle(context, bundle, reviewed_sha256) != (manifest, payloads):
            _fail("review bundle changed before publication")
        try:
            _replace_bytes(context.admission_path, candidate)
            validate_admission(context)
            _recheck(context, manifest, payloads, original=False)
            if _original(context) != candidate:
                _fail("published admission changed during validation")
            if _load_bundle(context, bundle, reviewed_sha256) != (manifest, payloads):
                _fail("review bundle changed during publication")
        except BaseException:
            active = _original(context)
            if active == candidate:
                if original is None:
                    checked_path(context.admission_path, directory=False).unlink()
                    _fsync_directory(context.admission_path.parent)
                else:
                    _replace_bytes(context.admission_path, original)
                if _original(context) != original:
                    _fail("admission rollback failed; remain stopped and inspect checkpoint")
            elif active != original:
                _fail("admission changed independently; preserved replacement, remain stopped and inspect checkpoint")
            raise
    return {"status": "published", **_summary(manifest, reviewed_sha256)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    prepare_parser = actions.add_parser("prepare")
    prepare_parser.add_argument("instance")
    prepare_parser.add_argument("--review-input", type=Path, required=True)
    prepare_parser.add_argument("--output", type=Path, required=True)
    publish_parser = actions.add_parser("publish")
    publish_parser.add_argument("instance")
    publish_parser.add_argument("--bundle", type=Path, required=True)
    publish_parser.add_argument("--reviewed-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "prepare":
            result = prepare(REPOSITORY, args.instance, args.review_input, args.output)
        else:
            result = publish(REPOSITORY, args.instance, args.bundle, args.reviewed_sha256)
        print(json.dumps(result, sort_keys=True))
        return 0
    except LeaseBusy:
        print("ERROR: admission maintenance refused: deployment is busy; remain stopped", file=sys.stderr)
        return 3
    except (VerificationError, ProcessSafetyError, OSError, ValueError):
        print("ERROR: admission maintenance refused; inspect reviewed correspondence, unchanged target inputs and private checkpoint; remain stopped", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
