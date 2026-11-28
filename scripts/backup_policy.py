"""Pure deployment backup policy decoding; no filesystem or credential reads."""

from dataclasses import dataclass
import hashlib
import json
import os
import re
from pathlib import PurePosixPath, PureWindowsPath

from verify_runtime import VerificationError, require_text
from safe_paths import WINDOWS_DEVICE


@dataclass(frozen=True)
class BackupPolicy:
    targets: tuple[str, ...]
    keep: int
    require_all: bool
    cold_enabled: bool
    cold_min_interval_minutes: int


def decode_backup_policy(document):
    if not isinstance(document, dict) or set(document) != {"targets", "keep", "require_all", "cold_start"}:
        raise VerificationError("backup must contain exactly targets, keep, require_all and cold_start")
    targets = document["targets"]
    if not isinstance(targets, list) or not targets:
        raise VerificationError("backup.targets must be a nonempty array of literal paths")
    for target in targets:
        require_text(target, "backup target")
        if target.startswith("env:") or any(token in target for token in ("${", "<", ">")) or any(ord(c) < 32 or ord(c) == 127 for c in target):
            raise VerificationError("backup.targets must be literal paths without templates or environment references")
    if len({target.casefold() for target in targets}) != len(targets):
        raise VerificationError("backup.targets must not contain duplicate paths")
    if type(document["keep"]) is not int or document["keep"] < 1:
        raise VerificationError("backup.keep must be an integer >= 1")
    if type(document["require_all"]) is not bool:
        raise VerificationError("backup.require_all must be a boolean")
    cold = document["cold_start"]
    if not isinstance(cold, dict) or set(cold) != {"enabled", "min_interval_minutes"}:
        raise VerificationError("backup.cold_start must contain exactly enabled and min_interval_minutes")
    if type(cold["enabled"]) is not bool:
        raise VerificationError("backup.cold_start.enabled must be a boolean")
    if type(cold["min_interval_minutes"]) is not int or cold["min_interval_minutes"] < 0:
        raise VerificationError("backup.cold_start.min_interval_minutes must be an integer >= 0")
    return BackupPolicy(tuple(targets), document["keep"], document["require_all"],
                        cold["enabled"], cold["min_interval_minutes"])


def policy_document(policy):
    return {"targets": list(policy.targets), "keep": policy.keep, "require_all": policy.require_all,
            "cold_start": {"enabled": policy.cold_enabled,
                           "min_interval_minutes": policy.cold_min_interval_minutes}}


def policy_fingerprint(policy, bases):
    payload = {"backup": policy_document(policy), "backup_resolved_targets": [str(path) for path in bases]}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def snapshot_options(policy, operation):
    if operation not in {"cold", "switch", "manual"}:
        raise VerificationError("unknown snapshot operation")
    return {"keep": policy.keep, "require_all": policy.require_all,
            "min_interval": policy.cold_min_interval_minutes if operation == "cold" else 0,
            "required": operation == "switch"}


def reject_backup_environment():
    replacements = {"KEEP": "backup.keep", "BACKUP_REQUIRE_ALL": "backup.require_all",
                    "BACKUP_MIN_INTERVAL": "backup.cold_start.min_interval_minutes",
                    "ASP_SKIP_BACKUP": "backup.cold_start.enabled",
                    "BACKUP_ROOT": "backup.targets", "BACKUP_TARGETS": "backup.targets",
                    "ALLOW_ONLINE": "offline lifecycle coordination", "SETTINGS_DIR": "instances.<id>.settings"}
    for name, replacement in replacements.items():
        if os.environ.get(name):
            raise VerificationError(f"{name} is retired; unset it and use {replacement} in settings/instances.json")


def validate_recorded_bases(values, policy):
    """Check archived syntax without resolving paths or probing recorded disks."""
    if not isinstance(values, list) or len(values) != len(policy.targets):
        raise VerificationError("recorded backup targets must correspond to declared targets")
    parts = []
    for value in values:
        require_text(value, "recorded backup target")
        windows = PureWindowsPath(value)
        path = windows if windows.drive else PurePosixPath(value)
        if (not path.is_absolute() or value.startswith(("\\\\", "//")) or
                ".." in path.parts or any(ord(c) < 32 or ord(c) == 127 for c in value)):
            raise VerificationError("recorded backup targets must be canonical absolute local paths")
        if windows.drive:
            canonical = value == str(windows) or value == windows.as_posix()
            if (not re.fullmatch(r"[A-Za-z]:", windows.drive) or not canonical or
                    any(part.endswith((" ", ".")) or
                        any(c in ':*?"<>|' for c in part) or
                        re.search(r"~[0-9]+(?:\.|$)", part) or
                        WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" "))
                        for part in path.parts[1:])):
                raise VerificationError("invalid recorded Windows backup target")
        elif "\\" in value or str(path) != value:
            raise VerificationError("invalid recorded POSIX backup target")
        key = tuple(part.casefold() for part in path.parts)
        if any(key[:len(other)] == other or other[:len(key)] == key for other in parts):
            raise VerificationError("recorded backup targets overlap")
        parts.append(key)
    return tuple(values)
