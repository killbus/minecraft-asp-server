"""Stateless launch pipeline: exact preflight and a direct JVM handoff."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from backup_policy import reject_backup_environment
from instance_context import load_deployment, validate_policy_binding
from instance_process import Lease, deployment_lease_path, root_lease_path
from verify_runtime import VerificationError, read_lock, verify


class RuntimeFailure(RuntimeError):
    """A lifecycle operation failed without invalidating offline safety."""


def _runtime(context):
    failures = [f"{status}: {path}" for status, path, _ in
                verify(read_lock(context.runtime_lock_path), context.data_dir) if status != "OK"]
    if failures:
        raise VerificationError("installed runtime differs from its lock: " + "; ".join(failures))


def _java(context):
    try:
        # check=False is deliberate: the return code is inspected below.
        output = subprocess.run([context.java, "-version"], capture_output=True, text=True,
                                timeout=30, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise VerificationError(f"cannot inspect selected Java: {error}") from error
    match = re.search(r'version\s+"([0-9]+)(?:\.[0-9]+)*', output.stderr + output.stdout)
    if output.returncode or match is None:
        raise VerificationError("selected Java did not report a valid version")
    major = int(match[1])
    if major != context.java_major:
        raise VerificationError(f"selected Java major {major} differs from required {context.java_major}")


@dataclass(frozen=True)
class Prepared:
    context: object
    argv: tuple
    selected_properties: Path | None


def preflight(context):
    """Read-only runtime/Java/resource-pack/backup-target preflight."""
    from instance_backup import validate_backup_targets
    from select_resource_pack import select

    reject_backup_environment()
    _runtime(context)
    _java(context)
    _, _, _, projection = select(context.repository,
                                 check="resource_packs" in context.settings_document,
                                 server_dir=context.data_dir,
                                 settings_path=context.settings_path,
                                 output_path=context.generated_properties_path)
    validate_backup_targets(context)
    argv = [context.java, *context.jvm_args, "-jar", "paper-server.jar"]
    if projection is not None:
        argv.extend(("--config", str(projection)))
    return Prepared(context, tuple(argv), projection)


def _exec_or_run(argv, cwd, leases):
    if os.name != "nt":
        for lease in leases:
            lease.set_inheritable()
        sys.stdout.flush()
        sys.stderr.flush()
        os.chdir(cwd)
        os.execv(argv[0], list(argv))
    # check=False is deliberate: Paper's own exit code is propagated to the caller.
    completed = subprocess.run(list(argv), cwd=cwd, check=False)
    return completed.returncode


def run_instance(deployment, instance=None, *, executor=None) -> int:
    """Prepare one exact selection, then replace the process with Paper."""
    from instance_backup import create_snapshot
    from select_resource_pack import select

    reject_backup_environment()
    context = deployment.select(instance)
    with Lease(deployment_lease_path(context.control_dir)) as deployment_lease, \
            Lease(root_lease_path(context.data_dir)) as root_lease:
        fresh = load_deployment(deployment.repository, deployment.catalog_path)
        validate_policy_binding(deployment, fresh)
        context = fresh.select(instance)
        prepared = preflight(context)
        if context.backup_policy.cold_enabled:
            try:
                result = create_snapshot(context, operation="cold", **snapshot_kwargs(context))
                for failure in result.failures:
                    primary = failure.target == context.backup_bases[0]
                    if primary or (not result.success and not result.paths):
                        print(f"WARN: pre-start primary backup failed: {failure.message}; "
                              "starting the server anyway.", flush=True)
                    else:
                        print(f"WARN: optional snapshot mirror: {failure.message}", flush=True)
            except (OSError, RuntimeFailure, ValueError, VerificationError) as error:
                print(f"WARN: pre-start primary backup failed: {error}; starting the server anyway.",
                      flush=True)
        # Mutating refresh of the projection from canonical server.properties.
        # check=False makes select() actually write the file; preflight already
        # ran read-only and put --config <projection> into the prepared argv.
        select(context.repository, check=False,
               server_dir=context.data_dir,
               settings_path=context.settings_path,
               output_path=context.generated_properties_path)
        if executor is not None:
            return executor(prepared.argv, context.data_dir, (deployment_lease, root_lease))
        return _exec_or_run(prepared.argv, context.data_dir, (deployment_lease, root_lease))


def snapshot_kwargs(context):
    return {"min_interval": context.backup_policy.cold_min_interval_minutes,
            "retention": context.backup_policy.retention,
            "require_all": context.backup_policy.require_all}
