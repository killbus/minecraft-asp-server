# Implementation Plan: Native Direct JVM Launcher

## Ordered Checklist

1. **Delete obsolete modules**:
   - Remove `scripts/instance_readiness.py` and `scripts/instance_inspect.py`.
   - Remove obsolete test/harness files: `tests/test_instance_readiness.py`, `tests/test_instance_background.py`, `tests/test_instance_switch.py`, `tests/test_native_instance_runtime.py`, `tests/native_instance_runtime.py`.

2. **Simplify OS lock primitives (`design.md §5.1`)**:
   - Slim `scripts/instance_process_windows.py` to `lock(fd)` and `durable_replace(source, destination)`.
   - Slim `scripts/instance_process.py` to `ProcessSafetyError`, `LeaseBusy`, `_checked_path`, `root_lease_path`, `deployment_lease_path`, `Lease` (with `set_inheritable()`), and `atomic_json`.

3. **Simplify guards, pack publication, and offline backup (`design.md §5.4`)**:
   - Update `scripts/instance_guard.py` to remove `owned_deployment_child`, `assert_no_foreign_game`, `ensure_previous_exited`, and `alive`.
   - Update `scripts/publish_pack.py` to remove `_live_owner`, `assert_no_foreign_game`, and `ensure_previous_exited`, using `Lease` locks exclusively.
   - Update `scripts/backup_instance.py` to remove `_live_owner`, IPC `request`, `assert_no_foreign_game`, and `ensure_previous_exited`; dispatch offline backup directly under deployment + root leases.

4. **Rewrite `scripts/instance_lifecycle.py` and `scripts/serverctl.py` as stateless direct launcher (`design.md §5.2–§5.3`)**:
   - Replace `Owner`/`ControlServer`/`Readiness`/`Services`/`request` in `scripts/instance_lifecycle.py` with `Prepared`, `preflight(context, *, tooling=None)`, and `run_instance(deployment, instance=None, world=None, *, executor=None)` using `os.execv` (Linux with inheritable lease FDs) and direct foreground `subprocess.run` (Windows).
   - Slim `scripts/serverctl.py` to stateless `list`, `run [--check]`, `adopt`, and `backup` with exit codes `0`/`1`/`2`/`3`.
   - Remove unused `ControlReference` / `load_control_reference` from `scripts/instance_context.py` after verifying zero remaining references.
   - Update `scripts/check_scene.py` to call `preflight(context)`.
   - Update comments in `scripts/start.sh` and `scripts/start.cmd`.

5. **Update `scripts/scenes/frpc.sh` teardown (`design.md §5.5`)**:
   - Replace `asp_python` + `serverctl.py stop` in `cmd_down()` with native `tmux send-keys -t "=$SESSION:$SERVER_WINDOW" "stop" Enter` (skipped when `pane_dead == 1`) and `STOP_TIMEOUT` wait loop.

6. **Align test suite (`design.md §7–§8`)**:
   - Update affected test modules (`test_instance_process.py`, `test_instance_lifecycle.py`, `test_instance_entrypoints.py`, `test_deployment_backup_policy.py`, `test_python_environment.py`, `test_instance_guard.py`, `test_resource_pack_assets.py`, `test_frpc_scene_*.py`, `test_single_world_scenes.py`, `test_recovery_tooling.py`, etc.).
   - Add direct tests covering: removed CLI verbs exit 2, Linux inheritable-FD lease handoff / Windows foreground console execution, pure offline backup `LeaseBusy` exit 3, and `frpc.sh down` `tmux send-keys stop` without Python.

## Validation Commands

```powershell
# 1. Confirm zero stale references in scripts/
rg -n "instance_readiness|instance_inspect|ControlServer|SuspendedProcess|ensure_previous_exited|_live_owner|ipc\.json|state\.json|launch\.json" scripts/

# 2. Verify CLI surface
python -B scripts/serverctl.py --help

# 3. Verify shell syntax if sh/bash is available
sh -n scripts/scenes/frpc.sh
bash -n scripts/start.sh

# 4. Run full test suite
python -m unittest discover -s tests -v
```

## Risky Files & Rollback Points

- `scripts/instance_process_windows.py` — ensure `durable_replace` keeps exact WinError 5/32 bounded retry behavior (`test_instance_windows_publication.py`).
- `scripts/scenes/frpc.sh` — POSIX `sh` compatibility (no bashisms in `cmd_down`); verify already-dead pane vs live pane vs timeout behavior.
- `scripts/tooling_provenance.py` — `REQUIRED` still includes `scripts/instance_lifecycle.py` and `scripts/serverctl.py`; keep both files present.
- Rollback: standard git revert; no persistent config/data migration occurs.
