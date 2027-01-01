# Reconcile stale mirror preferences and clarify uninitialized backup storage

## Goal

Keep the per-instance Duplicacy preferences workspace consistent with the
catalog `backup.targets` list by dropping retired `mirror_<i>` entries, and
replace the cryptic Duplicacy `The storage has not been initialized` failure
with an explicit, actionable error when a matching preference points at an
uninitialized storage.

## Context

- `scripts/instance_backup.py` derives
  `<control_dir>/duplicacy/<instance_id>/.duplicacy/preferences` from the
  catalog `backup.targets` list. `_ensure_primary_storage` rebuilds
  preferences only when no matching `default` entry exists, and
  `_ensure_mirror_storage` reconciles only the `mirror_<i>` names currently in
  use (`mirror_1..mirror_{N-1}`).
- Removing a trailing target therefore leaves retired `mirror_<i>` entries in
  preferences. Verified inert for Duplicacy commands that select a storage
  explicitly, but they break the "preferences are derived state" invariant and
  mislead manual `duplicacy` use.
- When a matching preference exists but the storage has no `config` (wiped
  directory, unmounted volume, stale workspace), `duplicacy init` is skipped
  and `duplicacy backup` exits 100 with `The storage has not been initialized`.
  `backup_instance.py` then prints `[backup] []` because no revision was
  created. This happened on production on 2027-01-01 when the empty primary
  directory kept matching preferences.
- Verified facts and probes: `research/preferences-reconcile-facts.md`.

## Requirements

- R1: On every snapshot attempt (`create_snapshot`), after primary preferences
  are ensured, remove managed mirror preference entries whose `name` matches
  `^mirror_[0-9]+$` and is not one of the current `mirror_1..mirror_{N-1}`
  positions. Keep `default`, current mirrors, and any non-managed entries.
  Rewrite preferences only when an entry was actually removed.
- R2: When a matching preference entry exists (`default` or `mirror_<i>`) and
  `duplicacy info <storage>` reports `The storage has not been initialized`,
  fail with an explicit `VerificationError` naming the storage label and path,
  the preferences file path, and the remediation (restore the storage or remove
  the stale preference entry to re-initialize). Do not auto re-initialize
  (revision-number collisions with surviving mirrors; encrypted storages would
  lose their keys).
- R3: Preserve existing contracts: primary failure stays fatal
  (`primary_failed=True`, CLI exit `1`), mirror failures stay recorded
  `SnapshotFailure`s honoring `require_all`, new/changed targets still
  auto-initialize via `init`/`add`, leases, filters, exit codes, and read-only
  `verify_backup.py` behavior are unchanged.
- R4: Update `.trellis/spec/backend/deployment-backup.md` and the snapshots
  section of `docs/INSTANCE-SOP.md` to document stale-mirror reconciliation,
  the uninitialized-storage error, and target-removal semantics (catalog edit;
  storage data is never deleted by tooling).
- R5: Add unit tests (mocked Duplicacy) and one live Duplicacy test covering
  stale-mirror cleanup, zero-mirror cleanup, uninitialized primary error, and
  uninitialized mirror failure; no production host or deployment state is
  modified by this task.

## Acceptance Criteria

- [ ] AC1: With preferences containing `default`, current `mirror_1`, stale
      `mirror_2`/`mirror_0`, and a non-managed entry, a successful snapshot
      leaves only `default`, `mirror_1`, and the non-managed entry; removing
      all mirrors leaves only `default`; no preferences rewrite happens when
      nothing is stale.
- [ ] AC2: A matching primary preference with an uninitialized storage fails
      the snapshot with a message containing `is not initialized` and the
      preferences path, without invoking `init` or `backup`. A matching mirror
      preference with an uninitialized storage records a mirror failure with
      the same clarity and honors `require_all`.
- [ ] AC3: `python -B -m unittest tests.test_instance_backup -v` and the
      related backup/lifecycle/restore/context suites pass, including the new
      live Duplicacy test.
- [ ] AC4: Spec and SOP describe the behavior; no catalog schema change or
      migration is introduced.

## Out of scope

- Automatic re-initialization or automatic recovery of wiped storages.
- Changing `backup_instance.py` output format or `verify_backup.py` behavior.
- Deleting storage data when a target is removed from the catalog.
- Production deployment or operator recovery execution.
