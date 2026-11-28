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
