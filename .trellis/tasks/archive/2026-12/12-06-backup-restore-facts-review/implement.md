# Implementation Plan: Per-World Per-Instance, Backup Fixes & Safe Instance Restore

## Prerequisites

- Design gate passed (`review/design-findings.json` has `verdict=PASS, done=true`) and `approval.md` locked with `design_sha256`.
- Task activated (`python ./.trellis/scripts/task.py start 12-06-backup-restore-facts-review`).
- Phase 2 read-only boundaries: do NOT edit `.trellis/spec/`, `prd.md`, `design.md`, `implement.md`, `approval.md`, or local gitignored `instances/` / `settings/instances.json`.

## Ordered Execution Checklist (Phase 2)

1. **Backup policy & pipeline fixes (`design.md §6`)**
   - `scripts/backup_policy.py`: validate `e:` / `i:` regexes in `backup.exclude` inside `decode_backup_policy()`.
   - `scripts/instance_backup.py`:
     - Add `"e:^\\.duplicacy/"` to `DEFAULT_FILTERS` and `".duplicacy"` to `EXCLUDED_TOP_LEVEL`.
     - Update `_validate_source_tree(data_dir, policy_exclude=())` to skip paths matched by `DEFAULT_FILTERS` + `policy_exclude`.
     - Add `primary_failed: bool = False` to `SnapshotResult` and update `success` property.
     - Reorder `create_snapshot()`: run `validate_single_world(context.data_dir)` -> primary `backup` -> mirror `copy` + mirror `prune` -> primary `prune`.
     - Export clean helpers (`is_excluded_runtime_top_level`, `run_duplicacy`, `verify_environment`, `list_storage_revisions`).
   - `scripts/instance_lifecycle.py`: separate primary vs optional mirror warning messages on cold-start backup failure.

2. **Retire `--world` & enforce single-world-per-instance (`design.md §5`)**
   - `scripts/instance_context.py`:
     - Remove `explicit_world` and external `world` override from `DeploymentContext.select()` / `resolve_context()`.
     - Implement `validate_single_world(data_dir, selected_world=None)` and enforce in `select(..., for_start=True)`.
   - `scripts/instance_lifecycle.py`: remove `world` parameter from `run_instance()` and `--world` argument from Paper JVM `argv`.
   - `scripts/select_resource_pack.py`: remove `--world` CLI option and `world` override parameter from `select()`; resolve from `server.properties` `level-name`.
   - `scripts/check_scene.py`, `scripts/serverctl.py`: reject `--world` with exit code `2` and migration guidance.
   - `scripts/start.sh`, `scripts/start.cmd`, `scripts/scenes/frpc.sh`, `scripts/scenes/frpc-shared-tcp.sh`: reject `--world` with exit code `2` and remove forwarding.

3. **Safe offline instance restore (`design.md §7`)**
   - Create `scripts/instance_restore.py` implementing `RestorePlan`, `RestoreResult`, `dispatch_restore()` covering `--dry-run`, `--to`, and `in_place` modes with dual leases, externalized disposable `.duplicacy`, `verify_storage`, staging `-hash` restore, `level.dat` gzip sanity check, `validate_single_world`, Windows/Linux-compatible state-only stash & swap (preserving `.instance-control/` and excluded runtime entries including top-level `plugins/*.jar`), and rollback on swap error.
   - Wire `restore` subcommand in `scripts/serverctl.py` with exit codes `0/1/2/3`.

4. **Tests (`design.md §9`)**
   - Update affected `--world` test cases in `tests/test_instance_entrypoints.py`, `tests/test_single_world_scenes.py`, `tests/test_removed_admission.py`, `tests/test_instance_context.py`, `tests/test_resource_pack_selection.py`, `tests/test_frpc_scene_manifest.py` to assert exit `2` refusal for `--world` while keeping `--instance` coverage intact.
   - Add tests in `tests/test_deployment_backup_policy.py`, `tests/test_instance_backup.py`, `tests/test_instance_lifecycle.py` covering AC2 and AC3.
   - Create `tests/test_instance_restore.py` covering AC4 (unit + mocked swap rollback + real Duplicacy end-to-end backup/verify/restore).

5. **Operational SOP docs (`design.md §8.1`)**
   - Update `docs/INSTANCE-SOP.md` restore section (remove retired layout6 steps, document Duplicacy 3.x + `serverctl.py restore` + `per-world per-instance`).
   - Update `docs/SINGLE-WORLD-SOP.md` (remove `--world` switching, document `per-world per-instance`).

## Validation Commands (Windows PowerShell)

```powershell
ruff check scripts tests
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Review Gates & Post-Review Phase 3

- **Gate 1 (Design)**: Paseo `Design Reviewer` -> `review/design-findings.json` (`verdict=PASS, done=true`) -> write `approval.md`.
- **Gate 2 (Code)**: Paseo `Implementer` -> mechanical `design_sha256` + lint/test verification -> Paseo `Reviewer` -> `review/findings.json` (`verdict=PASS, done=true`).
- **Phase 3 (Orchestrator after Gate 2 PASS)**:
  1. Sync `.trellis/spec/backend/{deployment-backup,instance-lifecycle,single-world-start,config-bundle}.md`.
  2. Clean `instances/main/.duplicacy`, migrate local `instances/main/trials/` -> `instances/trials/`, register in `settings/instances.json`, install runtime & apply config, run live `run --check`, `backup`, `verify_backup --chunks`, and `restore --to <staging> --chunks` for both `main` and `trials`.
  3. Present batched commit plan for user confirmation (no auto-commit).
