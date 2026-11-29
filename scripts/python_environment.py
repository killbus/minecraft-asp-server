#!/usr/bin/env python3
"""Check the selected deployment Python without installing anything."""

import argparse
import os
from pathlib import Path
import re
import sys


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
    if sys.version_info < (3, 11):
        raise ValueError("Python 3.11 or newer is required")
    selected = validate_path(os.environ.get("ASP_PYTHON", ""))
    # Shell line readers bootstrap the executable; validate original bytes here.
    if os.environ.get("ASP_PYTHON_SOURCE") == "pointer":
        if read_pointer(root / "settings/python.path") != selected:
            raise ValueError("Python pointer changed during selection")
    if mode == "runtime":
        pins = re.findall(r"^PyYAML==([^\s#]+)$", (root / "requirements.txt").read_text(encoding="utf-8"), re.M)
        if len(pins) != 1:
            raise ValueError("requirements.txt must declare exactly one PyYAML pin")
        try:
            import yaml
        except ImportError as error:
            raise ValueError("selected Python requires PyYAML; install -r requirements.txt explicitly") from error
        if getattr(yaml, "__version__", None) != pins[0]:
            raise ValueError("selected Python does not match the PyYAML pin in requirements.txt")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--mode", choices=("runtime", "control"), default="runtime")
    args = parser.parse_args(argv)
    try:
        check(args.root, args.mode)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"[python] ERROR: {error}. Prepare .venv or settings/python.path explicitly.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
