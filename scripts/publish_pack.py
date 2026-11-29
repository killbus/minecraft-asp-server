#!/usr/bin/env python3
"""Publish an immutable ZIP offline; emit a descriptor template without editing settings."""

import argparse
from contextlib import ExitStack
import ctypes
import errno
import json
import os
from pathlib import Path
import sys
import uuid

from instance_context import load_deployment
from instance_process import (Lease, LeaseBusy, ProcessSafetyError, deployment_lease_path,
                              root_lease_path, ensure_previous_exited)
from instance_private import protect
from resource_pack_assets import (asset_name, open_regular, stream_hash, validate_store,
                                  _check_case, _signature)
from safe_paths import checked_path
from verify_runtime import VerificationError

REPOSITORY = Path(__file__).absolute().parents[1]


def _fsync_directory(path):
    if os.name != "nt":
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _publish_no_replace(source, target):
    """Atomic same-volume rename without exposing a partial or hardlinked ZIP."""
    if os.name == "nt":
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        move = kernel.MoveFileExW
        move.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        move.restype = wintypes.BOOL
        if not move(str(source), str(target), 8):  # WRITE_THROUGH; no REPLACE_EXISTING
            error = ctypes.get_last_error()
            if error in (80, 183):
                raise FileExistsError(errno.EEXIST, "pack name already exists")
            raise ctypes.WinError(error)
    elif sys.platform == "linux":
        libc = ctypes.CDLL(None, use_errno=True)
        rename = getattr(libc, "renameat2", None)
        if rename is None:
            raise VerificationError("this Linux host lacks atomic no-clobber pack publication")
        rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        if rename(-100, os.fsencode(source), -100, os.fsencode(target), 1):
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
    else:
        raise VerificationError("pack publication supports Linux and Windows only")


def publish(repository, source, name=None):
    from backup_instance import _live_owner
    from instance_inspect import assert_no_foreign_game

    if name is not None:
        asset_name(name)
    source = Path(source).absolute()
    deployment = load_deployment(repository)
    with ExitStack() as guards:
        guards.enter_context(Lease(deployment_lease_path(deployment.control_dir)))
        if _live_owner(deployment):
            raise ProcessSafetyError("stop the deployment owner before publishing packs")
        ensure_previous_exited(deployment.control_dir / "launch.json")
        for context in sorted(deployment.instances.values(), key=lambda item: str(item.data_dir)):
            guards.enter_context(Lease(root_lease_path(context.data_dir)))
            ensure_previous_exited(context.data_dir / ".instance-control/launch.json")
        assert_no_foreign_game()
        if load_deployment(repository) != deployment:
            raise VerificationError("deployment changed before pack publication")
        root = validate_store(repository, require_exists=False)
        checked_path(root).mkdir(parents=True, exist_ok=True)
        temporary = root.parent / (".pack-publication-" + uuid.uuid4().hex + ".tmp")
        temporary_identity = None
        try:
            with open_regular(source) as (incoming, source_identity):
                with temporary.open("xb") as output:
                    protect(temporary)
                    temporary_identity = _signature(temporary.lstat())[:2]
                    sha1, sha256, size = stream_hash(incoming, output)
                    output.flush()
                    os.fsync(output.fileno())
            temporary_identity = _signature(temporary.lstat())
            selected = asset_name(name if name is not None else sha256 + ".zip")
            _check_case(root, selected)
            destination = root / selected
            if load_deployment(repository) != deployment or validate_store(repository) != root:
                raise VerificationError("deployment changed during pack publication")
            with open_regular(temporary, expected_identity=temporary_identity) as (staged, _):
                if stream_hash(staged) != (sha1, sha256, size):
                    raise VerificationError("staged pack changed before publication")
            with open_regular(source, expected_identity=source_identity) as (incoming, _):
                if stream_hash(incoming) != (sha1, sha256, size):
                    raise VerificationError("pack source changed before publication")
            try:
                _publish_no_replace(temporary, destination)
                with open_regular(destination) as (published, identity):
                    if identity[:2] != temporary_identity[:2] or stream_hash(published) != (sha1, sha256, size):
                        raise VerificationError("published pack changed before completion")
                _fsync_directory(root)
                _fsync_directory(root.parent)
                result = "published"
            except FileExistsError:
                with open_regular(destination) as (existing, _):
                    if stream_hash(existing) != (sha1, sha256, size):
                        raise VerificationError("immutable pack name already has different content")
                result = "unchanged"
            return {"status": result, "asset": selected, "sha1": sha1, "sha256": sha256,
                    "size": size, "descriptor": {"url": "https://<public-host>/packs/" + selected,
                                                    "sha1": sha1, "asset": selected}}
        finally:
            # Only this operation's still-identical temporary file is eligible.
            try:
                checked_path(temporary, directory=False)
                current = _signature(temporary.lstat())
                if temporary_identity is not None and (current == temporary_identity or current[:2] == temporary_identity):
                    temporary.unlink()
            except FileNotFoundError:
                pass


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--name")
    args = parser.parse_args(argv)
    try:
        result = publish(REPOSITORY, args.source, args.name)
        print(json.dumps(result, sort_keys=True))
        return 0
    except LeaseBusy:
        print("ERROR: deployment is busy; stop its owner before pack publication", file=sys.stderr)
        return 3
    except (VerificationError, ProcessSafetyError, OSError, ValueError):
        print("ERROR: pack publication refused; check offline ownership, immutable name and safe source bytes", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
