#!/usr/bin/env python3
"""Read-only verification of one thin native snapshot."""

import argparse
import json
import sys

from verify_runtime import VerificationError
from instance_backup import verify_snapshot


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=__import__("pathlib").Path)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    try:
        result = verify_snapshot(args.snapshot)
    except (OSError, ValueError, VerificationError) as error:
        result = {"verified": False, "error": str(error)}
        if args.as_json:
            print(json.dumps(result, ensure_ascii=False))
        else:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"Verified snapshot: {result['file_count']} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
