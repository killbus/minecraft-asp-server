"""Canonical declared roots and offline writer exclusion."""

from contextlib import contextmanager
from pathlib import Path

from backup_policy import reject_backup_environment
from instance_process import Lease, root_lease_path
from safe_paths import checked_path
from verify_runtime import VerificationError


def declared_context(root, repository=None):
    """Resolve exactly one explicitly declared catalog v2 root."""
    root = checked_path(root)
    from instance_context import load_deployment
    repository = Path(repository) if repository is not None else Path(__file__).absolute().parents[1]
    deployment = load_deployment(repository)
    for context in deployment.instances.values():
        if context.data_dir != root and root.is_relative_to(context.data_dir):
            raise VerificationError(f"raw directory is inside a declared instance; use its root: {context.data_dir}")
    matches = [context for context in deployment.instances.values() if context.data_dir == root]
    if len(matches) != 1:
        raise VerificationError("raw directory must be exactly one declared catalog v2 instance; nested and undeclared roots refuse")
    return matches[0]


@contextmanager
def offline_writer(root, *, runtime_lock=None, config_dir=None, config_lock=None, settings=None, repository=None):
    """Lease only declared roots, including offline preparation."""
    reject_backup_environment()
    root = checked_path(root)
    selected = declared_context(root, repository)
    with Lease(root_lease_path(root)):
        context = declared_context(root, repository)
        if any(getattr(context, name) != getattr(selected, name) for name in (
                "deployment_id", "instance_id", "data_dir", "catalog_instance")):
            raise VerificationError("instance declaration changed before offline write")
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
