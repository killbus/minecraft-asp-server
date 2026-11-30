#!/usr/bin/env python3
"""Read-only verification of one Duplicacy storage and snapshot namespace."""

import argparse
import json
from pathlib import Path
import sys

from verify_runtime import VerificationError
from instance_backup import verify_storage


def _catalog_target(context, index):
    if index < 0 or index >= len(context.backup_bases):
        raise VerificationError("backup target index is out of range")
    return str(context.backup_bases[index])


def _emit_error(error, *, as_json):
    if as_json:
        print(json.dumps({"verified": False, "error": str(error)}, ensure_ascii=False))
    else:
        print(f"ERROR: {error}", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("storage", nargs="?")
    parser.add_argument("--instance")
    parser.add_argument("--id", dest="snapshot_id")
    parser.add_argument("--target", type=int, default=0)
    parser.add_argument("--revision", type=int)
    parser.add_argument("--chunks", action="store_true")
    parser.add_argument("--password-env")
    parser.add_argument("--binary")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    try:
        if bool(args.storage) == bool(args.instance):
            raise VerificationError("select either --instance ID or STORAGE with --id SNAPSHOT_ID")
        if args.storage and not args.snapshot_id:
            raise VerificationError("--id SNAPSHOT_ID is required in direct storage mode")
        if args.instance is not None and args.snapshot_id is not None:
            raise VerificationError("--id SNAPSHOT_ID applies only to direct storage mode")
        if (args.password_env or args.binary is not None) and args.instance is not None:
            raise VerificationError("--password-env and --binary apply only to direct storage mode")
        if args.revision is not None and args.revision < 1:
            raise VerificationError("--revision must be a positive integer")
        if args.instance is not None:
            from instance_context import load_deployment

            deployment = load_deployment(Path(__file__).resolve().parents[1])
            context = deployment.select(args.instance, for_start=False)
            storage = _catalog_target(context, args.target)
            password_env = context.backup_policy.password
            binary = context.backup_policy.binary
            instance_id = context.instance_id
        else:
            storage, instance_id = args.storage, args.snapshot_id
            password_env, binary = args.password_env, args.binary
    except (OSError, ValueError, VerificationError) as error:
        _emit_error(error, as_json=args.as_json)
        return 2
    try:
        result = verify_storage(storage, instance_id, binary=binary, revision=args.revision,
                                chunks=args.chunks, password_env=password_env)
    except (OSError, ValueError, VerificationError) as error:
        _emit_error(error, as_json=args.as_json)
        return 1
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"Verified {result['revisions']} revisions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
