# Implementation plan

## Steps

1. `scripts/instance_backup.py`
   - Add `UNINITIALIZED_STORAGE` and `MANAGED_MIRROR_NAME` constants.
   - Reuse `UNINITIALIZED_STORAGE` in `verify_storage` and
     `list_storage_revisions`.
   - Add `_reconcile_mirror_preferences(pref_root, target_count)`.
   - Add `_require_initialized_storage(binary, storage, pref_root, environment, label)`.
   - Call `_require_initialized_storage` in `_ensure_primary_storage`
     (`expected is not None`) and `_ensure_mirror_storage`
     (`matching is not None`).
   - Call `_reconcile_mirror_preferences(pref_root, len(context.backup_bases))`
     in `create_snapshot` right after `_ensure_primary_storage`.
2. `tests/test_instance_backup.py`
   - Add unit tests for stale mirror cleanup (with mirror, and primary-only),
     uninitialized primary error, and uninitialized mirror failure/require_all.
   - Add live Duplicacy test for stale mirror reconciliation and uninitialized
     primary error.
3. Validation
   - `python -B -m unittest tests.test_instance_backup -v`
   - `python -B -m unittest tests.test_deployment_backup_policy tests.test_instance_restore tests.test_instance_lifecycle tests.test_instance_context tests.test_removed_admission -v`
   - `ruff check scripts/instance_backup.py tests/test_instance_backup.py` (if ruff is installed)
   - `python ./.trellis/scripts/task.py validate .trellis/tasks/01-02-backup-preference-reconcile`
4. Documentation
   - `.trellis/spec/backend/deployment-backup.md`: contracts (preference
     reconciliation + uninitialized-storage probe), error matrix rows, tests
     required, wrong/correct entries.
   - `docs/INSTANCE-SOP.md` snapshots section: target removal/reconciliation
     semantics and the uninitialized-storage failure behavior.
5. Review gate
   - Inspect `git diff` for scope: only the four files above plus task
     artifacts.
   - Confirm no production host, catalog, preferences, or storage was modified.
6. Commit (Phase 3.4) after check passes; archive task after completion.

## Rollback points

- Code change is self-contained in `scripts/instance_backup.py`; revert the
  commit restores prior behavior. Preferences entries removed by cleanup are
  derived from catalog targets and can be re-added by the next snapshot.
