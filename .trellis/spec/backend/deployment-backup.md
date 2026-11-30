# Deployment backup policy and offline snapshots

## 1. Scope / Trigger

Applies to catalog v2 backup policy decoding, thin native offline snapshot
creation and retention (`scripts/instance_backup.py`), manual backup dispatch
(`scripts/backup_instance.py`, `scripts/backup.sh`, `scripts/backup.cmd`),
cold-start backup in `scripts/instance_lifecycle.py`, and read-only snapshot
integrity verification (`scripts/verify_backup.py`).
[instance-lifecycle.md](instance-lifecycle.md) defines OS `Lease` ownership.
Heavy layout6 provenance/recovery3/tooling-hashing (`backup_recovery.py`,
`tooling_provenance.py`, `OWNER.json`, `snapshot.json`, `provenance/`) and the
standalone historical verifier (`legacy_backup.py`) are retired.

## 2. Signatures

```text
python -B scripts/serverctl.py backup INSTANCE
scripts/backup.sh [SERVER_DIR] [--instance ID]
scripts/backup.cmd [SERVER_DIR] [--instance ID]
python -B scripts/verify_backup.py SNAPSHOT [--json]

decode_backup_policy(document) -> frozen BackupPolicy
policy_document(policy) -> dict
policy_fingerprint(policy, bases) -> str
snapshot_options(policy, operation) -> dict
validate_policy_binding(previous, current)
validate_backup_targets(context) -> None
create_snapshot(context, *, operation="manual", min_interval=None, keep=None, require_all=None, required=None) -> SnapshotResult
verify_snapshot(snapshot) -> dict
dispatch_backup(context) -> dict
perform_offline_backup(context, root_lease, deployment_lease) -> SnapshotResult
```

Raw directory and instance ID are mutually exclusive. Internal manual copying
requires both actually held canonical `Lease` objects. `verify_backup.py` is
read-only, creates no locks, and exits `0` for valid snapshots, `1` for invalid
snapshots, and `2` for bad arguments. All modules use Python 3.11+ standard
library only.

## 3. Contracts

Catalog v2 retains the existing top-level `backup` member for zero-migration
compatibility:

```json
{
  "backup": {
    "targets": ["backups"],
    "keep": 5,
    "require_all": false,
    "cold_start": {"enabled": true, "min_interval_minutes": 60}
  }
}
```

All fields and exact nested keys are mandatory. `keep` is integer >=1,
`min_interval_minutes` is integer >=0 (booleans are not integers). `targets`
are nonempty ordered literal paths without controls, environment/template
references or duplicate aliases. Resolve relative targets from repository root
once and reject overlap/nesting with `data_dir` and all `protected_paths` via
`safe_paths.py`.

Nonempty retired environment overrides (`KEEP`, `BACKUP_REQUIRE_ALL`,
`BACKUP_MIN_INTERVAL`, `ASP_SKIP_BACKUP`, `ALLOW_ONLINE`, `SETTINGS_DIR`,
`BACKUP_ROOT`, `BACKUP_TARGETS`) refuse mutations, including `0`. Instance
settings permit `schema_version: 1`, `values`, and optional `resource_packs`
only; any `backup` member refuses.

Snapshot layout under `<base>/<instance_id>/<YYYYMMDD-HHMMSS-ffffff>/`:
- `data/`: regular-file copy of `context.data_dir` (excluding top-level
  `.instance-control` and `.tmp`, preserving empty subdirectories). Directories
  are validated via `checked_path` + `S_ISDIR` (never `st_nlink == 1`, because
  POSIX directories have `st_nlink >= 2`); regular files are validated via
  `checked_path` + `S_ISREG` + `st_nlink == 1` (rejecting symlinks, junctions,
  hardlinks, and special files).
- `manifest.sha256`: sorted `<64-hex-sha256>  data/<posix-relpath>\n` lines
  computed while streaming file bytes, flushed and `fsync`ed.
- `COMPLETE`: empty regular file written last and `fsync`ed before atomically
  renaming `<staging>` into `<base>/<instance_id>/<timestamp>`.

Target semantics and retention:
- First target (`bases[0]`) is primary; remaining targets (`bases[1:]`) are
  mirrors. Staging errors (`OSError`, `ValueError`, `VerificationError`) clean
  up only the current operation's partial staging directory and are recorded as
  per-target `SnapshotFailure(target, message)` inside `SnapshotResult`.
- Primary failure fails `SnapshotResult.success`; optional mirror failures warn
  unless `require_all=True`.
- Cold-start freshness (`min_interval > 0`) scans only `<YYYYMMDD-HHMMSS-ffffff>`
  directories under `<primary>/<instance_id>/` containing regular file
  `COMPLETE`; if the newest is within `min_interval` minutes, returns
  `SnapshotResult(paths=(), failures=(), skipped=True)`.
- Pruning deletes only oldest `<YYYYMMDD-HHMMSS-ffffff>` directories containing
  regular file `COMPLETE` beyond `keep`; unknown, historical, or incomplete
  directories stay untouched.

Manual dispatch (`backup_instance.dispatch_backup(context)`):
- Acquires deployment lease (`deployment.lock`) then selected root lease
  (`lease.lock`). If a running server holds either lease, raises `LeaseBusy`
  (CLI exit `3`).
- Reloads `load_deployment`, validates policy binding, selects
  `fresh.select(context.instance_id, for_start=False)` directly (without
  requiring `server.properties` or `identity.json`), and delegates to
  `instance_backup.create_snapshot(current, operation="manual")`.

Read-only verification (`verify_snapshot(snapshot)` / `verify_backup.py`):
- Requires safe directory `snapshot`, regular empty `COMPLETE`, regular
  `manifest.sha256`, and safe `data/` tree with no symlinks/junctions/special
  files or hardlinked regular files.
- Parses strict `<64-hex>  data/<relpath>` manifest entries (no duplicates or
  unsafe path components), requires manifest file set == actual `data/` file
  set, and verifies every file's streaming SHA-256 matches.

## 4. Validation & Error Matrix

| Input / event | Result |
| --- | --- |
| Missing/v1 catalog | Refuse before backup effects |
| Missing/unknown/duplicate policy keys or wrong native types | Refuse |
| Settings `backup` member or retired nonempty backup env var | Refuse |
| Running server or concurrent writer holds lease | `LeaseBusy`, CLI exit `3` |
| Backup target overlaps `data_dir` or protected paths | Refuse preflight |
| Symlink, junction, hardlinked regular file, or special file under `data_dir` | Recorded as `SnapshotFailure` for that target; staging cleaned up |
| Primary target fails | `SnapshotResult.success == False`, CLI exit `1` |
| Mirror fails with `require_all=False` | Warning; `SnapshotResult.success == True` if primary succeeded |
| Mirror fails with `require_all=True` | `SnapshotResult.success == False`, CLI exit `1` |
| Unknown/historical/incomplete dir under `<base>/<instance_id>/` | Preserved untouched during freshness check and pruning |
| Declared instance has `data_dir` without `server.properties` | Manual offline backup still succeeds |
| `verify_backup.py` sees missing `COMPLETE`, tampered/missing/extra file, or symlink | Return exit `1` (`{"verified": false, ...}` with `--json`) |

## 5. Good / Base / Bad Cases

- Base: catalog v2 declares `main`, one backup target, `keep: 5`, `cold_start`
  60 min.
- Good: `serverctl.py backup main` produces
  `<base>/main/<timestamp>/{data/,manifest.sha256,COMPLETE}` and
  `verify_backup.py` exits `0`; historical directories next to it remain
  untouched.
- Bad: checking `st_nlink != 1` on directories (breaks every POSIX directory).
- Bad: reading `server.properties` inside manual offline backup when
  `create_snapshot` does not consume `world`.

## 6. Tests Required

- `tests/test_instance_backup.py`: thin snapshot structure (`data/`,
  `manifest.sha256`, `COMPLETE`), `.instance-control`/`.tmp` exclusion,
  `verify_backup.py` valid/tampered/missing-`COMPLETE`/extra-file/symlink
  checks, `SnapshotFailure` on unsafe source (not escaping exception), primary
  vs mirror/`require_all`, `keep` pruning preserving unknown/historical dirs,
  and `cold_start.min_interval_minutes` skip.
- `tests/test_deployment_backup_policy.py`: strict policy schema/env refusal,
  `dispatch_backup` lease ordering, `LeaseBusy` exit `3`, and manual backup of
  a declared instance with `server.properties` absent (no `adopt` required).

## 7. Wrong vs Correct

Wrong: apply `metadata.st_nlink != 1` to walked directories.
Correct: check `checked_path` + `stat.S_ISDIR` for directories, and reserve
`stat.S_ISREG` + `st_nlink == 1` for regular files only.

Wrong: let staging `VerificationError` escape `create_snapshot` and abort
remaining mirrors.
Correct: clean up only the current staging directory and record
`SnapshotFailure(target, str(error))` inside `SnapshotResult`.
