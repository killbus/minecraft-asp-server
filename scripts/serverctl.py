#!/usr/bin/env python3
"""Stateless CLI for direct Paper launches and offline instance operations."""

import argparse
import json
from pathlib import Path
import sys

from instance_context import load_deployment
from backup_policy import policy_document, policy_fingerprint, reject_backup_environment
from instance_lifecycle import preflight, run_instance
from instance_process import LeaseBusy, ProcessSafetyError
from verify_runtime import VerificationError


REPOSITORY = Path(__file__).resolve().parents[1]


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VerificationError(message)


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list")
    for action in ("run", "adopt", "backup"):
        command = commands.add_parser(action)
        command.add_argument("instance", nargs="?" if action == "run" else None)
        if action == "run":
            command.add_argument("--world")
            command.add_argument("--check", dest="command_check", action="store_true")
    try:
        args = parser.parse_args(argv)
        deployment = load_deployment(REPOSITORY)
        if args.action != "list":
            reject_backup_environment()
        instance, world = getattr(args, "instance", None), getattr(args, "world", None)
        if args.check or getattr(args, "command_check", False):
            if args.action != "run":
                raise VerificationError("--check supports run only")
            context = deployment.select(instance, world)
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
            return run_instance(deployment, instance, world)
        elif args.action == "adopt":
            from instance_guard import adopt_context

            context = deployment.select(instance, for_start=False)
            adopt_context(context)
            result = {"code": 0, "message": "offline instance identity adopted", "instance": context.instance_id}
        elif args.action == "backup":
            from backup_instance import dispatch_backup

            result = dispatch_backup(deployment.select(instance, for_start=False))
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
