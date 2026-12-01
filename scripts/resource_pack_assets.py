"""Deployment-owned immutable pack names, safe streams and recovery inventories."""

import hashlib
import json
import os
import re
import stat
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from safe_paths import WINDOWS_DEVICE, checked_path
from verify_runtime import VerificationError

PREFIX = "/packs/"
ASSET = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.zip")
SHA1 = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
CHUNK_SIZE = 1024 * 1024


def asset_name(value):
    if (not isinstance(value, str) or len(value) > 128 or not ASSET.fullmatch(value)
            or ".." in value or WINDOWS_DEVICE.fullmatch(value.partition(".")[0])):
        raise VerificationError("pack asset must be a portable flat ZIP name of at most 128 ASCII bytes")
    return value


def validate_local_descriptor(descriptor):
    name = asset_name(descriptor["asset"])
    parsed = urlsplit(descriptor["url"])
    if (parsed.path != PREFIX + name or parsed.query or parsed.fragment
            or "?" in descriptor["url"] or "#" in descriptor["url"]):
        raise VerificationError("local pack URL must have exactly /packs/<asset> with no query or fragment")


def pack_root(repository):
    return Path(repository).absolute() / "public" / "packs"


def validate_store(repository, directory=None, *, require_exists=True):
    """The only owned root; skip only its own exact topology sentinel."""
    from instance_context import load_deployment, overlaps

    deployment = load_deployment(repository)
    root = checked_path(pack_root(deployment.repository))
    if directory is not None:
        raw = Path(directory)
        selected = checked_path(raw if raw.is_absolute() else deployment.repository / raw)
        if selected != root:
            raise VerificationError("owned packs moved to public/packs; --directory and MUX_PACKS_DIR may only assert that root")
    protected = next(iter(deployment.instances.values())).protected_paths
    for source in (*protected, *deployment.backup_bases):
        if source == pack_root(deployment.repository):
            continue
        if overlaps(root, source):
            raise VerificationError("public/packs overlaps instance/source/control/backup data")
    if require_exists and not root.is_dir():
        raise VerificationError("public/packs is missing; publish a pack or prepare the directory first")
    return root


def _signature(item, *, bridge=False):
    creation = (getattr(item, "st_birthtime_ns", item.st_ctime_ns)
                if os.name == "nt" else item.st_ctime_ns)
    mode = item.st_mode
    if bridge and os.name == "nt":
        mode &= ~(stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return (item.st_dev, item.st_ino, mode, item.st_nlink, item.st_size,
            item.st_mtime_ns, creation, getattr(item, "st_file_attributes", 0))


@contextmanager
def open_regular(path, *, expected_identity=None):
    """Open one unaliased file and recheck its name/descriptor around streaming."""
    path = Path(path).absolute()
    checked_path(path, directory=False)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise VerificationError("pack must be a regular file without links or aliases")
    if expected_identity is not None and _signature(before) != expected_identity:
        raise VerificationError("frozen pack identity changed")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        checked_path(path, directory=False)
        if (_signature(opened, bridge=True) != _signature(before, bridge=True)
                or _signature(path.lstat()) != _signature(before)):
            raise VerificationError("pack changed while opening")
        yield stream, _signature(before)
        checked_path(path, directory=False)
        if (_signature(os.fstat(stream.fileno())) != _signature(opened)
                or _signature(path.lstat()) != _signature(before)):
            raise VerificationError("pack changed during streaming")


def stream_hash(stream, destination=None):
    sha1, sha256, size = hashlib.sha1(), hashlib.sha256(), 0
    while chunk := stream.read(CHUNK_SIZE):
        size += len(chunk)
        sha1.update(chunk)
        sha256.update(chunk)
        if destination is not None:
            destination.write(chunk)
    return sha1.hexdigest(), sha256.hexdigest(), size


def _check_case(root, name):
    for item in root.iterdir():
        if item.name.casefold() == name.casefold() and item.name != name:
            raise VerificationError("pack store contains a case alias")


@dataclass(frozen=True)
class FrozenAsset:
    asset: str
    path: Path
    sha1: str
    sha256: str
    size: int
    identity: tuple

    @property
    def payload(self):
        return f"assets/packs/{self.sha256}.zip"


@dataclass(frozen=True)
class PackInventory:
    """Canonical immutable metadata; document returns a new mutable copy."""
    metadata: bytes
    assets: tuple

    @property
    def document(self):
        return json.loads(self.metadata)


def derive_slots(settings, native_properties):
    from host_settings import validate_resource_packs
    from select_resource_pack import parse_properties

    if "resource_packs" not in settings:
        native = parse_properties(native_properties)
        url, sha1 = native.get("resource-pack", ""), native.get("resource-pack-sha1", "")
        return [{"kind": "native", "name": None, "mode": "external" if url else "disabled",
                 "asset": None, "url": url, "sha1": sha1}]
    # The settings decoder normalizes SHA1; never mutate caller-owned frozen inputs.
    def mutable(value):
        if isinstance(value, Mapping):
            return {key: mutable(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [mutable(item) for item in value]
        return value
    policy = mutable(settings["resource_packs"])
    validate_resource_packs(policy)
    result = []
    for kind, name, descriptor in [("default", None, policy["default"]), *(
            ("world", name, descriptor) for name, descriptor in sorted(policy["worlds"].items()))]:
        result.append({"kind": kind, "name": name,
                       "mode": "disabled" if descriptor is None else "local" if "asset" in descriptor else "external",
                       "asset": descriptor.get("asset") if descriptor else None,
                       "url": descriptor["url"] if descriptor else None,
                       "sha1": descriptor["sha1"] if descriptor else None})
    return result


def capture_assets(repository, settings, native_properties):
    slots = derive_slots(settings, native_properties)
    local = {slot["asset"]: slot["sha1"] for slot in slots if slot["mode"] == "local"}
    root = validate_store(repository, require_exists=bool(local))
    assets, rows = [], []
    for name, expected in sorted(local.items()):
        _check_case(root, name)
        path = root / name
        with open_regular(path) as (stream, identity):
            sha1, sha256, size = stream_hash(stream)
        if sha1 != expected:
            raise VerificationError("local pack content differs from its declared SHA1")
        asset = FrozenAsset(name, path, sha1, sha256, size, identity)
        assets.append(asset)
        rows.append({"asset": name, "payload": asset.payload, "sha1": sha1, "sha256": sha256, "size": size})
    document = {"schema_version": 1, "slots": slots, "assets": rows}
    return PackInventory(json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8"), tuple(assets))


def recheck_assets(inventory):
    for asset in inventory.assets:
        _check_case(asset.path.parent, asset.asset)
        with open_regular(asset.path, expected_identity=asset.identity) as (stream, _):
            if stream_hash(stream) != (asset.sha1, asset.sha256, asset.size):
                raise VerificationError("frozen pack content changed")


def copy_assets(inventory, destination):
    """Copy pinned bytes to a private snapshot; the caller owns partial cleanup."""
    from instance_private import private_directory, protect

    destination = Path(destination)
    private_directory(destination / "assets")
    private_directory(destination / "assets/packs")
    copied = set()
    for asset in inventory.assets:
        _check_case(asset.path.parent, asset.asset)
        with open_regular(asset.path, expected_identity=asset.identity) as (source, _):
            if asset.payload in copied:
                observed = stream_hash(source)
            else:
                output = checked_path(destination / asset.payload, directory=False)
                with output.open("xb") as target:
                    protect(output)
                    observed = stream_hash(source, target)
                    target.flush()
                    os.fsync(target.fileno())
                copied.add(asset.payload)
            if observed != (asset.sha1, asset.sha256, asset.size):
                raise VerificationError("frozen pack content changed during snapshot")


def validate_pack_manifest(document, settings, native_properties):
    """Validate archive metadata against captured inputs without host path reads."""
    if (not isinstance(document, dict) or set(document) != {"schema_version", "slots", "assets"}
            or type(document["schema_version"]) is not int or document["schema_version"] != 1):
        raise VerificationError("pack manifest fields differ from schema1")
    if document["slots"] != derive_slots(settings, native_properties):
        raise VerificationError("pack slots differ from captured settings/native properties")
    rows = document["assets"]
    if not isinstance(rows, list):
        raise VerificationError("pack asset inventory must be an array")
    expected = {slot["asset"]: slot["sha1"] for slot in document["slots"] if slot["mode"] == "local"}
    names = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"asset", "payload", "sha1", "sha256", "size"}:
            raise VerificationError("pack asset fields differ")
        name = asset_name(row["asset"])
        names.append(name)
        if (not isinstance(row["sha1"], str) or not SHA1.fullmatch(row["sha1"])
                or not isinstance(row["sha256"], str) or not SHA256.fullmatch(row["sha256"])
                or type(row["size"]) is not int or row["size"] < 0
                or row["payload"] != f"assets/packs/{row['sha256']}.zip"
                or expected.get(name) != row["sha1"]):
            raise VerificationError("pack asset digest/size/reference differs")
    if names != sorted(expected):
        raise VerificationError("pack assets do not exactly cover local slots")


def verify_pack_payloads(snapshot_root, document):
    root = checked_path(Path(snapshot_root) / "assets")
    packs = checked_path(root / "packs")
    if not root.is_dir() or not packs.is_dir() or sorted(item.name for item in root.iterdir()) != ["packs"]:
        raise VerificationError("pack asset envelope differs")
    expected = {row["payload"]: row for row in document["assets"]}
    observed = {"assets/packs/" + item.name for item in packs.iterdir()}
    if observed != set(expected):
        raise VerificationError("pack payload coverage differs")
    for relative, row in expected.items():
        with open_regular(Path(snapshot_root) / relative) as (stream, _):
            hashes = stream_hash(stream)
        if hashes != (row["sha1"], row["sha256"], row["size"]):
            raise VerificationError("pack payload bytes differ")
    for row in document["assets"]:
        canonical = expected[row["payload"]]
        if any(row[key] != canonical[key] for key in ("sha1", "sha256", "size")):
            raise VerificationError("deduplicated pack payload metadata conflicts")
