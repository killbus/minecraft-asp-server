"""Shared local path and tree safety checks; no backup format knowledge."""

import os
from pathlib import Path
import re
import stat

from verify_runtime import VerificationError

WINDOWS_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])", re.IGNORECASE)


def checked_path(path, directory=True):
    path = Path(path).absolute()
    if os.name == "nt":
        for component in path.parts[1:]:
            if component == "..":
                continue
            if (component.endswith((" ", ".")) or
                any(character in ':*?"<>|' or ord(character) < 32 for character in component) or
                WINDOWS_DEVICE.fullmatch(component.partition(".")[0].rstrip(" "))):
                raise VerificationError(f"invalid Windows path component in backup path: {component}")
    for component in (*reversed(path.parents), path):
        try:
            metadata = component.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(metadata.st_mode) or (
            getattr(metadata, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        ):
            raise VerificationError(f"backup paths must not contain links or junctions: {component}")
        if (component != path or directory) and not stat.S_ISDIR(metadata.st_mode):
            raise VerificationError(f"backup path is not a directory: {component}")
    return path.resolve()


def validate_tree(path):
    checked_path(path)
    def refuse_walk(error):
        raise error
    if path.exists():
        for directory, subdirectories, filenames in os.walk(path, followlinks=False, onerror=refuse_walk):
            for name in subdirectories + filenames:
                item = checked_path(Path(directory) / name, directory=name in subdirectories)
                metadata = item.stat()
                if name in filenames and (not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1):
                    raise VerificationError(f"tree files must be regular and unaliased: {item}")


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
