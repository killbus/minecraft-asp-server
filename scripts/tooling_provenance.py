"""Exact operational source identity; the source checkout stays external."""

from dataclasses import dataclass
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import subprocess
from types import MappingProxyType

from admission_evidence import read_regular_bytes
from safe_paths import WINDOWS_DEVICE, checked_path
from verify_runtime import VerificationError, relative_path

SHA256 = re.compile(r"[0-9a-f]{64}")
GIT_REVISION = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
REQUIRED = frozenset(("requirements.txt", "scripts/serverctl.py", "scripts/instance_backup.py",
                      "scripts/instance_context.py", "scripts/instance_lifecycle.py"))
IGNORED_DIRS = frozenset(("__pycache__", ".tmp", ".pytest_cache"))


def _json(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _operational(name):
    parts = name.split("/")
    return name == "requirements.txt" or (parts[0] == "scripts" and len(parts) > 1 and
        not any(part in IGNORED_DIRS for part in parts[1:-1]) and Path(name).suffix in (".py", ".sh", ".cmd"))


def _validate_name(name):
    try:
        path = relative_path(name, "tooling file")
    except VerificationError as error:
        raise VerificationError("tooling contains an unsafe file name") from error
    if (not _operational(name) or any(WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" ")) or
            re.search(r"~[0-9]+(?:\.|$)", part) for part in path.parts)):
        raise VerificationError("tooling file is outside the operational inventory")


@dataclass(frozen=True)
class Tooling:
    """Canonical immutable observation; document() returns a fresh mutable copy."""
    payload: bytes

    def document(self):
        return json.loads(self.payload)

    @property
    def files(self):
        return MappingProxyType(self.document()["files"])

    @property
    def revision(self):
        document = self.document()
        return (document["git_revision"] if document["git_match"] == "matched"
                else "sha256:" + document["manifest_sha256"])


def validate_tooling(document):
    keys = {"schema_version", "files", "manifest_sha256", "git_revision", "git_match",
            "requirements_text", "environment"}
    if not isinstance(document, dict) or set(document) != keys:
        raise VerificationError("tooling fields differ")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise VerificationError("tooling schema_version must be integer 1")
    files = document["files"]
    if not isinstance(files, dict) or not REQUIRED.issubset(files) or list(files) != sorted(files):
        raise VerificationError("tooling inventory must be sorted and include required sources")
    folded = set()
    for name, digest in files.items():
        _validate_name(name)
        if name.casefold() in folded:
            raise VerificationError("tooling inventory contains case aliases")
        folded.add(name.casefold())
        if not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise VerificationError("tooling file digest is invalid")
    if document["manifest_sha256"] != hashlib.sha256(_json(files)).hexdigest():
        raise VerificationError("tooling manifest digest differs")
    requirements = document["requirements_text"]
    try:
        if not isinstance(requirements, str) or hashlib.sha256(requirements.encode("utf-8")).hexdigest() != files["requirements.txt"]:
            raise VerificationError("tooling requirements text differs from its digest")
    except UnicodeError as error:
        raise VerificationError("tooling requirements text is invalid UTF-8") from error
    revision, match = document["git_revision"], document["git_match"]
    if (match not in ("matched", "modified", "unavailable") or
            (match == "unavailable" and revision is not None) or
            (match != "unavailable" and (not isinstance(revision, str) or not GIT_REVISION.fullmatch(revision)))):
        raise VerificationError("tooling Git evidence is inconsistent")
    environment = document["environment"]
    if not isinstance(environment, dict) or set(environment) != {"python_implementation", "python_version", "pyyaml_version"}:
        raise VerificationError("tooling environment fields differ")
    for name, value in environment.items():
        if value is None and name == "pyyaml_version":
            continue
        if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
            raise VerificationError("tooling environment observation is invalid")
    return Tooling(_json(document))


def inventory_tooling(repository):
    """Return exact fixed-glob bytes/digests, refusing incomplete traversal."""
    try:
        repository = checked_path(repository)
        scripts = checked_path(repository / "scripts")
        if not scripts.is_dir():
            raise VerificationError("tooling scripts directory is missing")
        payloads = {"requirements.txt": read_regular_bytes(repository / "requirements.txt", label="tooling requirements")}
        def refuse_walk(error):
            raise VerificationError("tooling inventory traversal failed") from error
        for directory, dirs, files in os.walk(scripts, followlinks=False, onerror=refuse_walk):
            for name in dirs:
                checked_path(Path(directory) / name)
            dirs[:] = sorted(name for name in dirs if name not in IGNORED_DIRS)
            for name in sorted(files):
                path = Path(directory) / name
                relative = path.relative_to(repository).as_posix()
                if _operational(relative):
                    _validate_name(relative)
                    payloads[relative] = read_regular_bytes(path, label="tooling source")
        if not REQUIRED.issubset(payloads):
            raise VerificationError("tooling inventory lacks required operational files")
        if len({name.casefold() for name in payloads}) != len(payloads):
            raise VerificationError("tooling inventory contains case aliases")
        files = {name: hashlib.sha256(payloads[name]).hexdigest() for name in sorted(payloads)}
        return files, payloads["requirements.txt"]
    except OSError as error:
        raise VerificationError("tooling inventory could not be completed") from error


def _git(repository, arguments, *, input=None):
    result = subprocess.run(["git", *arguments], cwd=repository, input=input, capture_output=True,
                            timeout=30, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if result.returncode:
        raise ValueError("Git comparison unavailable")
    return result.stdout


def _git_match(repository, files):
    try:
        top = _git(repository, ["rev-parse", "--show-toplevel"]).decode("utf-8").strip()
        if Path(top).resolve() != Path(repository).resolve():
            # A source export inside another checkout must not borrow its HEAD.
            raise ValueError("Git root is not the operational repository")
        revision = _git(repository, ["rev-parse", "HEAD"]).decode("ascii").strip()
        if not GIT_REVISION.fullmatch(revision):
            raise ValueError("invalid Git revision")
        tree = _git(repository, ["ls-tree", "-r", "-z", "--full-tree", revision, "--", "scripts", "requirements.txt"])
        blobs = {}
        for entry in tree.split(b"\0"):
            if not entry:
                continue
            attributes, raw_name = entry.split(b"\t", 1)
            mode, kind, identity = attributes.split(b" ")
            name = raw_name.decode("utf-8")
            if _operational(name):
                if mode not in (b"100644", b"100755") or kind != b"blob":
                    return revision, "modified"
                blobs[name] = identity
        if set(blobs) != set(files):
            return revision, "modified"
        ordered = sorted(blobs)
        batch = _git(repository, ["cat-file", "--batch"], input=b"".join(blobs[name] + b"\n" for name in ordered))
        cursor = 0
        for name in ordered:
            end = batch.index(b"\n", cursor)
            identity, kind, size = batch[cursor:end].split(b" ")
            size = int(size)
            if identity != blobs[name] or kind != b"blob" or size < 0:
                raise ValueError("incomplete Git object")
            payload = batch[end + 1:end + 1 + size]
            cursor = end + 2 + size
            if len(payload) != size or batch[cursor - 1:cursor] != b"\n":
                raise ValueError("incomplete Git object")
            if hashlib.sha256(payload).hexdigest() != files[name]:
                return revision, "modified"
        if cursor != len(batch):
            raise ValueError("unexpected Git batch data")
        return revision, "matched"
    except (OSError, subprocess.TimeoutExpired, ValueError, UnicodeError):
        return None, "unavailable"


def capture_tooling(repository):
    files, requirements = inventory_tooling(repository)
    revision, match = _git_match(repository, files)
    try:
        requirements_text = requirements.decode("utf-8")
    except UnicodeError as error:
        raise VerificationError("tooling requirements must be UTF-8") from error
    try:
        pyyaml_version = metadata.version("PyYAML")
    except metadata.PackageNotFoundError:
        pyyaml_version = None
    document = {"schema_version": 1, "files": files,
                "manifest_sha256": hashlib.sha256(_json(files)).hexdigest(),
                "git_revision": revision, "git_match": match, "requirements_text": requirements_text,
                "environment": {"python_implementation": platform.python_implementation(),
                                "python_version": platform.python_version(), "pyyaml_version": pyyaml_version}}
    tooling = validate_tooling(document)
    validate_tooling_current(repository, tooling)
    return tooling


def validate_tooling_current(repository, tooling):
    if not isinstance(tooling, Tooling):
        raise VerificationError("a frozen tooling observation is required")
    tooling = validate_tooling(tooling.document())
    files, _ = inventory_tooling(repository)
    if files != tooling.files:
        raise VerificationError("operational tooling changed after process initialization; stop and restart explicitly")
    return tooling
