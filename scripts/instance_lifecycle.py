"""Stateless launch pipeline: exact preflight and a direct JVM handoff."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys

from instance_context import load_deployment, validate_policy_binding
from backup_policy import reject_backup_environment, snapshot_options
from instance_guard import bind_identity, registered_context
from instance_process import (Lease, ProcessSafetyError, deployment_lease_path,
                              root_lease_path)
from verify_runtime import VerificationError, read_lock, verify
from tooling_provenance import capture_tooling, validate_tooling_current


class RuntimeFailure(RuntimeError):
    """A lifecycle operation failed without invalidating offline safety."""


def _runtime(context):
    failures = [f"{status}: {path}" for status, path, _ in
                verify(read_lock(context.runtime_lock_path), context.data_dir) if status != "OK"]
    if failures:
        raise VerificationError("installed runtime differs from its lock: " + "; ".join(failures))


def _java(context):
    try:
        output = subprocess.run([context.java, "-version"], capture_output=True, text=True,
                                timeout=30, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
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
    critical: str | None
    provenance: object | None
    selected_properties: Path | None


def preflight(context, *, tooling=None):
    """Read-only exact runtime/config/save/Java/backup preflight."""
    from instance_backup import capture_context_provenance, snapshot_request, validate_request
    from paper_profile import validate_semantics
    from select_resource_pack import select

    reject_backup_environment()
    tooling = capture_tooling(context.repository) if tooling is None else validate_tooling_current(context.repository, tooling)
    registered = registered_context(context.data_dir)
    if registered is None or (registered.deployment_id, registered.instance_id) != (context.deployment_id, context.instance_id):
        raise VerificationError("catalog instance must be adopted offline with serverctl adopt before startup")
    _runtime(context)
    _java(context)
    critical = validate_semantics(context).critical_sha256
    _, _, _, projection = select(context.repository,
                                 context.world if context.explicit_world or "resource_packs" in context.settings_document else None,
                                 check=True,
                                 server_dir=context.data_dir,
                                 settings_path=context.settings_path,
                                 output_path=context.generated_properties_path)
    argv = [context.java, *context.jvm_args, "-jar", "paper-server.jar"]
    if context.world is not None:
        argv.extend(("--world", context.world))
    if projection is not None:
        argv.extend(("--config", str(projection)))
    provenance = capture_context_provenance(context, generation=None, argv=argv,
                                            implementation_revision=tooling.revision, tooling=tooling)
    validate_request(snapshot_request(context, provenance))
    return Prepared(context, tuple(argv), critical, provenance, projection)


def _exec_or_run(argv, cwd, leases):
    if os.name != "nt":
        for lease in leases:
            lease.set_inheritable()
        sys.stdout.flush()
        sys.stderr.flush()
        os.chdir(cwd)
        os.execv(argv[0], list(argv))
    completed = subprocess.run(list(argv), cwd=cwd)
    return completed.returncode


def run_instance(deployment, instance=None, world=None, *, executor=None):
    """Prepare one exact selection, then replace the process with Paper."""
    from instance_backup import capture_context_provenance, create_snapshot, snapshot_request
    from select_resource_pack import select

    reject_backup_environment()
    tooling = capture_tooling(deployment.repository)
    context = deployment.select(instance, world)
    with Lease(deployment_lease_path(context.control_dir)) as deployment_lease:
        with Lease(root_lease_path(context.data_dir)) as root_lease:
            fresh = load_deployment(deployment.repository, deployment.catalog_path)
            validate_policy_binding(deployment, fresh)
            context = fresh.select(instance, world)
            prepared = preflight(context, tooling=tooling)
            if context.backup_policy.cold_enabled:
                try:
                    provenance = capture_context_provenance(context, generation=None, argv=prepared.argv,
                                                            implementation_revision=tooling.revision, tooling=tooling)
                    result = create_snapshot(snapshot_request(context, provenance, operation="cold"),
                                             **snapshot_options(context.backup_policy, "cold"))
                    for failure in result.failures:
                        print(f"WARN: optional snapshot mirror: {failure.message}", flush=True)
                    if not result.success:
                        raise RuntimeFailure("snapshot failed: " + "; ".join(item.message for item in result.failures))
                except (OSError, RuntimeFailure) as error:
                    print(f"WARN: pre-start backup failed: {error}; starting the server anyway.", flush=True)
            select(context.repository,
                   context.world if context.explicit_world or "resource_packs" in context.settings_document else None,
                   check=False,
                   server_dir=context.data_dir,
                   settings_path=context.settings_path,
                   output_path=context.generated_properties_path)
            bind_identity(context)
            if executor is not None:
                return executor(prepared.argv, context.data_dir, (deployment_lease, root_lease))
            return _exec_or_run(prepared.argv, context.data_dir, (deployment_lease, root_lease))
