# Design: backup preference reconciliation and uninitialized-storage errors

## Boundary

All changes stay inside `scripts/instance_backup.py`, `tests/test_instance_backup.py`,
`.trellis/spec/backend/deployment-backup.md`, and `docs/INSTANCE-SOP.md`.
Catalog schema, `backup_policy.py`, `instance_context.py`, `backup_instance.py`,
`verify_backup.py`, leases, and restore code are unchanged.

## Constants and helpers (`scripts/instance_backup.py`)

- `UNINITIALIZED_STORAGE = "The storage has not been initialized"` — shared
  literal for the Duplicacy `info` sentinel; reuse it in `verify_storage` and
  `list_storage_revisions` (which currently inline the same string) and in the
  new helper.
- `MANAGED_MIRROR_NAME = re.compile(r"^mirror_[0-9]+$")` — matches only the
  mirror names this module generates.

### `_reconcile_mirror_preferences(pref_root, target_count)`

- Reads preferences via the existing `_read_preferences` (missing/invalid file
  yields `[]`, so nothing is written for a missing or unreadable file).
- Valid mirror names: `{f"mirror_{i}" for i in range(1, target_count)}` where
  `target_count = len(context.backup_bases)`.
- Drops entries whose `name` is a string matching `MANAGED_MIRROR_NAME` and is
  not in the valid set. Keeps `default`, current mirrors, and any non-managed
  entries (conservative: only the module's own mirror naming pattern is swept).
- Calls the existing atomic `_write_preferences` only when the kept list
  differs in length from the read list, so a clean workspace performs no write
  (existing tests assert `_write_preferences` is not called on clean runs).

### `_require_initialized_storage(binary, storage, pref_root, environment, label)`

- Runs `_run(binary, ["info", str(storage)], cwd=pref_root, environment=environment)`.
- If stdout contains `UNINITIALIZED_STORAGE`, raises `VerificationError`:
  `"{label} storage is not initialized: {storage}; matching preferences at
  {pref_root / '.duplicacy/preferences'} exist but the storage has no config
  (restore the storage or remove the stale preference entry to re-initialize)"`.
- Called only when a matching preference already existed and `init`/`add` was
  skipped. After a successful `init`/`add` the storage is initialized by
  definition, so no extra probe runs.
- Uses the same `environment` as the snapshot (password env injection already
  applied); no `-e` flag, so it never needs to decrypt storage config.

## Call-site changes

- `_ensure_primary_storage`: in the `expected is not None` branch, call
  `_require_initialized_storage(..., label="primary")` before
  `_write_filters`. The raised `VerificationError` is caught by
  `create_snapshot`'s primary `try` block and returned as a fatal
  `SnapshotFailure` with `primary_failed=True`, preserving `[backup] []` plus a
  clear error line.
- `_ensure_mirror_storage`: in the `matching is not None` branch, call
  `_require_initialized_storage(..., label=name)` (e.g. `mirror_1`). The error
  is caught by the mirror loop and recorded as a `SnapshotFailure`, honoring
  `require_all` exactly like other mirror errors.
- `create_snapshot`: after `_ensure_primary_storage` and before the freshness
  check, call `_reconcile_mirror_preferences(pref_root, len(context.backup_bases))`.
  Running it after primary ensure means a rebuilt preferences file is already
  clean, and running it before the mirror loop means stale names are gone even
  when the loop re-points in-range names or no mirror loop runs at all
  (`targets` length 1).

## Ordering and failure semantics

- Primary uninitialized error occurs before `list`/`cat` freshness checks and
  before `duplicacy backup`; no storage files are created or mutated by the
  probe (`duplicacy info` is read-only).
- Mirror uninitialized error occurs inside the mirror loop after the primary
  revision exists; primary path is still reported, mirror failure recorded.
- Cleanup happens on every snapshot attempt where primary preferences could be
  established; it is idempotent and independent of backup outcome.

## Alternatives rejected

- **Auto re-init when prefs match but storage is empty**: rejected. A fresh
  primary restarts revision numbering at 1 while surviving mirrors hold higher
  revisions; `duplicacy copy` then skips colliding revisions ("already exists
  at the destination storage"), silently failing to replicate. Encrypted
  storages also generate new keys on `init -e`, orphaning existing chunks.
- **Local `config` file existence check**: rejected. Remote storage URLs cannot
  be checked on the filesystem; `duplicacy info` is the uniform read-only probe
  already used by `verify_storage`.
- **Cleanup inside `_ensure_mirror_storage`**: rejected. The mirror loop does
  not run when `targets` has a single entry, so stale entries after removing
  every mirror would never be swept.
- **Sweeping all non-`default` entries**: rejected as broader than needed;
  only the module-generated `mirror_<i>` names are managed.

## Compatibility and rollout

- No catalog or preferences format change; no migration.
- Existing workspaces with retired `mirror_<i>` entries self-clean on the next
  successful snapshot attempt (primary preferences ensured first).
- Extra `duplicacy info` subprocess runs only for targets whose preferences
  already match (one per such target per snapshot attempt). Cold-start
  freshness checks pay one probe before `list`/`cat`; acceptable for a local
  metadata check.
- Rollback: revert the commit; no persisted state migration to undo. The only
  state change is removing stale preferences entries, which are derived from
  the catalog and harmless if left in place.

## Test design

- Unit (`InstanceBackupTests`, mocked `_run`):
  - stale cleanup keeps `default`, current `mirror_1`, and non-managed entry;
    removes `mirror_0`/`mirror_2`; no `add` for matching mirror.
  - single-target context removes `mirror_1`; no mirror commands run.
  - matching primary prefs + `info` returning uninitialized → fatal failure,
    clear message, no `init`/`backup` calls.
  - matching mirror prefs + `info` uninitialized for mirror only → optional
    mirror failure recorded; `require_all=True` fails the snapshot.
  - existing clean-run tests continue to assert no preferences rewrite.
- Live (`LiveDuplicacyBackupTests`, real binary):
  - backup with primary + mirror creates prefs `default`, `mirror_1`.
  - backup with primary-only target list removes `mirror_1` from prefs.
  - wipe primary directory, re-run backup → fatal failure with the explicit
    `primary storage is not initialized` message and empty paths.
