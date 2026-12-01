# Remove Legacy Root Adapter & Relocate Public Baseline to `baselines/paper-26-2-b135/`

## Goal

Eliminate the legacy root-profile adapter (`profile: "."` reserved for instance `legacy` at `server/`) and relocate the Git-tracked public baseline bundle from repository root (`config/`, `config.lock.json`, `runtime.lock.json`) into a complete, versioned baseline directory `baselines/paper-26-2-b135/` (including an explicit `profile.json`).

## Motivation

- Production (`root@minecraft-server.lan`) already runs exclusively on `instances/main` + `profiles/paper-26-2-b135/`; neither `legacy` nor `server/` exists in production.
- Keeping `config/`, `config.lock.json`, and `runtime.lock.json` at the repository root misleads operators into treating them as active runtime files, forces root bundles to omit `profile.json` (compensated by hardcoded `baseline_profile()` and `BASELINE_SHA256`), and prevents tracking multiple versioned baselines cleanly.
- Moving the public baseline into `baselines/paper-26-2-b135/` makes the four layers orthogonal:
  - `baselines/<id>/` (Git-tracked): immutable reference bundles (complete 4-piece layout: `profile.json`, `runtime.lock.json`, `config.lock.json`, `config/`)
  - `profiles/<id>/` (gitignored): deployment-local active profile copies
  - `instances/<id>/` (gitignored): mutable instance data/state
  - `settings/` (gitignored except `*.example.json`): host catalog & per-instance coordinates

## Scope

### In Scope
1. **Relocate public baseline**:
   - Move `config/`, `config.lock.json`, `runtime.lock.json` into `baselines/paper-26-2-b135/`.
   - Add explicit `baselines/paper-26-2-b135/profile.json` (Paper 26.2, Java 25, standard G1GC JVM args).
   - Add concise `baselines/README.md`.
2. **Remove legacy root adapter in `scripts/`**:
   - `scripts/instance_context.py`:
     - Remove `profile: "."` special case in `_profile()`, require `profiles/<profile-id>` with an on-disk `profile.json`.
     - Remove `BASELINE_SHA256`, `BASELINE_JVM_ARGS`, `baseline_profile()`, and `canonical_json()` (if unused elsewhere).
     - Make `InstanceContext.profile_path` a required `Path` (drop `None` branches in `instance_context.py` and `apply_config.py`).
     - Replace root `config` / `runtime.lock.json` / `config.lock.json` entries in `protected` and `_validate_layout` (`source_paths`) with `root / "baselines"`.
   - `scripts/verify_runtime.py` & `scripts/install_runtime.py`:
     - Remove implicit root `runtime.lock.json` / `server` CLI defaults; require explicit `--lock` and `--server-dir` (exit `2` when missing).
   - `scripts/apply_config.py`:
     - Remove implicit root `config` / `config.lock.json` / `server` defaults when `--instance` is omitted; require explicit `--config-dir`, `--lock`, and `--server-dir` in raw / `--artifact` modes (exit `2` when missing).
3. **Update examples, docs, and specs**:
   - `settings/instances.example.json`: update default example from `legacy` (`profile: "."`, `directory: "server"`) to `main` (`profile: "profiles/paper-26-2-b135"`, `directory: "instances/main"`, `settings: "settings/main.json"`).
   - Update `profiles/README.md`, `settings/README.md`, `docs/INSTANCE-SOP.md`, `docs/SINGLE-WORLD-SOP.md`, `docs/ASP-SOP.md`.
   - Update `.trellis/spec/backend/instance-lifecycle.md`, `config-bundle.md`, `runtime-inventory.md`.
4. **Update unit tests (`tests/`)**:
   - Migrate test fixtures from `profile: "."` / `legacy` root adapter to standard `profiles/<id>/` bundles.
   - Add explicit negative tests verifying `profile: "."` is rejected and omitted raw CLI flags exit `2`.
   - Point repository baseline tests (`RepositoryConfigTests`, etc.) to `baselines/paper-26-2-b135/`.

### Out of Scope / Preserved
- `scripts/legacy_backup.py` and its tests: preserved untouched (independent verifier for historical layout3 archives).
- `.gitignore` entry `server/`: kept ignored so existing local dev `server/` folders do not pollute `git status`.
- Production `instances/main` and `profiles/paper-26-2-b135/`: zero runtime/data migration required.

## Acceptance Criteria

1. Repository root contains no `config/`, `config.lock.json`, or `runtime.lock.json`; `baselines/paper-26-2-b135/` contains a complete valid 4-piece bundle (`profile.json`, `runtime.lock.json`, `config.lock.json`, `config/`).
2. `instance_context.load_deployment` rejects `profile: "."` with `VerificationError` (exit `2`) and requires `profiles/<id>` with a valid `profile.json`.
3. `verify_runtime.py`, `install_runtime.py`, and `apply_config.py` (without `--instance`) require explicit path flags and exit `2` when omitted.
4. `baselines/` is protected against instance directory / control_dir / `public/packs` / backup-target overlap in `instance_context.py`.
5. Full Python `unittest` suite passes (`0` failures, `0` errors).
6. Docs and `.trellis/spec/backend/` accurately reflect the `baselines/<id>/` layout and removal of the `legacy` root adapter.
