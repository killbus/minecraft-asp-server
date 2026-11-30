# Deployment backup policy and Duplicacy offline snapshots

## 1. Scope / Trigger

Applies to catalog v2 Duplicacy-native backup policy decoding (`scripts/backup_policy.py`),
mixed local/remote target resolution (`scripts/instance_context.py`), offline Duplicacy
snapshot, mirror copy, GFS pruning, and read-only storage verification
(`scripts/instance_backup.py`), manual backup dispatch (`scripts/backup_instance.py`,
`scripts/backup.sh`, `scripts/backup.cmd`), cold-start backup in
`scripts/instance_lifecycle.py`, and read-only storage verification CLI
(`scripts/verify_backup.py`).
[instance-lifecycle.md](instance-lifecycle.md) defines OS `Lease` ownership.
Legacy integer `backup.keep`, thin full-copy snapshots (`data/`, `manifest.sha256`,
`COMPLETE`), layout6 provenance/recovery3 (`backup_recovery.py`, `tooling_provenance.py`),
and `legacy_backup.py` are retired.

## 2. Signatures

```text
python -B scripts/serverctl.py backup INSTANCE
scripts/backup.sh [SERVER_DIR] [--instance ID]
scripts/backup.cmd [SERVER_DIR] [--instance ID]
python -B scripts/verify_backup.py --instance ID [--target INDEX] [--revision N] [--chunks] [--json]
python -B scripts/verify_backup.py STORAGE --id SNAPSHOT_ID [--revision N] [--chunks] [--password-env VAR] [--binary PATH] [--json]

is_remote_target(value) -> bool
decode_backup_policy(document) -> frozen BackupPolicy
policy_document(policy) -> dict
policy_fingerprint(policy, bases) -> str
snapshot_options(policy, operation) -> dict
validate_policy_binding(previous, current)
resolve_duplicacy_binary(policy=None, explicit_binary=None) -> str
validate_backup_targets(context) -> None
create_snapshot(context, *, operation="manual", min_interval=None, retention=None, require_all=None) -> SnapshotResult
verify_storage(storage, instance_id, *, binary=None, revision=None, chunks=False, password_env=None) -> dict
dispatch_backup(context) -> dict
perform_offline_backup(context, root_lease, deployment_lease) -> SnapshotResult
```

Raw directory and instance ID are mutually exclusive for manual backup. Internal
offline backup requires both actually held canonical `Lease` objects.
`verify_backup.py` is read-only, creates no OS locks, never mutates `control_dir`,
`data_dir`, or uninitialized storage directories, and exits `0` for valid storage,
`1` for verification failure, and `2` for invalid arguments or invalid catalog/target.
All Python modules use Python 3.11+ standard library only; Duplicacy CLI (3.x) is
invoked as an external native binary.

## 3. Contracts

Catalog v2 declares one deployment-level Duplicacy-native `backup` member:

```json
{
  "backup": {
    "targets": ["backups/duplicacy"],
    "retention": ["0:180", "7:30", "1:7"],
    "require_all": false,
    "cold_start": {"enabled": true, "min_interval_minutes": 60},
    "password": "env:DUPLICACY_PASSWORD",
    "zstd": true,
    "binary": "/usr/local/bin/duplicacy",
    "exclude": ["e:^custom-scratch/"]
  }
}
```

Policy validation (`scripts/backup_policy.py`, 100% pure — no disk or secret env reads):
- Required keys: `targets`, `retention`, `require_all`, `cold_start`.
- Optional keys: `password` (`env:NAME`, never `null`/empty/plaintext), `zstd` (bool,
  default `true`), `binary` (non-empty literal path, default `None`), `exclude` (list
  of non-empty filter lines without control chars/newlines, default `()`).
- Legacy `keep` is explicitly rejected with a migration error directing operators to
  GFS `retention` and dedicated Duplicacy targets.
- `targets` is a nonempty ordered list of local filesystem paths and/or remote Duplicacy
  storage URLs (`^[a-z][a-z0-9+.-]*://`). `file://` URLs, inline URL passwords
  (`user:pass@host`), whitespace in remote URLs, template tokens (`${`, `<`, `>`),
  `env:` references, control chars, and case-folded duplicates are rejected.
- Local targets resolve once from repository root in `instance_context._backup_bases`
  and reject overlap with `data_dir`, all `protected_paths`, and other local targets.
  Remote URLs are kept verbatim. `InstanceContext.backup_targets == backup_bases`;
  instances share storage and isolate snapshots by snapshot ID (`instance_id`).
- `retention` is a nonempty list of unique `"<n>:<m>"` strings (`n >= 0`, `m >= 0`)
  passed to `duplicacy prune -keep <n:m>`.
- `snapshot_options(policy, operation)` accepts `"cold"` or `"manual"` only and returns
  `{"retention", "require_all", "min_interval"}`.
- Nonempty retired environment overrides (`KEEP`, `BACKUP_REQUIRE_ALL`,
  `BACKUP_MIN_INTERVAL`, `ASP_SKIP_BACKUP`, `ALLOW_ONLINE`, `SETTINGS_DIR`,
  `BACKUP_ROOT`, `BACKUP_TARGETS`) refuse mutations, including `0`. Instance settings
  forbid any `backup` member.

Externalized workspace and state-only filtering (`scripts/instance_backup.py`):
- Preference directory lives under `<control_dir>/duplicacy/<instance_id>/.duplicacy/`
  initialized with `duplicacy init [-e] -repository <data_dir> [-zstd] <instance_id> <primary>`
  and `duplicacy set -no-save-password`. Zero `.duplicacy` files are created in `data_dir`.
- Managed `.duplicacy/filters` always writes `DEFAULT_FILTERS` plus `policy.exclude`:
  `e:^\.instance-control/`, `e:^\.tmp/`, `e:^logs/`, `e:^crash-reports/`, `e:^cache/`,
  `e:^libraries/`, `e:^versions/`, `e:^paper-server\.jar$`, `e:^plugins/[^/]+\.jar$`.
  Runtime JARs remain reproducible via `install_runtime.py` + `runtime.lock.json`.
- Non-excluded source entries under `data_dir` are validated before invoking Duplicacy:
  directories via `checked_path` + `S_ISDIR`, regular files via `checked_path` + `S_ISREG`
  + `st_nlink == 1`. Violations return `SnapshotFailure` inside `SnapshotResult`.
- Subprocesses always run with `stdin=subprocess.DEVNULL` and stripped ambient
  `DUPLICACY_*PASSWORD` variables; when `policy.password` is `"env:VAR"`, the secret is
  injected into `DUPLICACY_PASSWORD` and `DUPLICACY_MIRROR_<i>_PASSWORD` only in the
  child environment and never written to disk or error messages.

Target semantics, cold freshness, and retention:
- Cold-start freshness (`min_interval > 0`) queries `duplicacy list -id <id> -storage default`
  for the max revision and parses the multi-line JSON from `duplicacy cat -id <id> -r <rev>`
  for exact UTC epoch `end_time`; if within `min_interval` minutes, returns
  `SnapshotResult(paths=(), failures=(), skipped=True, revision=latest)`.
- Primary target (`backup_bases[0]`, storage `"default"`) runs `duplicacy backup` then
  `duplicacy prune -id <id> -storage default -keep ...` and records
  `"<primary>#<instance_id>@r<revision>"` in `SnapshotResult.paths`. Primary failure
  aborts immediately before mirrors.
- Mirror targets (`backup_bases[1:]`, storage `"mirror_<i>"`) attach via
  `duplicacy add [-e] -copy default -bit-identical mirror_<i> <id> <mirror>`,
  `set -storage mirror_<i> -no-save-password`, `duplicacy copy -from default -to mirror_<i> -id <id>`,
  and `duplicacy prune -id <id> -storage mirror_<i> -keep ...`. Mirror failures warn
  unless `require_all=True`.
- `dispatch_backup(context)` acquires `deployment.lock` then `.instance-control/lease.lock`
  and returns `{"code": 0|1, "message": list(result.paths), "failures": [...], "revision": result.revision}`.

Read-only verification (`verify_storage` / `verify_backup.py`):
- Verifies local storage directory exists, runs `duplicacy info <storage>` (and `info -e`
  when encrypted) to confirm the storage is already initialized before attaching from a
  disposable `tempfile.TemporaryDirectory()`, runs `duplicacy check -id <id>` (with
  optional `-r <rev>` and `-chunks`), and requires `revisions >= 1`.

## 4. Validation & Error Matrix

| Input / event | Result |
| --- | --- |
| Missing/v1 catalog or legacy `backup.keep` | Refuse with migration error |
| Missing/unknown/duplicate policy keys, invalid `retention`, `file://`, inline URL password, or non-`env:NAME` password | Refuse (`VerificationError`) |
| Settings `backup` member or retired nonempty backup env var | Refuse |
| Running server or concurrent writer holds lease | `LeaseBusy`, CLI exit `3` |
| Missing `duplicacy` binary or local backup target overlaps `data_dir`/`protected_paths` | Refuse preflight |
| Symlink, junction, hardlinked regular file, or special file in non-excluded `data_dir` | Recorded as `SnapshotFailure`; `duplicacy` not invoked |
| Primary target fails | `SnapshotResult.success == False`, CLI exit `1` |
| Mirror fails with `require_all=False` | Warning; `SnapshotResult.success == True` if primary succeeded |
| Mirror fails with `require_all=True` | `SnapshotResult.success == False`, CLI exit `1` |
| Cold-start backup fails in `run_instance` | Print warning and continue launching JVM |
| `verify_backup.py` bad CLI args / invalid catalog / out-of-range `--target` | Exit `2` |
| `verify_backup.py` uninitialized storage, 0 revisions, bad password, or corrupted chunk (`--chunks`) | Exit `1` (`{"verified": false, ...}` with `--json`), zero files created |

## 5. Good / Base / Bad Cases

- Base: catalog v2 declares `legacy`, `targets: ["backups/duplicacy"]`,
  `retention: ["0:180", "7:30", "1:7"]`, `cold_start` 60 min.
- Good: `serverctl.py backup legacy` writes `.duplicacy/{preferences,filters}` under
  `<control_dir>/duplicacy/legacy/`, excludes runtime JARs/logs/locks, copies to mirrors,
  runs GFS prune, leaves historical `backups/<timestamp>` dirs untouched, and
  `verify_backup.py --instance legacy --chunks` exits `0`.
- Bad: passing `-e:^plugins/[^/]+\.jar$` in `.duplicacy/filters` (compiles literal leading
  `-` and fails to exclude top-level plugin JARs).
- Bad: calling `json.loads()` on only the first `{` line of `duplicacy cat` output
  (fails on Duplicacy's pretty-printed multi-line JSON).

## 6. Tests Required

- `tests/test_deployment_backup_policy.py`: pure/immutable `decode_backup_policy`,
  legacy `keep` refusal, GFS `retention` validation, remote URL + `file://`/inline-password
  checks, `env:NAME` password validation, `snapshot_options` exact keys, retired env vars,
  `dispatch_backup` lease ordering, and `LeaseBusy` exit `3`.
- `tests/test_instance_backup.py`: binary resolution, externalized `.duplicacy` and
  `no_save_password`, state-only filter inclusion/exclusion, hardlink/symlink rejection
  returning `SnapshotFailure`, cold-start UTC interval skip vs manual run, mirror copy +
  `require_all`, primary failure abort, and live `duplicacy` end-to-end test (encryption,
  real multi-line `cat`, mirror, `verify_backup.py` valid/uninitialized/corrupted/bad-args,
  historical dir preservation).
- `tests/test_instance_lifecycle.py`, `tests/test_instance_context.py`,
  `tests/test_removed_admission.py`: preflight, cold-start warn-and-continue, and shared
  storage target binding.

## 7. Wrong vs Correct

Wrong: write `-e:^plugins/[^/]+\.jar$` or `-plugins/*.jar` in `.duplicacy/filters`.
Correct: write `e:^plugins/[^/]+\.jar$` (`e:` is already Duplicacy's exclude-regex prefix,
and `[^/]+` prevents excluding nested JARs inside plugin data directories).

Wrong: run `duplicacy init` in `verify_storage` before checking `duplicacy info`.
Correct: run `duplicacy info` first and reject `"The storage has not been initialized"`
so read-only verification never creates storage files in an empty directory.

Wrong: slice only the single line starting with `{` when parsing `duplicacy cat` output.
Correct: join from the first `{` line through the end of stdout before calling `json.loads`.
