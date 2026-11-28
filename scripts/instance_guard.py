"""Canonical instance registration and offline writer exclusion.

An identity marker is a binding, never permission to adopt a running process.
Read-only tools do not create locks or identity markers.
"""

from contextlib import contextmanager
import json
import os
from pathlib import Path

from safe_paths import checked_path
from verify_runtime import VerificationError, unique_json_object
from instance_process import (Lease, ensure_previous_exited, root_lease_path,
                              deployment_lease_path, atomic_json, alive)


def marker_path(root):
    return checked_path(Path(root) / ".instance-control/identity.json", directory=False)


def _refuse_registered_ancestor(root):
    """A nested raw root cannot acquire a different lease inside an instance."""
    for ancestor in Path(root).parents:
        if marker_path(ancestor).exists():
            raise VerificationError(f"raw directory is inside a registered instance; use its root: {ancestor}")


def identity_for(context):
    return {
        "schema_version": 1,
        "deployment_id": context.deployment_id,
        "instance_id": context.instance_id,
        "repository": str(context.repository),
        "data_dir": str(context.data_dir),
        "control_dir": str(context.control_dir),
        "catalog_path": str(context.catalog_path) if context.catalog_path is not None else None,
    }


def registered_context(root):
    """Resolve a marked raw directory through its original catalog, or refuse."""
    root = checked_path(root)
    _refuse_registered_ancestor(root)
    marker = marker_path(root)
    if not marker.exists():
        return None
    try:
        record = json.loads(marker.read_text(encoding="utf-8"), object_pairs_hook=unique_json_object)
        keys = {"schema_version", "deployment_id", "instance_id", "repository", "data_dir",
                "control_dir", "catalog_path"}
        if not isinstance(record, dict) or set(record) != keys or type(record["schema_version"]) is not int or record["schema_version"] != 1:
            raise VerificationError("invalid instance identity marker")
        from instance_context import load_deployment
        deployment = load_deployment(Path(record["repository"]), catalog_path=record["catalog_path"])
        context = deployment.select(record["instance_id"], for_start=False)
        if root != context.data_dir or record != identity_for(context):
            raise VerificationError("instance identity does not match its declared context; explicit offline adoption required")
        return context
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise VerificationError(f"cannot resolve registered instance at {root}: {error}") from error


def declared_context(root, repository=None):
    """Resolve a registered origin or exactly one explicit unmarked declaration."""
    root = checked_path(root)
    registered = registered_context(root)
    if registered is not None:
        return registered
    from instance_context import load_deployment
    repository = Path(repository) if repository is not None else Path(__file__).absolute().parents[1]
    deployment = load_deployment(repository)
    matches = [context for context in deployment.instances.values() if context.data_dir == root]
    if len(matches) != 1:
        raise VerificationError("raw directory must be exactly one declared catalog v2 instance; nested and undeclared roots refuse")
    return matches[0]


def bind_identity(context):
    """Called only with the root lease held after proving the instance offline."""
    _refuse_registered_ancestor(context.data_dir)
    marker = marker_path(context.data_dir)
    if marker.exists():
        existing = registered_context(context.data_dir)
        if identity_for(existing) != identity_for(context):
            raise VerificationError("instance already belongs to a different deployment")
        return
    marker.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(identity_for(context), indent=2) + "\n").encode("utf-8")
    # Exclusive creation prevents an identity being replaced through another checkout.
    with marker.open("xb") as stream:
        os.chmod(marker, 0o600)
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def adopt_context(context):
    """Explicit offline registration, including the exact implicit-legacy adapter."""
    if not context.managed:
        raise VerificationError("adoption requires settings/instances.json")
    _refuse_registered_ancestor(context.data_dir)
    from instance_context import load_deployment, read_json
    from instance_inspect import assert_no_foreign_game
    from instance_private import private_directory
    from uuid import uuid5, NAMESPACE_URL
    with Lease(deployment_lease_path(context.control_dir)), Lease(root_lease_path(context.data_dir)):
        assert_no_foreign_game()
        ensure_previous_exited(context.control_dir / "launch.json")
        ensure_previous_exited(context.data_dir / ".instance-control/launch.json")
        current = load_deployment(context.repository).select(context.instance_id, for_start=False)
        if identity_for(current) != identity_for(context):
            raise VerificationError("catalog changed during adoption")
        marker = marker_path(context.data_dir)
        expected = identity_for(context)
        if marker.exists():
            previous = read_json(marker)
            if previous == expected:
                return
            implicit = dict(expected, deployment_id=str(uuid5(NAMESPACE_URL, context.repository.as_posix().casefold())),
                            catalog_path=None, control_dir=str(context.repository / "var/instance-control"))
            if (context.instance_id != "legacy" or context.data_dir != context.repository / "server"
                    or context.profile_path is not None or previous != implicit):
                raise VerificationError("refusing adoption of another deployment's identity")
            ensure_previous_exited(Path(previous["control_dir"]) / "launch.json")
        private_directory(marker.parent)
        atomic_json(marker, expected)


def owned_deployment_child(context):
    """Allow another owned instance while still refusing unknown game processes."""
    from instance_context import read_json
    state_path = context.control_dir / "state.json"
    if not state_path.exists():
        return None
    state = read_json(state_path)
    identity = state.get("child")
    if identity is not None and alive(identity) and alive(state.get("owner")):
        return identity
    return None


@contextmanager
def offline_writer(root, *, runtime_lock=None, config_dir=None, config_lock=None, settings=None, repository=None):
    """Lease only declared roots, including pre-admission offline preparation."""
    from backup_policy import reject_backup_environment
    reject_backup_environment()
    root = checked_path(root)
    _refuse_registered_ancestor(root)
    selected = declared_context(root, repository)
    with Lease(root_lease_path(root)):
        context = declared_context(root, repository)
        if identity_for(context) != identity_for(selected) or context.catalog_instance != selected.catalog_instance:
            raise VerificationError("instance declaration changed before offline write")
        from instance_inspect import assert_no_foreign_game
        assert_no_foreign_game(owned=owned_deployment_child(context))
        ensure_previous_exited(root / ".instance-control/launch.json")
        validate_selected_paths(context, runtime_lock=runtime_lock, config_dir=config_dir,
                                config_lock=config_lock, settings=settings)
        yield context


def validate_selected_paths(context, *, runtime_lock=None, config_dir=None, config_lock=None, settings=None):
    """Bind raw writers and read-only previews to the same declared source paths."""
    if (config_dir is not None or config_lock is not None) and settings is None:
        raise VerificationError(f"declared instance requires its selected settings: {context.settings_path}")
    for provided, expected, label in (
        (runtime_lock, context.runtime_lock_path, "runtime lock"),
        (config_dir, context.config_dir, "config directory"),
        (config_lock, context.config_lock_path, "config lock"),
        (settings, context.settings_path, "settings"),
    ):
        if provided is not None and checked_path(provided, directory=label == "config directory") != expected:
            raise VerificationError(f"declared instance requires its selected {label}: {expected}")
