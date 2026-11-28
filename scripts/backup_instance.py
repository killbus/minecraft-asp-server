"""Backup gateway: resolve registered raw paths and acquire one offline lease."""

import argparse
from dataclasses import replace
import os
from pathlib import Path
import sys

from instance_context import load_deployment, checked_path
from instance_guard import registered_context, owned_deployment_child
from instance_inspect import assert_no_foreign_game
from instance_legacy_backup import legacy_backup, _integer
from instance_process import Lease, LeaseBusy, ProcessSafetyError, root_lease_path, ensure_previous_exited
from verify_runtime import VerificationError

REPOSITORY = Path(__file__).absolute().parents[1]


def backup_selected(context, *, path_format="sh"):
    with Lease(root_lease_path(context.data_dir)) as lease:
        registered = registered_context(context.data_dir)
        if registered is not None and registered.deployment_id != context.deployment_id:
            raise VerificationError("instance belongs to a different deployment")
        ensure_previous_exited(context.data_dir / ".instance-control/launch.json")
        if context.managed:
            from instance_backup import capture_context_provenance, snapshot_request, create_snapshot
            # Ignore the verified owned A, while refusing unknown Paper activity.
            assert_no_foreign_game(owned=owned_deployment_child(context))
            from select_resource_pack import read_properties
            context = replace(context, world=read_properties(context.data_dir / "server.properties").get("level-name", "world"))
            argv = (context.java, *context.jvm_args, "-jar", "paper-server.jar")
            provenance = capture_context_provenance(context, generation=None, argv=argv,
                                                    implementation_revision="offline-observed")
            result = create_snapshot(snapshot_request(context, provenance),
                                     min_interval=_integer("BACKUP_MIN_INTERVAL", 0),
                                     keep=_integer("KEEP", 5),
                                     require_all=os.environ.get("BACKUP_REQUIRE_ALL") == "1")
            for path in result.paths:
                print(f"[backup] OK: {path}")
            for failure in result.failures:
                print(f"[backup] ERROR: {failure.message}", file=sys.stderr)
            return 0 if result.success else 1
        if os.environ.get("ALLOW_ONLINE") != "1":
            assert_no_foreign_game()
        return legacy_backup(context, lease, _integer("BACKUP_MIN_INTERVAL", 0), path_format=path_format)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("server_dir", nargs="?", type=Path)
    parser.add_argument("--instance")
    parser.add_argument("--path-format", choices=("sh", "cmd"), default="sh", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.server_dir is not None and args.instance is not None:
            raise VerificationError("select either --instance or a raw server directory")
        deployment = load_deployment(REPOSITORY)
        context = deployment.select(args.instance, for_start=False)
        if args.server_dir is not None:
            raw = checked_path(args.server_dir)
            registered = registered_context(raw)
            if registered is not None:
                context = registered
            elif context.managed:
                matches = [item for item in deployment.instances.values() if item.data_dir == raw]
                if len(matches) != 1:
                    raise VerificationError("raw directory is not a catalog instance")
                context = matches[0]
            else:
                context = replace(context, data_dir=raw)
        return backup_selected(context, path_format=args.path_format)
    except LeaseBusy as error:
        print(f"[backup] ERROR: {error}", file=sys.stderr)
        return 3
    except (VerificationError, ProcessSafetyError, OSError, ValueError) as error:
        print(f"[backup] ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
