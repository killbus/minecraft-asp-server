# Simplify startup semantic checks and offline backup

## Goal

Following Child 1 (`11-30-native-direct-jvm-launcher`, archived at `52a6f0c`), remove the remaining heavy Python glue across startup semantic validation, instance adoption guards, PyYAML/mandatory-venv dependency checks, and provenance/recovery backup frameworks so the entire toolchain becomes thin, native, 100% Python 3.11+ standard-library scripts while keeping existing production `settings/instances.json` (catalog v2) zero-migration compatible.

## Confirmed Facts

- Post-Child 1 baseline commit: `52a6f0c` (`main`).
- Remaining heavy glue modules in `scripts/`:
  - `scripts/legacy_backup.py` (1,931 lines) — standalone historical flat/layout2–5 archive verifier.
  - `scripts/instance_backup.py` (691 lines), `scripts/backup_recovery.py` (357 lines), `scripts/tooling_provenance.py` (190 lines), `scripts/verify_backup.py` (49 lines) — layout6 provenance/recovery3/OWNER.json/Git-blob hashing framework.
  - `scripts/paper_profile.py` (209 lines) — 30-key Paper/Geyser YAML whitelist and custom `PyYAML` `StrictLoader`.
  - `scripts/instance_guard.py` (132 lines) — `.instance-control/identity.json` adoption/binding ceremony alongside lease-backed `offline_writer`.
- `scripts/paper_profile.py:L35` is the **only** `import yaml` in production code (`requirements.txt` pins only `PyYAML==6.0.3`). Removing `paper_profile.py` eliminates all third-party Python dependencies.
- `scripts/python-env.sh`, `scripts/python-env.cmd`, and `scripts/python_environment.py` currently reject system `PATH` Python and require `PyYAML==6.0.3` inside `.venv` or `settings/python.path`.
- Production (`minecraft-server.lan`) uses catalog v2 `settings/instances.json` with `backup: {targets, keep, require_all, cold_start: {enabled, min_interval_minutes}}`, `entry`, `instances`, `control_dir`, and `timeouts`.

## Requirements

- **R1. Remove `paper_profile.py` and `PyYAML` Dependency**:
  - Delete `scripts/paper_profile.py`.
  - Remove `validate_semantics`, `validate_template_bindings`, and `validate_rendered_semantics` calls from `scripts/instance_lifecycle.py`, `scripts/apply_config.py`, and `scripts/instance_context.py`.
  - Keep `apply_config.py` template rendering (`project_entry(context.entry)` + placeholder substitution + `config.lock.json` integrity) and `verify_runtime.py` (`runtime.lock.json` SHA-256 verification) intact.
  - Remove `PyYAML==6.0.3` from `requirements.txt` (keep `requirements.txt` present as a comment-only stdlib notice so existing scripts/tests referencing it do not break).
- **R2. Zero-Dependency Python Selection (`python-env.sh` / `python-env.cmd` / `python_environment.py`)**:
  - Remove all `PyYAML` import/version checks from `scripts/python_environment.py`; verify only Python `>= 3.11` and valid executable path/pointer bytes.
  - Update `scripts/python-env.sh` and `scripts/python-env.cmd` selection precedence to:
    1. Explicit `ASP_PYTHON` (if set in environment, must be a valid absolute executable — never fall back on an explicit invalid override);
    2. `settings/python.path` (if present, must be a valid absolute executable);
    3. Deployment `.venv` executable (if present);
    4. System `python3` / `python` on `PATH` (resolved to its absolute path and validated `>= 3.11`).
- **R3. Remove `adopt` / `identity.json` Registration Ceremony**:
  - Remove `adopt` subcommand from `scripts/serverctl.py` (CLI exposes only `list`, `run [INSTANCE] [--world NAME] [--check]`, and `backup INSTANCE`; calling `adopt` exits `2`).
  - Slim `scripts/instance_guard.py` by removing `marker_path`, `_refuse_registered_ancestor`, `identity_for`, `registered_context`, `bind_identity`, and `adopt_context`.
  - Retain `declared_context(root, repository=None)`, `offline_writer(root, ...)` (lease-backed via `Lease(root_lease_path(root))`), and `validate_selected_paths(...)` so any instance declared in `settings/instances.json` can be started, backed up, configured, or runtime-installed directly without prior `adopt`.
  - Remove `registered_context` / `bind_identity` checks from `scripts/instance_lifecycle.py`, `scripts/backup_instance.py`, and `scripts/apply_config.py`.
- **R4. Thin Native Offline Backup & Verification**:
  - Delete `scripts/legacy_backup.py`, `scripts/backup_recovery.py`, and `scripts/tooling_provenance.py`.
  - Replace `scripts/instance_backup.py` with a thin offline snapshot module (~150–200 lines) producing `<base>/<instance_id>/<YYYYMMDD-HHMMSS-ffffff>/` containing:
    - `data/` — safe regular-file copy of `context.data_dir` (excluding `.instance-control` and `.tmp`, rejecting symlinks/junctions/hardlinks/special files via `safe_paths.py`);
    - `manifest.sha256` — sorted `<sha256>  data/<posix-relpath>\n` lines for every copied file;
    - `COMPLETE` — empty regular file written last after syncing `data/` and `manifest.sha256`.
  - Preserve existing `settings/instances.json` `backup` policy semantics (`targets` primary + optional mirrors, `require_all`, `keep`, `cold_start.enabled` + `min_interval_minutes`):
    - Freshness and pruning consider ONLY `<YYYYMMDD-HHMMSS-ffffff>` directories containing `COMPLETE` under `<base>/<instance_id>/`; unknown, historical, or incomplete directories stay untouched;
    - Partial failure cleans up only the current operation's incomplete snapshot directory;
    - Primary target failure fails the snapshot; mirror failures warn unless `require_all=True`.
  - Slim `scripts/verify_backup.py` to read-only verification of `COMPLETE` + `manifest.sha256` (exact regular-file membership under `data/` and SHA-256 digest match, exit `0` valid / `1` invalid / `2` bad args, supporting `--json`).
  - Simplify `scripts/backup_instance.py` and `scripts/instance_lifecycle.py` to call the thin `instance_backup` API under deployment + root `Lease` locks without `tooling_provenance`, `OWNER.json`, or `provenance/` capture.
- **R5. Production Catalog v2 Zero-Migration Compatibility**:
  - Existing `settings/instances.json` files (including `schema_version: 2`, `deployment_id`, `default_instance`, `control_dir`, `entry`, `instances`, `backup`, `timeouts`) continue to work with zero manual edits on `minecraft-server.lan`.
- **R6. Test Suite & Fixture Alignment**:
  - Delete tests and fixtures belonging exclusively to deleted modules/formats: `tests/test_legacy_backup.py`, `tests/test_legacy_layout4.py`, `tests/test_legacy_layout5.py`, `tests/test_backup_recovery.py`, `tests/test_recovery_tooling.py`, `tests/test_paper_profile.py`, `tests/test_layout6_protection.py`, `tests/fixtures/legacy-layout4/`, `tests/fixtures/legacy-layout5/`.
  - Update remaining tests (`test_instance_backup.py`, `test_deployment_backup_policy.py`, `test_instance_guard.py`, `test_instance_lifecycle.py`, `test_instance_context.py`, `test_instance_entrypoints.py`, `test_apply_config.py`, `test_entry_config.py`, `test_install_runtime.py`, `test_python_environment.py`, `test_removed_admission.py`) to cover the thin native backup, stdlib-only Python fallback, no-adopt startup/backup, and retired `adopt` verb.

## Acceptance Criteria

- [ ] **AC1**: `scripts/legacy_backup.py`, `scripts/backup_recovery.py`, `scripts/paper_profile.py`, and `scripts/tooling_provenance.py` do not exist; `rg` across `scripts/` finds zero references to `legacy_backup`, `backup_recovery`, `paper_profile`, `tooling_provenance`, `import yaml`, `PyYAML`, `adopt_context`, `bind_identity`, `registered_context`, `identity.json`, `OWNER.json`, or `snapshot.json`.
- [ ] **AC2**: `python -B scripts/serverctl.py --help` exposes only `list`, `run`, `backup`; invoking `adopt` exits `2`.
- [ ] **AC3**: Running `scripts/python-env.sh` / `scripts/python-env.cmd` with no `ASP_PYTHON`, no `settings/python.path`, and no `.venv` succeeds by falling back to system Python `>= 3.11` with zero third-party packages installed; explicit invalid `ASP_PYTHON` or invalid `settings/python.path` still fails with exit `2`.
- [ ] **AC4**: Declared catalog v2 instances pass `serverctl.py run --check`, `serverctl.py run`, `serverctl.py backup`, `apply_config.py --instance`, and `install_runtime.py` directly without creating or requiring `.instance-control/identity.json`.
- [ ] **AC5**: `serverctl.py backup INSTANCE` and `backup_instance.py` produce `<target>/<instance>/<UTC-timestamp>/{data/,manifest.sha256,COMPLETE}` under deployment + root `Lease` locks, enforce `keep` / `targets` / `require_all` / `cold_start.min_interval_minutes`, leave unknown/historical directories untouched, and return exit `3` on `LeaseBusy`.
- [ ] **AC6**: `python -B scripts/verify_backup.py SNAPSHOT [--json]` returns `0` for valid snapshots and `1` for missing `COMPLETE`, tampered/missing/extra files under `data/`, or symlinked files.
- [ ] **AC7**: Existing catalog v2 `settings/instances.json` fixtures pass `list`, `run --check`, `check_scene.py`, and `backup` with zero schema migration.
- [ ] **AC8**: The full remaining test suite passes cleanly using a plain stdlib-only Python 3.11+ interpreter (no `PyYAML` installed): `python -m unittest discover -s tests` exits `0`.

## Out of Scope

- Changing `scripts/instance_process.py`, `scripts/instance_process_windows.py`, or `scripts/instance_private.py` (`Lease` and `durable_replace` remain unchanged).
- Modifying `scripts/scenes/frpc.sh`, `scripts/scenes/frpc-shared-tcp.sh`, `scripts/serve_packs.py`, `scripts/publish_pack.py`, `scripts/sync_natfrp_cert.py`, or `scripts/probe_public_*.py`.
- Changing `settings/instances.json` schema v2 or requiring edits on `minecraft-server.lan`.
- Updating `.trellis/spec/` during Phase 2 implementation (spec sync happens in Phase 3.3 after review passes) or updating `docs/INSTANCE-SOP.md` (deferred to operator doc sync / Phase 3).
- Live deployment to `minecraft-server.lan`.
