# Technical Design: Simplify Startup Semantic Checks and Offline Backup

## §1 Overview & Architecture Summary

Child 2 completes the simplification of the operational toolchain started in Child 1 (`52a6f0c`) by removing the remaining heavy glue layers (`prd.md` Goal, R1–R6):
1. **Zero external dependencies**: Deleting `scripts/paper_profile.py` removes the sole `import yaml` in production code. All scripts run on pure Python 3.11+ standard library, and `python-env.sh` / `python-env.cmd` fall back to system `python3`/`python` when no `ASP_PYTHON`, `settings/python.path`, or `.venv` is present (`prd.md` R1–R2).
2. **Zero adoption ceremony**: Removing `serverctl adopt` and `.instance-control/identity.json` allows any catalog v2 declared instance to run, back up, apply config, or install runtime directly under OS `Lease` locks (`prd.md` R3).
3. **Thin native offline backup**: Deleting `scripts/legacy_backup.py`, `scripts/backup_recovery.py`, and `scripts/tooling_provenance.py` and rewriting `scripts/instance_backup.py` + `scripts/verify_backup.py` replaces 3,200+ lines of provenance/recovery/archaeology code with a ~180-line offline snapshot (`data/`, `manifest.sha256`, `COMPLETE`) honoring existing `settings/instances.json` `backup` policy (`prd.md` R4–R5).

---

## §2 Module Boundaries & Primary Responsibilities (D1)

| Module | Action | Single Primary Responsibility |
| --- | --- | --- |
| `scripts/legacy_backup.py` | Delete | Removed entirely; historical flat/layout2–5 verifier retired (`prd.md` R4, AC1). |
| `scripts/backup_recovery.py` | Delete | Removed entirely; recovery3 / provenance reconstruction retired (`prd.md` R4, AC1). |
| `scripts/paper_profile.py` | Delete | Removed entirely; 30-key YAML semantic whitelist and `PyYAML` dependency retired (`prd.md` R1, AC1). |
| `scripts/tooling_provenance.py` | Delete | Removed entirely; script-byte/Git-blob hashing provenance retired (`prd.md` R4, AC1). |
| `requirements.txt` | Simplify | Comment-only stdlib notice (removes `PyYAML==6.0.3` pin) (`prd.md` R1). |
| `scripts/python_environment.py` | Simplify | Validate Python `>= 3.11` and selected executable/pointer path bytes without `PyYAML` checks (`prd.md` R2). |
| `scripts/python-env.sh` & `scripts/python-env.cmd` | Update | Resolve Python interpreter with precedence `ASP_PYTHON` -> `settings/python.path` -> `.venv` (if present) -> system `python3`/`python` on `PATH` (`prd.md` R2, AC3). |
| `scripts/instance_guard.py` | Simplify | Resolve declared catalog v2 roots (`declared_context`), validate selected source paths (`validate_selected_paths`), and hold root `Lease` for offline mutators (`offline_writer`) with no `identity.json` / `adopt` (`prd.md` R3, AC4). |
| `scripts/instance_backup.py` | Rewrite (thin) | Safe offline snapshot creation (`create_snapshot`), target safety preflight (`validate_backup_targets`), and read-only integrity check (`verify_snapshot`) for `<base>/<instance>/<timestamp>/{data/,manifest.sha256,COMPLETE}` (`prd.md` R4, AC5–AC6). |
| `scripts/verify_backup.py` | Simplify | Thin read-only CLI wrapper over `instance_backup.verify_snapshot` supporting `--json` (`prd.md` R4, AC6). |
| `scripts/backup_instance.py` | Simplify | Pure offline manual backup dispatcher (`dispatch_backup`, `perform_offline_backup`) holding deployment + root `Lease` locks and delegating directly to `instance_backup.create_snapshot` (`prd.md` R3–R4, AC5). |
| `scripts/instance_lifecycle.py` | Simplify | Stateless preflight (`runtime.lock.json`, Java major, resource-pack check, backup target check) and direct JVM launch (`run_instance`) with optional thin cold-start snapshot (`prd.md` R1, R3, R4). |
| `scripts/serverctl.py` | Simplify | Stateless CLI exposing only `list`, `run [INSTANCE] [--world NAME] [--check]`, and `backup INSTANCE` (`adopt` removed) (`prd.md` R3, AC2). |
| `scripts/apply_config.py` | Minor update | Render templates + `project_entry(context.entry)` and write under `offline_writer`, removing `paper_profile` and `registered_context` calls (`prd.md` R1, R3). |
| `scripts/instance_context.py` | Minor update | Catalog v2 decoding and profile bundle checks without `paper_profile.validate_template_bindings`; full catalog v2 compatibility preserved (`prd.md` R1, R5). |

---

## §3 Dependency Direction & Forbidden Dependencies (D2)

Allowed acyclic dependency graph (top-to-bottom):

```text
Shell/CMD wrappers (start.*, backup.*, serve-packs.*, scenes/*)
  │
  ├──► Python selector: python-env.{sh,cmd} ──► python_environment.py (stdlib only)
  │
  └──► Entrypoints: serverctl.py, backup_instance.py, verify_backup.py,
                    check_scene.py, apply_config.py, install_runtime.py,
                    select_resource_pack.py, publish_pack.py
         │
         ├──► Orchestration: instance_lifecycle.py
         │        │
         │        ├──► Backup: instance_backup.py ──► backup_policy.py, safe_paths.py
         │        ├──► Runtime/Pack: verify_runtime.py, select_resource_pack.py, resource_pack_assets.py
         │        └──► Guard/Catalog: instance_guard.py ──► instance_context.py ──► entry_config.py, host_settings.py
         │
         └──► OS Primitives: instance_process.py ──► instance_process_windows.py (nt only)
                             instance_private.py, safe_paths.py
```

### Forbidden Reverse & Deleted Dependencies
1. **No deleted module imports**: No file under `scripts/` or `tests/` may import `paper_profile`, `legacy_backup`, `backup_recovery`, `tooling_provenance`, or `yaml`.
2. **No `instance_backup` -> `instance_lifecycle` / `backup_instance` / `serverctl`**: `instance_backup.py` depends downward only on `backup_policy.py`, `safe_paths.py`, `verify_runtime.py` (`VerificationError`), and Python stdlib.
3. **No `instance_guard` -> `instance_lifecycle` / `instance_backup`**: `instance_guard.py` depends only on `instance_context.py`, `backup_policy.py`, `instance_process.py`, `safe_paths.py`, and `verify_runtime.py`.
4. **No `python_environment.py` -> repo domain modules or `yaml`**: `python_environment.py` uses Python stdlib only.
5. **No `verify_backup.py` -> `instance_context` / `instance_process`**: `verify_backup.py` is read-only, creates no locks, and delegates solely to `instance_backup.verify_snapshot`.

---

## §4 Non-Goals (D3)

Explicitly out of scope for Child 2 (`prd.md` Out of Scope):
1. Do NOT modify `scripts/instance_process.py`, `scripts/instance_process_windows.py`, or `scripts/instance_private.py`.
2. Do NOT modify `scripts/scenes/frpc.sh`, `scripts/scenes/frpc-shared-tcp.sh`, `scripts/serve_packs.py`, `scripts/publish_pack.py`, `scripts/sync_natfrp_cert.py`, `scripts/probe_public_entry.py`, or `scripts/probe_public_udp.py`.
3. Do NOT change `settings/instances.json` schema v2 fields or require migration on `minecraft-server.lan`.
4. Do NOT edit `.trellis/spec/` during Phase 2 implementation (spec sync belongs to Phase 3.3) or `docs/INSTANCE-SOP.md` (deferred outside this ticket).
5. Do NOT perform live SSH deployment on `minecraft-server.lan`.

---

## §5 Detailed Contracts & Data Flow (D4)

### §5.1 Zero-Dependency Python Environment (`scripts/python_environment.py`, `python-env.sh`, `python-env.cmd`, `requirements.txt`)
- **Source**: `prd.md` R1, R2, AC1, AC3, AC8.
- `requirements.txt`: Replace `PyYAML==6.0.3` with a comment noting zero third-party runtime dependencies (Python 3.11+ standard library only).
- `scripts/python_environment.py`:
  - `check(root, mode)`: Verify `sys.version_info >= (3, 11)`, validate `ASP_PYTHON` via `validate_path`, and when `ASP_PYTHON_SOURCE == "pointer"` verify `read_pointer(root / "settings/python.path") == selected`.
  - Remove all `requirements.txt` regex parsing and `import yaml` checks.
  - Keep `--mode` choices `("runtime", "control")` as a harmless compatibility alias (`[ASSUMPTION]` keeping `--mode` avoids touching `start.sh`/`start.cmd`/`backup.sh`/`backup.cmd`/`serve-packs.sh`/`serve-packs.cmd`/`frpc.sh`/`frpc-shared-tcp.sh` call sites).
- `scripts/python-env.sh`:
  - Selection order:
    1. If `ASP_PYTHON` is set (`${ASP_PYTHON+x}` = `x`): `ASP_PYTHON_SOURCE=override` — must be an existing executable absolute path (no fallback if empty/invalid).
    2. Else if `$_asp_root/settings/python.path` exists (or is a symlink): `ASP_PYTHON_SOURCE=pointer` — read and validate as before (no fallback if unreadable/invalid).
    3. Else if default `.venv` executable exists (`$_asp_root/.venv/Scripts/python.exe` on MINGW/MSYS/CYGWIN, else `$_asp_root/.venv/bin/python`): `ASP_PYTHON_SOURCE=default`.
    4. Else (`ASP_PYTHON_SOURCE=path`): search `command -v python3` then `command -v python`; if found, resolve to an absolute lexical path (preserving executable path) and fail with exit `2` only if neither exists.
  - Run `"$ASP_PYTHON" -B "$_asp_root/scripts/python_environment.py" --root "$_asp_root" --mode "$_asp_mode" || return 2` (enforcing `>= 3.11`).
- `scripts/python-env.cmd`:
  - Same 4-step precedence in PowerShell:
    1. `ASP_PYTHON` env var (if present, fail on empty/invalid — no fallback);
    2. `settings/python.path` (if exists, fail on invalid — no fallback);
    3. `.venv\Scripts\python.exe` (if exists);
    4. `Get-Command python, python3 -CommandType Application` first match `.Source` (fail exit `2` if none found).
  - Run `"%ASP_PYTHON%" -B python_environment.py --root .. --mode %ASP_PYTHON_MODE%`.

### §5.2 Removing `paper_profile.py` (`scripts/apply_config.py`, `scripts/instance_context.py`, `scripts/instance_lifecycle.py`)
- **Source**: `prd.md` R1, R5, AC1, AC4, AC7.
- Delete `scripts/paper_profile.py`.
- `scripts/apply_config.py`:
  - In `build_selected_plan`: remove `from paper_profile import validate_rendered_semantics, validate_template_bindings` (`L442`), `validate_template_bindings(manifest, payloads)` (`L454`), and `validate_rendered_semantics(...)` (`L458`).
  - Retain `recheck_sources`, `validate_profile_runtime`, manifest/template completeness checks, `_ordinary_inputs`, `plan(..., generated=project_entry(context.entry))`, and `_destination` containment checks.
  - In CLI (`L545` area): replace `registered_context` lookup with `declared_context` (no adoption required).
- `scripts/instance_context.py`:
  - In `validate_profile_bundle`: remove `from paper_profile import validate_template_bindings` (`L479`) and `validate_template_bindings(manifest, payloads)` (`L503`); retain source/runtime lock/config lock/template SHA-256 checks.
  - Keep `load_deployment` catalog v2 decoding unchanged for existing `settings/instances.json` files (`prd.md` R5, AC7).

### §5.3 Removing `adopt` / `identity.json` (`scripts/instance_guard.py`, `scripts/serverctl.py`)
- **Source**: `prd.md` R3, AC1, AC2, AC4.
- `scripts/instance_guard.py` exports ONLY:
  - `declared_context(root, repository=None)`: checks `root = checked_path(root)`, loads `load_deployment(repository)`, rejects if `root` is strictly inside any declared instance directory (`root` is a descendant of another declared `context.data_dir`), and returns the unique matching `context` where `context.data_dir == root` (otherwise raises `VerificationError`). `[ASSUMPTION]` Checking declared-instance ancestry replaces `_refuse_registered_ancestor` (which relied on `identity.json`) so nested raw directories under a declared instance still refuse cleanly.
  - `offline_writer(root, *, runtime_lock=None, config_dir=None, config_lock=None, settings=None, repository=None)`: runs `reject_backup_environment()`, resolves `selected = declared_context(root, repository)`, acquires `Lease(root_lease_path(root))`, reloads `context = declared_context(root, repository)` verifying `(context.deployment_id, context.instance_id, context.data_dir, context.catalog_instance)` unchanged, runs `validate_selected_paths(...)`, yields `context`.
  - `validate_selected_paths(...)`: unchanged.
- `scripts/serverctl.py`:
  - Subcommands: `list`, `run [INSTANCE] [--world NAME] [--check]`, `backup INSTANCE` ONLY.
  - Remove `adopt` parser branch and handler (invoking `adopt` fails via `Parser.error` -> exit `2`).

### §5.4 Thin Native Offline Backup & Verifier (`scripts/instance_backup.py`, `scripts/verify_backup.py`, `scripts/backup_instance.py`)
- **Source**: `prd.md` R4, R5, AC1, AC5, AC6, AC7.
- Delete `scripts/legacy_backup.py`, `scripts/backup_recovery.py`, and `scripts/tooling_provenance.py`.
- `scripts/instance_backup.py` exports:
  - `TIMESTAMP = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9]{6}$")`
  - `EXCLUDED_TOP_LEVEL = frozenset((".instance-control", ".tmp"))` `[ASSUMPTION]` Excluding `.instance-control` (which holds the active OS lock file `lease.lock`) and `.tmp` avoids copying lock/scratch metadata into backups while preserving all worlds, plugins, configs, and runtime files.
  - `SnapshotFailure(target: Path, message: str)` (frozen dataclass)
  - `SnapshotResult(paths: tuple[Path, ...], failures: tuple[SnapshotFailure, ...], skipped: bool = False)` with `@property def success(self) -> bool` (true iff `skipped` or (`len(paths) >= 1` and primary succeeded and either `not require_all` or `not failures`)).
  - `validate_backup_targets(context)`: validates `context.backup_bases` via `safe_paths.checked_path` and confirms none overlaps `context.protected_paths` or `context.data_dir` (read-only preflight, creates no directories).
  - `create_snapshot(context, *, operation="manual", min_interval=None, keep=None, require_all=None, required=None) -> SnapshotResult`:
    1. Reject retired backup env vars (`reject_backup_environment()`), validate `context.data_dir` exists and is a safe directory, and run `validate_backup_targets(context)`.
    2. Derive defaults from `snapshot_options(context.backup_policy, operation)` when optional keyword args are `None`.
    3. Cold-start freshness check (when `min_interval > 0`): inspect `<primary_base>/<instance_id>/` for existing complete snapshots (`TIMESTAMP.fullmatch(entry.name)` and `(entry / "COMPLETE").is_file()` and not symlink). Parse the newest UTC timestamp (`%Y%m%d-%H%M%S-%f`); if `(now - newest) < timedelta(minutes=min_interval)`, return `SnapshotResult(paths=(), failures=(), skipped=True)` without writing.
    4. Generate one fresh UTC timestamp `YYYYMMDD-HHMMSS-ffffff` (collision-safe via microsecond step if already exists).
    5. For each `index, base` in `enumerate(context.backup_bases)` (`index == 0` is primary, `index > 0` are mirrors):
       - Stage under `<base>/<instance_id>/.<timestamp>.partial-<hex>/`:
         - Walk `context.data_dir` (`followlinks=False`), skipping top-level names in `EXCLUDED_TOP_LEVEL`.
         - Reject symlinks, junctions/reparse points, hardlinks (`st_nlink != 1`), and special files via `safe_paths.checked_path` / `read_regular_bytes` (streaming copy + SHA-256 for large world files so memory stays bounded).
         - Copy regular files into `<staging>/data/<relpath>`, computing SHA-256 while streaming; preserve empty subdirectories under `data/`.
         - Write `<staging>/manifest.sha256` with sorted lines `f"{digest}  data/{relpath}\n"` (UTF-8, LF), flush + `os.fsync`.
         - Write empty `<staging>/COMPLETE`, flush + `os.fsync`.
         - Atomically rename `<staging>` -> `<base>/<instance_id>/<timestamp>` (`os.replace` / `Path.rename`).
       - On any failure during staging: best-effort remove ONLY `<staging>` (never touch pre-existing snapshots); record `SnapshotFailure(base, str(error))`. If `index == 0` (primary), mark primary failed and stop or record failure; if mirror fails and `not require_all`, continue remaining mirrors.
       - After successful publication to `<base>/<instance_id>/<timestamp>`, prune ONLY `<base>/<instance_id>/<name>` directories matching `TIMESTAMP` that contain regular file `COMPLETE` beyond newest `keep` entries (sorted ascending by timestamp name). Never touch unknown, historical, or incomplete directories.
    6. Return `SnapshotResult(...)` with `success` determined by primary outcome + `require_all`.
  - `verify_snapshot(snapshot) -> dict`:
    1. Validate `snapshot` is a safe existing directory (`checked_path`).
    2. Require regular non-symlink empty file `COMPLETE` (`size == 0`) and regular non-symlink `manifest.sha256` and safe directory `data/`.
    3. Parse every line of `manifest.sha256` strictly (`<64 lowercase hex>  data/<normalized-posix-relpath>`), rejecting duplicates, unsafe paths (`..`, leading `/`, Windows device names), or non-`data/` entries.
    4. Walk `data/` (`followlinks=False`), rejecting symlinks/reparse points/special files, and collect exact set of regular files under `data/`.
    5. Require manifest file set == actual `data/` file set (catches both missing and extra tampered files), and verify streaming SHA-256 of every file matches its manifest digest.
    6. Return `{"verified": True, "file_count": len(entries), "snapshot": str(snapshot)}`.
- `scripts/verify_backup.py`:
  - CLI `verify_backup.py SNAPSHOT [--json]`: calls `verify_snapshot(args.snapshot)`.
  - Valid -> print JSON (if `--json`) or human one-liner (`Verified snapshot: <N> files`) and return `0`.
  - Invalid (`VerificationError`, `OSError`, `ValueError`) -> print JSON `{"verified": false, "error": ...}` or stderr message and return `1`.
  - Bad arguments -> exit `2`.
- `scripts/backup_instance.py`:
  - `perform_offline_backup(context, root_lease, deployment_lease)`: verify both leases held & canonical, reload `fresh = load_deployment(context.repository, context.catalog_path)`, `validate_policy_binding(context, fresh)`, `current = fresh.select(context.instance_id, for_start=False)`, call `instance_backup.create_snapshot(current, operation="manual")`.
  - `dispatch_backup(context)`: `reject_backup_environment()`, acquire `Lease(deployment_lease_path(context.control_dir))` then `Lease(root_lease_path(context.data_dir))`, call `perform_offline_backup(...)`, return `{"code": 0 if result.success else 1, "message": [str(p) for p in result.paths], "failures": [f.message for f in result.failures]}`.

### §5.5 Simplified `scripts/instance_lifecycle.py`
- **Source**: `prd.md` R1, R3, R4, AC4, AC5.
- `Prepared(context, argv, selected_properties)` (frozen dataclass — drops removed `critical` and `provenance` fields).
- `preflight(context) -> Prepared`:
  1. `reject_backup_environment()`
  2. `_runtime(context)` (verifies `runtime.lock.json` SHA-256 against `context.data_dir`)
  3. `_java(context)` (verifies `context.java` major == `context.java_major`)
  4. Read-only resource-pack check via `select_resource_pack.select(..., check=True, ...)`
  5. `instance_backup.validate_backup_targets(context)`
  6. Build `argv = [context.java, *context.jvm_args, "-jar", "paper-server.jar", ...]` and return `Prepared(context, tuple(argv), projection)`.
- `run_instance(deployment, instance=None, world=None, *, executor=None) -> int`:
  1. `reject_backup_environment()`
  2. Resolve `context = deployment.select(instance, world)`.
  3. Acquire `Lease(deployment_lease_path(context.control_dir))` then `Lease(root_lease_path(context.data_dir))`.
  4. Reload fresh deployment under leases, `validate_policy_binding`, select `context`, run `prepared = preflight(context)`.
  5. If `context.backup_policy.cold_enabled`: run `instance_backup.create_snapshot(context, operation="cold")`; print `WARN` on optional mirror failures or primary copy failure and continue launching JVM.
  6. Write resource-pack projection if needed (`select_resource_pack.select(..., check=False, ...)`).
  7. Hand off to `executor` (if supplied) or `_exec_or_run(prepared.argv, context.data_dir, (deployment_lease, root_lease))` (unchanged from Child 1!).

---

## §6 Explicit Deviations from Existing `.trellis/spec/` & Baseline (D7)

| Existing Spec / Baseline Contract | Change in Child 2 | Rationale |
| --- | --- | --- |
| `.trellis/spec/backend/instance-lifecycle.md` §2–§3 (`serverctl adopt`, `paper_profile.py` semantic checks, `PyYAML==6.0.3`, `instance_guard` `identity.json` adoption) | `paper_profile.py`, `PyYAML`, `serverctl adopt`, and `identity.json` registration are removed; declared catalog v2 instances run/backup/configure directly under `Lease` locks. | Eliminates the sole external dependency (`PyYAML`) and startup/adoption ceremony while letting Paper/Geyser own their native configs (`prd.md` Goal, R1–R3). |
| `.trellis/spec/backend/deployment-backup.md` §2–§3 (`layout6` with `snapshot.json`/`OWNER.json`/`provenance/`/`recovery3`/`tooling.json`, `backup_recovery.py`, `tooling_provenance.py`, `legacy_backup.py`) | Replaced by thin native offline backup (`data/`, `manifest.sha256`, `COMPLETE`) preserving `settings/instances.json` `backup` policy (`targets`, `keep`, `require_all`, `cold_start`); `legacy_backup.py` deleted. | Replaces ~3,200 lines of provenance/recovery/archaeology glue with a ~180-line native snapshot & stdlib verifier (`prd.md` Goal, R4). |
| `.trellis/spec/backend/python-entry-environment.md` §3 (mandatory `.venv`/`settings/python.path`, no `PATH` fallback, `PyYAML==6.0.3` pin verification) | Removes `PyYAML` pin verification and adds system `PATH` (`python3`/`python` >= 3.11) as the final fallback after `ASP_PYTHON` -> `settings/python.path` -> `.venv`; explicit invalid overrides still refuse exit `2`. | With zero pip dependencies, requiring an empty `.venv` is pure friction (`prd.md` R2). |
| `.trellis/spec/backend/config-bundle.md` (if it references `paper_profile.validate_template_bindings` / `validate_rendered_semantics` or `registered_context`) | `apply_config.py` and `instance_context.py` validate manifest/lock/placeholders and render `project_entry(context.entry)` without PyYAML semantic assertions or `identity.json`. | Aligns config apply with `paper_profile.py` and `adopt` removal (`prd.md` R1, R3). |

Spec files under `.trellis/spec/` are NOT edited during Phase 2 implementation; they will be synced in Phase 3.3 (`trellis-update-spec`) after Code Review passes.

---

## §7 Acceptance Criteria Coverage Matrix (D6)

| PRD AC | Design Section | Mechanical Verification |
| --- | --- | --- |
| **AC1** (deleted files & zero stale refs in `scripts/`) | `§2`, `§3`, `§5.1–§5.4` | Assert `scripts/legacy_backup.py`, `scripts/backup_recovery.py`, `scripts/paper_profile.py`, `scripts/tooling_provenance.py` do not exist; `rg` across `scripts/` returns 0 matches for `legacy_backup`, `backup_recovery`, `paper_profile`, `tooling_provenance`, `import yaml`, `PyYAML`, `adopt_context`, `bind_identity`, `registered_context`, `identity\.json`, `OWNER\.json`, `snapshot\.json`. |
| **AC2** (`serverctl.py` CLI surface without `adopt`) | `§2`, `§5.3` | `serverctl.py --help` lists only `list`, `run`, `backup`; invoking `adopt` returns exit `2`. |
| **AC3** (zero-dep Python fallback + explicit override refusal) | `§5.1` | `test_python_environment.py` asserts `python-env.sh` and `python-env.cmd` succeed using system `python3`/`python` (>=3.11) with no `.venv`, no `settings/python.path`, and no `PyYAML`, while still failing exit `2` on empty/invalid `ASP_PYTHON` or malformed `settings/python.path`. |
| **AC4** (no `adopt` / `identity.json` required) | `§5.2`, `§5.3`, `§5.5` | Tests assert declared catalog v2 instances pass `serverctl.py run --check`, `run_instance`, `dispatch_backup`, `apply_config`, and `install_runtime` without creating or reading `.instance-control/identity.json`. |
| **AC5** (thin native offline backup & policy enforcement) | `§5.4` | `test_instance_backup.py` and `test_deployment_backup_policy.py` assert `<target>/<instance>/<timestamp>/{data/,manifest.sha256,COMPLETE}` creation, `.instance-control`/`.tmp` exclusion, symlink/hardlink rejection, `keep` pruning (leaving unknown/historical dirs untouched), `cold_start.min_interval_minutes` skip, `require_all`/mirror warnings, and `LeaseBusy` exit `3`. |
| **AC6** (`verify_backup.py` integrity checks) | `§5.4` | `test_instance_backup.py` asserts `verify_backup.py SNAPSHOT [--json]` exits `0` on valid snapshot and `1` on missing `COMPLETE`, tampered/missing/extra file under `data/`, or symlink. |
| **AC7** (catalog v2 zero-migration compatibility) | `§5.2`, `§5.4`, `§5.5` | Existing catalog v2 fixtures containing `control_dir`, `timeouts`, `entry`, `backup`, `instances` pass `list`, `run --check`, `check_scene.py`, and `backup` unchanged. |
| **AC8** (full test suite green on stdlib-only Python) | `§2`, `§8` | Running `python -m unittest discover -s tests` with a Python 3.11+ interpreter that has NO `PyYAML` installed (`C:\Users\ying\.local\bin\python.exe` or plain system Python) exits `0` with zero failures/errors. |

---

## §8 Scope Control, File Inventory & Rollback (D8)

### Files & Directories Deleted
- `scripts/legacy_backup.py`
- `scripts/backup_recovery.py`
- `scripts/paper_profile.py`
- `scripts/tooling_provenance.py`
- `tests/test_legacy_backup.py`
- `tests/test_legacy_layout4.py`
- `tests/test_legacy_layout5.py`
- `tests/test_backup_recovery.py`
- `tests/test_recovery_tooling.py`
- `tests/test_paper_profile.py`
- `tests/test_layout6_protection.py`
- `tests/fixtures/legacy-layout4/` (entire directory)
- `tests/fixtures/legacy-layout5/` (entire directory)

### Files Modified
- Production files:
  - `requirements.txt`
  - `scripts/python_environment.py`
  - `scripts/python-env.sh`
  - `scripts/python-env.cmd`
  - `scripts/instance_guard.py`
  - `scripts/instance_backup.py`
  - `scripts/verify_backup.py`
  - `scripts/backup_instance.py`
  - `scripts/instance_lifecycle.py`
  - `scripts/serverctl.py`
  - `scripts/apply_config.py`
  - `scripts/instance_context.py`
- Test files updated to align with the simplified contracts:
  - `tests/test_instance_backup.py`: test thin snapshot layout (`data/`, `manifest.sha256`, `COMPLETE`), `verify_backup.py` CLI, symlink/hardlink rejection, mirror/`require_all`, `keep` pruning preserving unknown/historical directories, cold-start `min_interval_minutes`, partial failure cleanup.
  - `tests/test_deployment_backup_policy.py`: remove `adopt`/provenance/tooling assertions; verify policy schema/env rejection, `dispatch_backup` under leases, `LeaseBusy` exit `3`, and zero-adoption manual backup.
  - `tests/test_instance_guard.py`: remove `identity.json` / `bind_identity` / `adopt_context` / `registered_context` tests; retain `declared_context` (exact match + nested/undeclared refusal), `offline_writer` root-lease exclusion, and `validate_selected_paths`.
  - `tests/test_instance_lifecycle.py`: remove `paper_profile` / `adopt` / `provenance` setup and assertions; retain stateless `preflight`, `run_instance` leases, cold-start backup, and direct JVM handoff tests.
  - `tests/test_instance_context.py`: remove `tooling_provenance.REQUIRED` and `paper_profile` assertions; retain catalog v2 schema, profile bundle, and path-safety tests.
  - `tests/test_apply_config.py`: remove `paper_profile` semantic validation and `registered_context`/`bind_identity` setup; retain template placeholder rendering, `project_entry`, and lease-backed `offline_writer` tests.
  - `tests/test_entry_config.py`: remove `paper_profile` (`parse_yaml`, `validate_rendered_semantics`, `validate_template_bindings`) tests; retain `entry_config.py` placeholder/projection/reserved-token tests.
  - `tests/test_install_runtime.py`: remove `bind_identity` helper call; retain runtime installation and `offline_writer` lease tests.
  - `tests/test_python_environment.py`: remove `PyYAML` pin refusal tests and missing-default-venv refusal tests; add tests verifying system `PATH` fallback (`>= 3.11`) alongside explicit `ASP_PYTHON` / `settings/python.path` / `.venv` precedence and refusal of invalid explicit overrides.
  - `tests/test_removed_admission.py`: remove `bind_identity`, `adopted offline`, and `capture_context_provenance`/`snapshot_request` assertions; verify `serverctl.py adopt` exits `2` alongside retired verbs and that retired admission files remain ignored by stateless `preflight` and thin `create_snapshot`.
  - `tests/test_instance_entrypoints.py`: update only if any fixture/test asserts `adopt` or `PyYAML` refusal.

### Rollback
- Pure Git rollback; no on-disk modification of existing `settings/instances.json`, `instances/`, or pre-existing backup directories (historical backup directories remain untouched on disk and readable as plain files).
