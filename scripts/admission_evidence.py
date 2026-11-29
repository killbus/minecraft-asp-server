"""Fixed admission2 syntax and bounded, unaliased evidence reads."""

import hashlib
import json
import os
import re
import stat

from safe_paths import WINDOWS_DEVICE, checked_path
from verify_runtime import VerificationError, relative_path, unique_json_object

SHA256 = re.compile(r"[0-9a-f]{64}")
READINESS_ADAPTER = "paper-geyser-nethernet-v1"
EVIDENCE_CATEGORIES = frozenset(("build", "java", "plugins", "save", "java_login",
                                 "bedrock_login", "uuid", "real_ip", "packs", "readiness"))
REPORT_LIMIT = 8 * 1024 * 1024
TOTAL_REPORT_LIMIT = 64 * 1024 * 1024


def report_path(value):
    try:
        relative = relative_path(value, "admission evidence path")
    except VerificationError as error:
        raise VerificationError("admission evidence path is not portable repository-relative syntax") from error
    if (relative.suffix.lower() not in (".md", ".txt", ".json") or
            any(WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" ")) or
                re.search(r"~[0-9]+(?:\.|$)", part) for part in relative.parts)):
        raise VerificationError("admission evidence path must name an unaliased report")
    return relative


def validate_admission_shape(document):
    keys = {"schema_version", "profile_sha256", "runtime_lock_sha256", "config_lock_sha256",
            "platforms", "readiness_adapter", "evidence"}
    if not isinstance(document, dict) or set(document) != keys:
        raise VerificationError("admission keys differ from schema2")
    if type(document["schema_version"]) is not int or document["schema_version"] != 2:
        raise VerificationError("admission schema_version must be integer 2; review and migrate existing evidence offline")
    for name in ("profile_sha256", "runtime_lock_sha256", "config_lock_sha256"):
        if not isinstance(document[name], str) or not SHA256.fullmatch(document[name]):
            raise VerificationError("admission digest is invalid: " + name)
    platforms = document["platforms"]
    if (not isinstance(platforms, list) or not platforms or
            any(not isinstance(value, str) or value not in ("linux", "windows") for value in platforms) or
            len(set(platforms)) != len(platforms)):
        raise VerificationError("admission platforms must be unique tested linux/windows values")
    if document["readiness_adapter"] != READINESS_ADAPTER:
        raise VerificationError("admission readiness_adapter is not supported")
    evidence = document["evidence"]
    if not isinstance(evidence, dict) or set(evidence) != EVIDENCE_CATEGORIES:
        raise VerificationError("admission evidence categories differ")
    seen = {}
    for category, item in evidence.items():
        if not isinstance(item, dict) or set(item) != {"path", "sha256"}:
            raise VerificationError("admission evidence fields differ: " + category)
        relative = report_path(item["path"])
        digest = item["sha256"]
        if not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise VerificationError("admission evidence digest is invalid: " + category)
        binding = (str(relative), digest)
        folded = str(relative).casefold()
        if folded in seen and seen[folded] != binding:
            raise VerificationError("admission evidence contains conflicting paths or digests")
        seen[folded] = binding
    return document


def decode_admission(payload):
    try:
        def refuse_constant(_):
            raise VerificationError("admission contains non-JSON number")
        document = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_json_object,
                              parse_constant=refuse_constant)
    except (ValueError, UnicodeError, VerificationError, RecursionError) as error:
        raise VerificationError("cannot decode admission JSON") from error
    return validate_admission_shape(document)


def validate_admission_document(document, profile_bytes, runtime_bytes, config_bytes):
    validate_admission_shape(document)
    for name, payload in (("profile_sha256", profile_bytes), ("runtime_lock_sha256", runtime_bytes),
                          ("config_lock_sha256", config_bytes)):
        if document[name] != hashlib.sha256(payload).hexdigest():
            raise VerificationError("admission is stale or invalid: " + name)
    return document


def evidence_payload_name(path, digest):
    relative = report_path(path)
    if not isinstance(digest, str) or not SHA256.fullmatch(digest):
        raise VerificationError("admission evidence digest is invalid")
    return "evidence/" + digest + relative.suffix.lower()


def read_regular_bytes(path, *, limit=None, label="source"):
    """Read one safe file and detect replacement, links and growth around the read."""
    def signature(item, *, bridge=False):
        # Windows 3.14 fstat/Path.stat expose different ctime semantics.
        creation = getattr(item, "st_birthtime_ns", item.st_ctime_ns) if os.name == "nt" else item.st_ctime_ns
        mode = item.st_mode
        if bridge and os.name == "nt":
            # Path.stat infers executable bits from .cmd/.bat/.exe names;
            # fstat has no filename. Compare those bits within each API,
            # while retaining actual type/write/read bits across the APIs.
            mode &= ~(stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return (item.st_dev, item.st_ino, mode, item.st_nlink, item.st_size,
                item.st_mtime_ns, creation, getattr(item, "st_file_attributes", 0))

    try:
        path = checked_path(path, directory=False)
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise VerificationError(label + " must be a regular file without hard links")
        if limit is not None and before.st_size > limit:
            raise VerificationError(label + " exceeds the byte limit")
        flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
                 | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(os.open(path, flags), "rb") as stream:
            opened = os.fstat(stream.fileno())
            checked_path(path, directory=False)
            if (signature(opened, bridge=True) != signature(before, bridge=True)
                    or signature(path.lstat()) != signature(before)):
                raise VerificationError(label + " changed while opening")
            payload = stream.read() if limit is None else stream.read(limit + 1)
            after = os.fstat(stream.fileno())
        checked_path(path, directory=False)
        current = path.lstat()
        if (signature(current) != signature(before) or signature(after) != signature(opened) or
                signature(opened, bridge=True) != signature(before, bridge=True)):
            raise VerificationError(label + " changed during capture")
        if limit is not None and len(payload) > limit:
            raise VerificationError(label + " exceeds the byte limit")
        return payload
    except OSError as error:
        raise VerificationError("cannot safely read " + label) from error
