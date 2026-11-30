# Technical Design: Native Direct JVM Launcher

## §1 Overview & Architecture Summary

This task replaces the resident Python lifecycle supervisor (`Owner`, loopback `ControlServer` IPC, `Readiness` probing, and OS process/port-table inspection) with a stateless preflight-and-exec launcher (`prd.md` Goal, R1–R7).

- **Linux execution**: `scripts/start.sh` -> `exec python -B scripts/serverctl.py run ...` -> stateless preflight, optional cold-start offline backup, resource-pack projection, identity binding, OS `Lease` acquisition (`flock`) with inheritable FDs -> `os.chdir(context.data_dir)` + `os.execv(argv[0], list(argv))`. Zero resident Python process remains; Paper owns the native TTY and holds both OS file locks until kernel exit (`prd.md` R1).
- **Windows execution**: `scripts/start.cmd` -> `python -B scripts/serverctl.py run ...` -> same stateless preparation and `Lease` acquisition (`LockFileEx`) -> `subprocess.run(argv, cwd=context.data_dir)` inheriting native console `stdin`/`stdout`/`stderr` (no pipes, no threads, no suspended JobObject creation), releasing leases in `finally` and propagating Java's exact exit code (`prd.md` R1).
- **Teardown**: Operators type `stop` directly into Paper's native console; `scripts/scenes/frpc.sh down` sends `stop` to the tmux `server` pane via `tmux send-keys` and waits for `pane_dead == 1` (`prd.md` R4).
- **Offline exclusion**: All mutating offline tools (`run`, `backup`, `adopt`, `apply_config`, `install_runtime`, `select_resource_pack`, `publish_pack`) coordinate exclusively through nonblocking OS file `Lease` locks (`deployment.lock` and `<data_dir>/.instance-control/lease.lock`) (`prd.md` R2, R5).

---

## §2 Module Boundaries & Primary Responsibilities (D1)

Every module touched, kept, or deleted has exactly one primary responsibility:

| Module | Action | Single Primary Responsibility |
| --- | --- | --- |
| `scripts/serverctl.py` | Simplify | Stateless CLI entrypoint dispatching `list`, `run` (with `--check`), `adopt`, and `backup` (`prd.md` R3). |
| `scripts/instance_lifecycle.py` | Simplify | Stateless launch pipeline: `preflight(context)` validation and `run_instance(deployment, instance, world)` execution (leases -> preflight -> optional cold backup -> projection/bind -> `execv` / foreground `subprocess.run`) (`prd.md` R1, R2). |
| `scripts/instance_process.py` | Simplify | Cross-platform OS file lock (`Lease`, `LeaseBusy`, `ProcessSafetyError`, `root_lease_path`, `deployment_lease_path`, `_checked_path`) and same-directory atomic JSON write (`atomic_json`) (`prd.md` R2). |
| `scripts/instance_process_windows.py` | Simplify | Minimal Win32 FFI adapter providing only `lock(fd)` (`LockFileEx`) and `durable_replace(source, destination)` (`MoveFileExW` bounded retry) (`prd.md` R2, AC7). |
| `scripts/instance_readiness.py` | Delete | Removed entirely; no startup log regexes, OS listener tables, or SLP status pings (`prd.md` R2, AC1). |
| `scripts/instance_inspect.py` | Delete | Removed entirely; no `/proc/*/cmdline` or `NtQueryInformationProcess` scanning (`prd.md` R2, AC1). |
| `scripts/backup_instance.py` | Simplify | Pure offline manual backup dispatcher (`dispatch_backup`, `perform_offline_backup`) guarded by deployment + root leases (`prd.md` R5). |
| `scripts/instance_guard.py` | Simplify | Instance identity registration (`registered_context`, `declared_context`, `bind_identity`, `adopt_context`) and lease-backed `offline_writer` context manager, without `launch.json`/`state.json`/foreign-process checks (`prd.md` R2). |
| `scripts/publish_pack.py` | Simplify | Offline immutable resource-pack publisher guarded by deployment + all-instance root leases, without `_live_owner`/`launch.json`/foreign-process checks (`prd.md` R2). |
| `scripts/check_scene.py` | Minor update | Read-only scene preflight delegating to `instance_lifecycle.preflight(context)` without `owned` parameter (`prd.md` R4). |
| `scripts/instance_context.py` | Minor cleanup | Catalog v2 decoding and frozen context resolution; remove unused `ControlReference` / `load_control_reference` while keeping full catalog v2 compatibility for existing `settings/instances.json` (`control_dir`, `timeouts`) (`prd.md` R6). `[ASSUMPTION]` Removing `load_control_reference` is safe because only `serverctl.py status/stop` called it; verify via repository grep before deletion. |
| `scripts/scenes/frpc.sh` | Update `cmd_down` | Native tmux scene lifecycle; `cmd_down` sends `stop` via `tmux send-keys` to live `server` pane and waits for `pane_dead == 1` without Python (`prd.md` R4). |
| `scripts/python_environment.py` / `scripts/python-env.sh` | Minor cleanup | Interpreter resolution (`runtime` mode remains primary; keep `--mode control` accepted as a harmless alias or keep existing signature to avoid breaking `test_python_environment.py` unrelated assertions). `[ASSUMPTION]` Retain `--mode control` CLI flag compatibility in `python_environment.py` / `python-env.sh` so only `frpc.sh down` stops calling it, minimizing blast radius outside R4. |

---

## §3 Dependency Direction & Forbidden Dependencies (D2)

Allowed dependency graph (strictly acyclic, top-to-bottom):

```text
Shell/CMD wrappers (start.sh, start.cmd, backup.sh, backup.cmd, scenes/frpc.sh, scenes/frpc-shared-tcp.sh)
  │
  ├──(runtime check / exec)──► Entrypoints: serverctl.py, backup_instance.py, check_scene.py, publish_pack.py
  │                                │
  │                                ├──► Orchestration: instance_lifecycle.py
  │                                │        │
  │                                │        ├──► Policy/Validation: instance_context.py, paper_profile.py,
  │                                │        │                        verify_runtime.py, select_resource_pack.py,
  │                                │        │                        backup_policy.py, instance_backup.py,
  │                                │        │                        tooling_provenance.py
  │                                │        │
  │                                │        └──► Registration/Guards: instance_guard.py
  │                                │
  │                                └──► OS Primitives: instance_process.py ──► instance_process_windows.py (nt only)
  │                                                    instance_private.py, safe_paths.py
  └──(frpc.sh down)──► tmux directly (NO Python dependency)
```

### Forbidden Reverse & Deleted Dependencies
1. **No cycle between `instance_process.py` and higher layers**: `instance_process.py` and `instance_process_windows.py` MUST NOT import `instance_context`, `instance_lifecycle`, `instance_guard`, `instance_backup`, or `serverctl`.
2. **No upward dependency from `backup_instance.py` to `instance_lifecycle.py`**: `backup_instance.py` MUST NOT import `instance_lifecycle` (previously imported `request` for IPC).
3. **No dependency from `publish_pack.py` to `backup_instance.py`**: `publish_pack.py` MUST NOT import `_live_owner` or `backup_instance`.
4. **No Python dependency in `frpc.sh cmd_down`**: `scripts/scenes/frpc.sh` `cmd_down()` MUST NOT source `python-env.sh` or invoke `serverctl.py`.
5. **Deleted modules**: No module under `scripts/` or `tests/` may import `instance_readiness` or `instance_inspect`.

---

## §4 Non-Goals (D3)

Explicitly out of scope for Child 1 (`prd.md` Out of Scope):
1. Do NOT modify or remove `scripts/paper_profile.py` semantic checks, `scripts/apply_config.py`, `scripts/verify_runtime.py`, `scripts/install_runtime.py`, `scripts/select_resource_pack.py`, `scripts/instance_backup.py` layout6 format, `scripts/backup_recovery.py`, `scripts/tooling_provenance.py` required-file contract, or `scripts/legacy_backup.py` (reserved for Child 2).
2. Do NOT change `settings/instances.json` schema v2 or require operators to edit `control_dir` / `timeouts` fields on existing deployments.
3. Do NOT modify `scripts/scenes/frpc-shared-tcp.sh` HAProxy config generation, TLS certificate inspection, or `scripts/serve_packs.py`.
4. Do NOT implement an automated tmux-based `switch` command or background daemon mode (`prd.md` R1–R3).
5. Do NOT edit `.trellis/spec/` during Phase 2 implementation (spec sync belongs to Phase 3.3).
6. Do NOT perform live deployment or remote SSH mutations on `minecraft-server.lan`.

---

## §5 Detailed Contracts & Data Flow (D4)

### §5.1 `scripts/instance_process.py` & `scripts/instance_process_windows.py`
- **Source**: `prd.md` R2, AC1, AC7; `.trellis/spec/backend/instance-lifecycle.md` (retained `Lease` and `durable_replace` semantics).
- `instance_process.py` exports ONLY:
  - `ProcessSafetyError`, `LeaseBusy`
  - `_checked_path(value)`
  - `root_lease_path(root)` -> `<root>/.instance-control/lease.lock`
  - `deployment_lease_path(control_dir)` -> `<control_dir>/deployment.lock`
  - `Lease(path)` with `.acquire()`, `.close()`, `.held`, context manager (`__enter__`/`__exit__`), plus helper `.set_inheritable()` (calls `os.set_inheritable(self.fd, True)` on POSIX so `os.execv` preserves the open lock FD without calling `LOCK_UN`).
  - `atomic_json(path, document)` (used by `instance_backup.py` for `OWNER.json` and `instance_guard.py` for `identity.json`).
- `instance_process_windows.py` exports ONLY:
  - `lock(fd)` (`LockFileEx` nonblocking exclusive lock on byte 0)
  - `durable_replace(source, destination)` (`MoveFileExW` `REPLACE_EXISTING | WRITE_THROUGH` with 1.0s bounded retry on WinError 5/32, preserving regression contract in `test_instance_windows_publication.py`).
- All `SuspendedProcess`, `JobObject`, `CreatePipe`, `CreateProcessW`, `process_identity`, `alive`, `ensure_previous_exited`, `Child`, and `launch()` code is removed.

### §5.2 `scripts/instance_lifecycle.py`
- **Source**: `prd.md` R1, R2, R6; `.trellis/spec/backend/deployment-backup.md` (cold-start snapshot options).
- Exports:
  - `RuntimeFailure`
  - `Prepared(context, argv, critical, provenance, selected_properties)` (frozen dataclass; `generation` field is no longer needed since no IPC/owner generation exists; pass `generation=None` to `capture_context_provenance`, matching existing cold/manual backup convention in `instance_lifecycle.py:L197` and `backup_instance.py:L53`).
  - `preflight(context, *, tooling=None) -> Prepared`:
    1. `reject_backup_environment()`
    2. `tooling = capture_tooling(context.repository) if tooling is None else validate_tooling_current(context.repository, tooling)`
    3. Verify instance is registered via `instance_guard.registered_context(context.data_dir)` matching `(context.deployment_id, context.instance_id)`.
    4. `_runtime(context)` and `_java(context)` (unchanged).
    5. `critical = validate_semantics(context).critical_sha256` (unchanged; deferred to Child 2).
    6. Read-only resource-pack check via `select_resource_pack.select(..., check=True, ...)`.
    7. Build `argv = [context.java, *context.jvm_args, "-jar", "paper-server.jar", ...]`.
    8. `provenance = capture_context_provenance(context, generation=None, argv=argv, implementation_revision=tooling.revision, tooling=tooling)` and `validate_request(snapshot_request(context, provenance))`.
    9. Return `Prepared(...)`. (No `assert_no_foreign_game`, no `assert_endpoints_available`.)
  - `run_instance(deployment, instance=None, world=None, *, executor=None) -> int`:
    1. `reject_backup_environment()`
    2. `tooling = capture_tooling(deployment.repository)`
    3. Resolve initial `context = deployment.select(instance, world)`.
    4. Acquire `Lease(deployment_lease_path(context.control_dir))` then `Lease(root_lease_path(context.data_dir))`.
    5. Reload fresh deployment under leases (`fresh = load_deployment(deployment.repository, deployment.catalog_path)`), `validate_policy_binding(deployment, fresh)`, re-select `context = fresh.select(instance, world)`, and run `prepared = preflight(context, tooling=tooling)`.
    6. If `context.backup_policy.cold_enabled`:
       - Run `create_snapshot(snapshot_request(context, prepared.provenance, operation="cold"), **snapshot_options(context.backup_policy, "cold"))`.
       - Preserve existing cold-start semantics (`.trellis/spec/backend/deployment-backup.md:L77-L78`): copy failure prints a `WARN` and continues startup; optional mirror failures print `WARN`.
    7. Write resource-pack projection if needed (`select_resource_pack.select(..., check=False, ...)`), and call `instance_guard.bind_identity(context)`.
    8. Launch Java directly:
       - If `executor` callback is injected by unit tests (`executor(argv, cwd, leases)`), invoke it and return its integer exit code. `[ASSUMPTION]` An optional keyword-only `executor=None` hook on `run_instance` allows unit tests to verify argument construction and lease-held execution without spawning a real JVM or patching `os.execv` globally, without adding test-only branches to production behavior (default path calls `_exec_or_run`).
       - Otherwise, call `_exec_or_run(prepared.argv, context.data_dir, (deployment_lease, root_lease))`:
         - **Linux (`os.name != "nt"`)**: mark both leases inheritable (`lease.set_inheritable()`), flush `sys.stdout`/`sys.stderr`, `os.chdir(context.data_dir)`, and `os.execv(prepared.argv[0], list(prepared.argv))`. (Does not return on success; leases remain held by the replaced Java process until exit.)
         - **Windows (`os.name == "nt"`)**: call `subprocess.run(list(prepared.argv), cwd=context.data_dir)` with default `stdin=None, stdout=None, stderr=None` (direct native console inheritance), then return `completed.returncode`; exiting the `with Lease(...)` blocks releases both leases cleanly.

### §5.3 `scripts/serverctl.py`
- **Source**: `prd.md` R3, R5, R6, AC2, AC3, AC6.
- Subcommands:
  - `list` — unchanged JSON output of deployment catalog & backup policy.
  - `run [INSTANCE] [--world NAME] [--check]` — `--check` runs `preflight(context)` and prints JSON `{"code": 0, "message": "preflight passed", "instance": ...}`; without `--check` calls `run_instance(deployment, instance, world)` and exits with its return code (on Linux `os.execv` replaces the process directly).
  - `adopt INSTANCE` — calls `adopt_context(deployment.select(instance, for_start=False))`.
  - `backup INSTANCE` — calls `dispatch_backup(deployment.select(instance, for_start=False))`.
- Global `--check` flag remains supported for `run` only (matches existing CLI grammar `serverctl.py --check run ...` and `serverctl.py run --check ...`).
- Exit codes:
  - `0` success (or Java exit code on `run`)
  - `1` `RuntimeFailure` or backup failure
  - `2` `VerificationError`, `ProcessSafetyError` (non-busy), `OSError`, `ValueError`, argparse usage error
  - `3` `LeaseBusy`
- Removed subcommands (`start`, `switch`, `status`, `stop`, `_owner`) are rejected by `argparse` with exit code `2`.

### §5.4 `scripts/backup_instance.py`, `scripts/instance_guard.py`, `scripts/publish_pack.py`
- **Source**: `prd.md` R2, R5, AC1, AC5.
- `scripts/backup_instance.py`:
  - Remove `_live_owner()`, remove `from instance_lifecycle import request`, remove `from instance_inspect import assert_no_foreign_game`, remove `ensure_previous_exited` calls.
  - `dispatch_backup(context)` acquires `Lease(deployment_lease_path(context.control_dir))` then `Lease(root_lease_path(context.data_dir))` and calls `perform_offline_backup(context, root_lease, deployment_lease, tooling=tooling)`.
  - If the server is running (holding either lease), `LeaseBusy` propagates and CLI prints an error advising the operator to stop the server and exits `3`.
  - Remove unused `owned=None` parameter from `perform_offline_backup` (no caller passes `owned` once live-owner IPC is gone).
- `scripts/instance_guard.py`:
  - Remove `owned_deployment_child`, `assert_no_foreign_game`, `ensure_previous_exited`, and `alive` imports/calls.
  - `adopt_context(context)` holds deployment + root leases; `offline_writer(root, ...)` holds root lease.
- `scripts/publish_pack.py`:
  - Remove `_live_owner`, `assert_no_foreign_game`, and `ensure_previous_exited` imports/calls; retain `Lease` on deployment + every declared instance root before publishing.
  - Update `LeaseBusy` error message to reference stopping the running server rather than "owner".

### §5.5 `scripts/scenes/frpc.sh` (`cmd_down`) & `scripts/check_scene.py`
- **Source**: `prd.md` R4, AC4.
- `scripts/scenes/frpc.sh` `cmd_down()`:
  1. Existing guards stay unchanged: no session -> print message & return 0; no `server` window -> kill session & return 0; `@asp-server-deferred = 1` -> kill session & return 0.
  2. Read current `pane_dead` via `tmux list-panes -t "=$SESSION:$SERVER_WINDOW" -F '#{pane_dead}'`.
  3. If `_dead != 1`:
     - Send graceful console command: `tmux send-keys -t "=$SESSION:$SERVER_WINDOW" "stop" Enter` (if `send-keys` fails, print error and return 1 leaving session intact).
     - Poll `pane_dead == 1` every 2s up to `STOP_TIMEOUT` (`FRPC_STOP_TIMEOUT`).
     - If `_dead != 1` after timeout, print warning `[frpc] WARNING: server did not exit within ${STOP_TIMEOUT}s; session left running` and return `1` (never force-kill!).
  4. If `_dead = 1` (either already dead before `down` or exited after `stop`), kill the tmux session (`tmux kill-session -t "=$SESSION"`).
  5. Zero Python calls in `cmd_down()` — `frpc.sh down` works even if Python/venv is absent.
- `scripts/check_scene.py`:
  - Call `preflight(context)` without `owned=None`.

### §5.6 `scripts/start.sh` & `scripts/start.cmd`
- **Source**: `prd.md` R1, AC3.
- `scripts/start.sh`: Already ends with `exec "$ASP_PYTHON" -B "$SCRIPT_DIR/serverctl.py" "${ARGS[@]}"`. Since `serverctl.py run` now `os.execv`s Java, the process chain is `bash -> exec python -> exec java`: only the single Java process remains in the tmux pane. Update header comment to reflect direct handoff.
- `scripts/start.cmd`: Already runs `"%ASP_PYTHON%" -B "%SCRIPT_DIR%serverctl.py" run ...` and preserves `%errorlevel%` + `-pause`. Update header comment only.

---

## §6 Explicit Deviations from Existing `.trellis/spec/` & Baseline (D7)

This ticket intentionally changes the following established `.trellis/spec/` contracts per user-approved architectural simplification (`prd.md` Goal, R1–R5):

| Existing Spec / Baseline Contract | Change in Child 1 | Rationale |
| --- | --- | --- |
| `.trellis/spec/backend/instance-lifecycle.md` §2–§3 (`serverctl start/switch/status/stop`, resident Python `Owner`, loopback IPC, `Readiness` gate, `SuspendedProcess` JobObject, `launch.json`/`state.json`/`ipc.json`) | Removed in favor of stateless `serverctl run` + direct `os.execv` (Linux) / foreground `subprocess.run` (Windows) + OS `Lease` locks only. | Resident owner + brittle stdout regex readiness caused production outage killing a healthy server with an active player; single-JVM deployment does not need a custom process manager or IPC daemon (`prd.md` Goal, R1–R3). |
| `.trellis/spec/backend/frpc-scenes.md` §1 (`cmd_down` authenticates `serverctl.py stop` and requires Python) | `frpc.sh down` reverts to native `tmux send-keys "stop" Enter` + waiting for `pane_dead == 1`, with zero Python dependency. | Removes coupling between scene teardown and a Python IPC daemon; works natively with Paper's TTY console (`prd.md` R4). |
| `.trellis/spec/backend/deployment-backup.md` §3 (`dispatch_backup` routes live owner over IPC; `perform_offline_backup` runs `assert_no_foreign_game` and `ensure_previous_exited`) | `dispatch_backup` always acquires deployment + root OS `Lease` locks and runs offline backup directly; busy lease returns exit `3`. | Without a resident owner, OS file locks held by the live JVM (Linux inherited `flock` / Windows foreground wrapper `LockFileEx`) provide direct exclusion without IPC or process-table scanning (`prd.md` R2, R5). |
| `.trellis/spec/backend/python-entry-environment.md` §2–§3 (`_owner --owner-generation`, detached owner PID/IPC readiness, live-owner stop requiring Python) | Detached `_owner` flow and Python requirement on scene `down` are removed; `ASP_PYTHON` / `settings/python.path` / `.venv` resolution for `start.*`, `backup.*`, and scene `up` preflight remains unchanged. | No detached Python owner exists anymore (`prd.md` R1, R4). |

Spec files under `.trellis/spec/` are NOT edited during Phase 2 implementation; they will be updated in Phase 3.3 (`trellis-update-spec`) after Code Review passes.

---

## §7 Acceptance Criteria Coverage Matrix (D6)

| PRD AC | Design Section | Mechanical Verification |
| --- | --- | --- |
| **AC1** (deleted files & zero stale symbol refs) | `§2`, `§3`, `§5.1`, `§5.4` | Assert `scripts/instance_readiness.py` and `scripts/instance_inspect.py` do not exist; `rg` across `scripts/` returns 0 matches for deleted symbols/files (`instance_readiness`, `instance_inspect`, `ControlServer`, `Owner`, `Readiness`, `SuspendedProcess`, `ensure_previous_exited`, `_live_owner`, `ipc.json`, `state.json`, `launch.json`). |
| **AC2** (`serverctl.py` stateless CLI surface) | `§2`, `§5.3` | Unit tests invoke `serverctl.main` for `list`, `run --check`, `adopt`, `backup` (exit 0) and assert `start`, `switch`, `status`, `stop`, `_owner` exit with code `2`. |
| **AC3** (direct JVM execution & lease lifetime) | `§5.1`, `§5.2`, `§5.6` | Unit tests verify: (a) on Linux path, `Lease.set_inheritable()` + `os.chdir` + `os.execv` handoff keeps lock held by real disposable child process (concurrent `Lease.acquire` raises `LeaseBusy` / exit `3` while child runs, and succeeds after child exits); (b) on Windows path, foreground `subprocess.run` runs with `stdin=None, stdout=None, stderr=None`, holds leases during execution, releases on exit, and propagates non-zero exit code. |
| **AC4** (`frpc.sh down` tmux `stop` without Python) | `§5.5` | Scene tests (`test_frpc_scene_manifest.py`, `test_frpc_scene_spawn.py`, `test_instance_entrypoints.py`) assert `down` sends `stop` via `tmux send-keys` with no Python on PATH / invalid `ASP_PYTHON`, skips `send-keys` when `pane_dead=1`, kills session once `pane_dead=1`, and returns `1` leaving session alive on timeout. |
| **AC5** (pure offline backup & `LeaseBusy` exit 3) | `§5.4` | `test_deployment_backup_policy.py` asserts `dispatch_backup` / `serverctl.py backup` succeeds offline under leases and exits `3` when either deployment or root lease is held. |
| **AC6** (catalog v2 zero-migration compatibility) | `§2`, `§5.3` | Tests with existing catalog v2 fixtures containing `control_dir` and `timeouts` pass `serverctl.py run --check`, `check_scene.py`, `serverctl.py list`, and `serverctl.py backup`. |
| **AC7** (minimal `instance_process_windows.py`) | `§5.1` | Inspect `scripts/instance_process_windows.py` exports (`lock`, `durable_replace` only); run `test_instance_windows_publication.py` and `test_instance_process.py`. |
| **AC8** (full test suite green) | `§2`, `§8` | `python -m unittest discover -s tests` exits `0` with zero failures/errors. |

---

## §8 Scope Control, File Inventory & Rollback (D8)

### Files Deleted
- `scripts/instance_readiness.py`
- `scripts/instance_inspect.py`
- `tests/test_instance_readiness.py`
- `tests/test_instance_background.py`
- `tests/test_instance_switch.py`
- `tests/test_native_instance_runtime.py`
- `tests/native_instance_runtime.py`

### Files Modified
- Production scripts:
  - `scripts/instance_process.py`
  - `scripts/instance_process_windows.py`
  - `scripts/instance_lifecycle.py`
  - `scripts/serverctl.py`
  - `scripts/backup_instance.py`
  - `scripts/instance_guard.py`
  - `scripts/publish_pack.py`
  - `scripts/check_scene.py`
  - `scripts/instance_context.py` (remove `ControlReference`/`load_control_reference` only if unreferenced)
  - `scripts/start.sh` (header comment only)
  - `scripts/start.cmd` (header comment only)
  - `scripts/scenes/frpc.sh` (`cmd_down` only)
- Test files updated to match the simplified contracts (removing obsolete owner/IPC/readiness/switch/foreign-process test cases and adding direct-launch + lease-handoff + tmux-stop assertions):
  - `tests/test_instance_process.py`
  - `tests/test_instance_lifecycle.py`
  - `tests/test_instance_entrypoints.py`
  - `tests/test_deployment_backup_policy.py`
  - `tests/test_python_environment.py`
  - `tests/test_instance_guard.py`
  - `tests/test_resource_pack_assets.py`
  - `tests/test_frpc_scene_manifest.py` / `tests/test_frpc_scene_spawn.py` / `tests/test_frpc_shared_tcp_scene.py` / `tests/test_single_world_scenes.py` (only where `down` or `preflight` assertions depended on `serverctl stop` or `instance_readiness`)
  - `tests/test_recovery_tooling.py` (only if it referenced deleted `instance_readiness.py` / `instance_inspect.py` or owner tooling drift)
  - `tests/test_removed_admission.py`: replace `Services().revalidate(...)` with the stateless `preflight` re-check retained by §5.2, remove the retired `start` / `switch` entries from the `--check` CLI loop (they must fail with exit 2 under AC2), and remove obsolete helper imports/calls that no longer exist.
  - `tests/test_apply_config.py`: replace removed `instance_inspect.assert_no_foreign_game` and `instance_guard.owned_deployment_child` assertions with the lease-only contracts in §5.4; remove `test_incomplete_child_launch_refuses_mutation`'s obsolete `launch.json` refusal expectation once `offline_writer` no longer calls `ensure_previous_exited` (§5.4). The remaining offline-writer lease tests stay aligned with the same root-lease contract.
  - `tests/fixtures/instance_process_helper.py`: delete the `owner` / `lifecycle_owner` harness modes that require `SuspendedProcess`, `process.launch`, `instance_lifecycle.Owner`, and `serverctl.run_owner` (§5.1, §5.2, §5.3). `tests/test_instance_process.py` and `tests/test_instance_lifecycle.py` must either stop importing this fixture or retain only the disposable child mode needed by the new lease-handoff tests; no retained test may depend on removed owner/process primitives.

### Rollback
- All changes are self-contained on Git; no on-disk schema migration of `settings/instances.json`, `instances/`, or `backups/` is performed. Rolling back requires only reverting the commit(s) cleanly.
