#!/usr/bin/env python3
"""Stateless CLI for direct Paper launches and offline instance operations."""

import argparse
import json
import sys
from pathlib import Path

from backup_policy import policy_document, policy_fingerprint, reject_backup_environment
from instance_context import load_deployment
from instance_lifecycle import preflight, run_instance
from instance_process import LeaseBusy, ProcessSafetyError
from verify_runtime import VerificationError

REPOSITORY = Path(__file__).resolve().parents[1]

WORLD_RETIRED = ("--world is retired; one instance now owns exactly one native save "
                 "(per-world per-instance). Select a whole instance instead: "
                 "serverctl.py run <ID> / --instance ID")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VerificationError(message)


def _reject_retired_world(argv):
    for argument in argv:
        if argument == "--world" or argument.startswith("--world="):
            raise VerificationError(WORLD_RETIRED)


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else list(argv)
    parser = Parser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list")
    run_command = commands.add_parser("run")
    run_command.add_argument("instance", nargs="?")
    run_command.add_argument("--check", dest="command_check", action="store_true")
    backup_command = commands.add_parser("backup")
    backup_command.add_argument("instance")
    restore_command = commands.add_parser("restore")
    restore_command.add_argument("instance")
    restore_command.add_argument("--revision", type=int)
    restore_command.add_argument("--target", dest="target_index", type=int, default=0)
    restore_command.add_argument("--to", dest="to_dir")
    restore_command.add_argument("--dry-run", dest="dry_run", action="store_true")
    restore_command.add_argument("--chunks", action="store_true")
    try:
        _reject_retired_world(arguments)
        args = parser.parse_args(arguments)
        deployment = load_deployment(REPOSITORY)
        if args.action != "list":
            reject_backup_environment()
        instance = getattr(args, "instance", None)
        if args.check or getattr(args, "command_check", False):
            if args.action != "run":
                raise VerificationError("--check supports run only")
            context = deployment.select(instance)
            preflight(context)
            result = {"code": 0, "message": "preflight passed", "instance": context.instance_id}
        elif args.action == "list":
            result = {"code": 0, "default_instance": deployment.default_instance,
                      "backup": policy_document(deployment.backup_policy),
                      "backup_resolved_targets": [str(path) for path in deployment.backup_bases],
                      "backup_policy_fingerprint": policy_fingerprint(deployment.backup_policy, deployment.backup_bases),
                      "instances": [{"id": name, "directory": str(context.data_dir),
                                     "version": context.minecraft_version, "managed": context.managed}
                                    for name, context in deployment.instances.items()]}
        elif args.action == "run":
            return run_instance(deployment, instance)
        elif args.action == "backup":
            from backup_instance import dispatch_backup

            result = dispatch_backup(deployment.select(instance, for_start=False))
        elif args.action == "restore":
            from instance_restore import dispatch_restore

            result = dispatch_restore(deployment.select(instance, for_start=False),
                                      revision=args.revision, target_index=args.target_index,
                                      to_dir=args.to_dir, dry_run=args.dry_run,
                                      chunks=args.chunks)
        else:
            raise VerificationError("unsupported action")
        print(json.dumps(result, ensure_ascii=False))
        return result["code"]
    except LeaseBusy as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3
    except (VerificationError, ProcessSafetyError, OSError, ValueError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
