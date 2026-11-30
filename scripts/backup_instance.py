"""One manual backup dispatcher for CLI, wrappers and declared raw roots."""

import argparse
from dataclasses import replace
from pathlib import Path
import sys

from backup_policy import reject_backup_environment
from instance_context import (load_deployment, checked_path, validate_sources,
                              validate_policy_binding)
from instance_guard import declared_context, registered_context, identity_for
from instance_process import (Lease, LeaseBusy, ProcessSafetyError, root_lease_path,
                              deployment_lease_path)
from verify_runtime import VerificationError
from tooling_provenance import capture_tooling, validate_tooling_current

REPOSITORY = Path(__file__).absolute().parents[1]


def _fresh_manual_context(context):
    fresh = load_deployment(context.repository, context.catalog_path)
    validate_policy_binding(context, fresh)
    current = fresh.select(context.instance_id, for_start=False)
    if (identity_for(current) != identity_for(context) or
            current.catalog_instance != context.catalog_instance or
            current.profile_sha256 != context.profile_sha256 or
            current.entry != context.entry or current.timeouts != context.timeouts or
            current.protected_paths != context.protected_paths or current.catalog_layout != context.catalog_layout):
        raise VerificationError("instance declaration changed; restart the owner before manual backup")
    registered = registered_context(current.data_dir)
    if registered is None:
        raise VerificationError("manual backup requires an instance adopted offline with serverctl adopt")
    if identity_for(registered) != identity_for(current):
        raise VerificationError("instance registration changed during backup")
    from select_resource_pack import read_properties
    return replace(current, world=read_properties(current.data_dir / "server.properties").get("level-name", "world"))


def perform_offline_backup(context, root_lease, deployment_lease, *, tooling=None):
    """Internal copy capability: both canonical leases must already be held."""
    reject_backup_environment()
    for lease, expected in ((root_lease, root_lease_path(context.data_dir)),
                            (deployment_lease, deployment_lease_path(context.control_dir))):
        if not isinstance(lease, Lease) or not lease.held or lease.path != expected:
            raise VerificationError("manual backup requires held deployment and selected root leases")
    tooling = capture_tooling(context.repository) if tooling is None else validate_tooling_current(context.repository, tooling)
    current = _fresh_manual_context(context)
    from instance_backup import capture_context_provenance, snapshot_request, create_snapshot
    argv = (current.java, *current.jvm_args, "-jar", "paper-server.jar", "--world", current.world)
    provenance = capture_context_provenance(current, generation=None, argv=argv,
                                            implementation_revision=tooling.revision, tooling=tooling)

    def unchanged_sources():
        validate_tooling_current(current.repository, tooling)
        validate_sources(current)
        observed = capture_context_provenance(current, generation=None, argv=argv,
                                              implementation_revision=tooling.revision, tooling=tooling)
        if observed.files != provenance.files:
            raise VerificationError("manual backup source bytes changed after capture")

    return create_snapshot(snapshot_request(current, provenance, operation="manual", source_check=unchanged_sources))


def dispatch_backup(context):
    reject_backup_environment()
    tooling = capture_tooling(context.repository)
    # A racing start either gets this lease first (busy), or waits until copy/prune ends.
    with Lease(deployment_lease_path(context.control_dir)) as deployment_lease:
        with Lease(root_lease_path(context.data_dir)) as root_lease:
            result = perform_offline_backup(context, root_lease, deployment_lease, tooling=tooling)
    return {"code": 0 if result.success else 1, "message": [str(path) for path in result.paths],
            "failures": [failure.message for failure in result.failures]}


def backup_selected(context, *, path_format="sh"):
    result = dispatch_backup(context)
    for message in result.get("failures", []):
        print(f"[backup] ERROR: {message}", file=sys.stderr)
    print(f"[backup] {result.get('message', '')}")
    return result["code"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("server_dir", nargs="?", type=Path)
    parser.add_argument("--instance")
    parser.add_argument("--path-format", choices=("sh", "cmd"), default="sh", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        reject_backup_environment()
        if args.server_dir is not None and args.instance is not None:
            raise VerificationError("select either --instance or a raw server directory")
        if args.server_dir is not None:
            context = declared_context(checked_path(args.server_dir), REPOSITORY)
        else:
            context = load_deployment(REPOSITORY).select(args.instance, for_start=False)
        return backup_selected(context, path_format=args.path_format)
    except LeaseBusy as error:
        print(f"[backup] ERROR: {error}", file=sys.stderr)
        return 3
    except (VerificationError, ProcessSafetyError, OSError, ValueError, KeyError) as error:
        print(f"[backup] ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
