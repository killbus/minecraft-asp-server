"""Pure deployment backup policy decoding; no filesystem or credential reads."""

import hashlib
import json
import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from verify_runtime import VerificationError, require_text

RETENTION = re.compile(r"^(0|[1-9][0-9]*):(0|[1-9][0-9]*)$")
PASSWORD = re.compile(r"^env:[A-Za-z_][A-Za-z0-9_]*$")
REMOTE = re.compile(r"^[a-z][a-z0-9+.-]*://")
POLICY_KEYS = {"targets", "retention", "require_all", "cold_start", "password", "zstd", "binary", "exclude"}


@dataclass(frozen=True)
class BackupPolicy:
    targets: tuple[str, ...]
    retention: tuple[str, ...]
    require_all: bool
    cold_enabled: bool
    cold_min_interval_minutes: int
    password: str | None = None
    zstd: bool = True
    binary: str | None = None
    exclude: tuple[str, ...] = ()


def is_remote_target(raw: str) -> bool:
    return bool(REMOTE.match(raw))


def _literal_text(value, label):
    require_text(value, label)
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise VerificationError(f"{label} must not contain control characters")
    if "${" in value or "<" in value or ">" in value:
        raise VerificationError(f"{label} must be literal text without templates")


def _validate_targets(targets):
    if not isinstance(targets, list) or not targets or not all(isinstance(target, str) for target in targets):
        raise VerificationError("backup.targets must be a nonempty array of storage paths or URLs")
    seen = set()
    for target in targets:
        _literal_text(target, "backup target")
        if target.startswith("env:"):
            raise VerificationError("backup.targets must not use environment references")
        if is_remote_target(target):
            if any(character.isspace() for character in target):
                raise VerificationError("remote backup targets must not contain whitespace")
            if target.lower().startswith("file://"):
                raise VerificationError("backup.targets must use literal local paths, not file:// URLs")
            try:
                parsed = urlsplit(target)
                if parsed.password is not None:
                    raise ValueError("inline URL credentials are not allowed")
                if not (parsed.hostname or parsed.path.lstrip("/")):
                    raise ValueError("missing host or path")
            except ValueError as error:
                raise VerificationError(f"invalid remote backup target: {error}") from error
        key = target.casefold()
        if key in seen:
            raise VerificationError("backup.targets must not contain duplicate paths")
        seen.add(key)
    return tuple(targets)


def _validate_retention(retention):
    if not isinstance(retention, list) or not retention or not all(isinstance(rule, str) for rule in retention):
        raise VerificationError("backup.retention must be a nonempty array of \"<n>:<m>\" strings")
    seen = set()
    for rule in retention:
        if not RETENTION.fullmatch(rule):
            raise VerificationError("backup.retention must use nonnegative integer rules in \"<n>:<m>\" form")
        if rule in seen:
            raise VerificationError("backup.retention must not contain duplicate rules")
        seen.add(rule)
    return tuple(retention)


def decode_backup_policy(document):
    if not isinstance(document, dict):
        raise VerificationError("backup must be an object")
    if "keep" in document:
        raise VerificationError(
            "backup.keep is retired; migrate integer retention to Duplicacy GFS backup.retention "
            "(for example [\"0:180\", \"7:30\", \"1:7\"]) and dedicated Duplicacy storage targets"
        )
    unknown = set(document) - POLICY_KEYS
    missing = {"targets", "retention", "require_all", "cold_start"} - set(document)
    if unknown or missing:
        raise VerificationError(f"backup keys differ: missing={sorted(missing)}, unknown={sorted(unknown)}")
    targets = _validate_targets(document["targets"])
    retention = _validate_retention(document["retention"])
    if type(document["require_all"]) is not bool:
        raise VerificationError("backup.require_all must be a boolean")
    cold = document["cold_start"]
    if not isinstance(cold, dict) or set(cold) != {"enabled", "min_interval_minutes"}:
        raise VerificationError("backup.cold_start must contain exactly enabled and min_interval_minutes")
    if type(cold["enabled"]) is not bool:
        raise VerificationError("backup.cold_start.enabled must be a boolean")
    if type(cold["min_interval_minutes"]) is not int or cold["min_interval_minutes"] < 0:
        raise VerificationError("backup.cold_start.min_interval_minutes must be an integer >= 0")
    password = None
    if "password" in document:
        password = document["password"]
        if not isinstance(password, str) or not PASSWORD.fullmatch(password):
            raise VerificationError("backup.password must be env:NAME")
    zstd = document.get("zstd", True)
    if type(zstd) is not bool:
        raise VerificationError("backup.zstd must be a boolean")
    binary = None
    if "binary" in document:
        binary = document["binary"]
        _literal_text(binary, "backup.binary")
        if not binary or binary.startswith("env:"):
            raise VerificationError("backup.binary must be a literal executable path")
    exclude = document.get("exclude", [])
    if not isinstance(exclude, list) or not all(isinstance(line, str) for line in exclude):
        raise VerificationError("backup.exclude must be an array of Duplicacy filter lines")
    for line in exclude:
        _literal_text(line, "backup.exclude filter")
        if not line:
            raise VerificationError("backup.exclude filters must be nonempty")
        if line.startswith(("e:", "i:")):
            try:
                re.compile(line[2:])
            except re.error as error:
                raise VerificationError(f"backup.exclude contains invalid regex {line!r}: {error}") from error
    return BackupPolicy(targets, retention, document["require_all"], cold["enabled"],
                        cold["min_interval_minutes"], password, zstd, binary, tuple(exclude))


def policy_document(policy):
    document = {"targets": list(policy.targets), "retention": list(policy.retention),
                "require_all": policy.require_all,
                "cold_start": {"enabled": policy.cold_enabled,
                               "min_interval_minutes": policy.cold_min_interval_minutes}}
    if policy.password is not None:
        document["password"] = policy.password
    if not policy.zstd:
        document["zstd"] = False
    if policy.binary is not None:
        document["binary"] = policy.binary
    if policy.exclude:
        document["exclude"] = list(policy.exclude)
    return document


def policy_fingerprint(policy, bases):
    payload = {"backup": policy_document(policy), "backup_resolved_targets": [str(path) for path in bases]}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def snapshot_options(policy, operation):
    if operation not in {"cold", "manual"}:
        raise VerificationError("unknown snapshot operation")
    return {"retention": policy.retention, "require_all": policy.require_all,
            "min_interval": policy.cold_min_interval_minutes if operation == "cold" else 0}


def reject_backup_environment():
    replacements = {"KEEP": "backup.retention", "BACKUP_REQUIRE_ALL": "backup.require_all",
                    "BACKUP_MIN_INTERVAL": "backup.cold_start.min_interval_minutes",
                    "ASP_SKIP_BACKUP": "backup.cold_start.enabled",
                    "BACKUP_ROOT": "backup.targets", "BACKUP_TARGETS": "backup.targets",
                    "ALLOW_ONLINE": "offline lifecycle coordination", "SETTINGS_DIR": "instances.<id>.settings"}
    for name, replacement in replacements.items():
        if os.environ.get(name):
            raise VerificationError(f"{name} is retired; unset it and use {replacement} in settings/instances.json")
