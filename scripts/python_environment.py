#!/usr/bin/env python3
"""Check the selected deployment Python without installing anything."""

import argparse
import os
import sys
from pathlib import Path


def validate_path(value):
    if (not value or not Path(value).is_absolute() or
            any(ord(char) < 32 or ord(char) == 127 for char in value) or
            "\ufeff" in value or '"' in value):
        raise ValueError("Python selection must be one absolute executable path without controls or quotes")
    return value


def read_pointer(path):
    value = path.read_bytes().decode("utf-8")
    if value.endswith("\r\n"):
        value = value[:-2]
    elif value.endswith("\n"):
        value = value[:-1]
    return validate_path(value)


def check(root, mode):
    # Not an outdated sys.version_info tuple comparison (ruff UP036 assumes the
    # checkout's own interpreter); this guard rejects the selected runtime.
    major, minor, *_ = sys.version_info
    if (major, minor) < (3, 11):
        raise ValueError("Python 3.11 or newer is required")
    selected = validate_path(os.environ.get("ASP_PYTHON", ""))
    # Shell line readers bootstrap the executable; validate original bytes here.
    if os.environ.get("ASP_PYTHON_SOURCE") == "pointer" and \
            read_pointer(root / "settings/python.path") != selected:
        raise ValueError("Python pointer changed during selection")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--mode", choices=("runtime", "control"), default="runtime")
    args = parser.parse_args(argv)
    try:
        check(args.root, args.mode)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"[python] ERROR: {error}.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
