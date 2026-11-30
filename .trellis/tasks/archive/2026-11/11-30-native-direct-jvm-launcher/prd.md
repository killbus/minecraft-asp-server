# Native direct JVM launcher

## Goal

Remove the resident Python lifecycle supervisor, loopback IPC control server, startup readiness gate, and OS process/port-table scanners so that Paper + Geyser runs directly as the foreground JVM with native TTY/console I/O, guarded solely by OS file locks (`Lease`). Existing production `settings/instances.json` (catalog v2), runtime/config/semantic preflight, and offline layout6 backup remain operational without migration in this child task.

## Confirmed Facts

- Baseline commit: `e99f184f328aaaf19af14174181cee99e51487a5`.
- Production (`minecraft-server.lan`) uses catalog v2 (`settings/instances.json`) with `scripts/scenes/frpc-shared-tcp.sh up --scene ... --instance main --proxy-protocol --tls-cert ... --strict-sni --serve-packs --world trials`.
- Currently `scripts/start.sh` (`L38`) and `scripts/start.cmd` (`L48`) invoke `scripts/serverctl.py run`, which starts a resident Python parent (`Owner` + `ControlServer` IPC + stdin/stdout pipes + `Readiness` polling in `scripts/instance_lifecycle.py`).
- `scripts/instance_readiness.py` (`L26-L28`, `L335`) matches `logs/latest.log`'s `[HH:MM:SS] [Server thread/INFO]:` format against Paper's console `stdout` (`[HH:MM:SS INFO]:`), causing a 180s timeout that shut down a healthy production server with a connected player.
- `scripts/scenes/frpc.sh` starts the server window via `bash scripts/start.sh` (`L852`, `L861`) and stops it in `cmd_down()` via `serverctl.py stop` (`L1123-L1127`) before polling `pane_dead == 1` (`L1128-L1146`).
- `scripts/scenes/frpc-shared-tcp.sh` preflights via `scripts/check_scene.py` (`L48-L49`, calling `instance_lifecycle.preflight`), starts frpc/HAProxy/packs sidecars, then launches `bash scripts/start.sh` (`L1526`).
- `scripts/backup_instance.py` (`L90-L105`) routes backup over owner IPC when `_live_owner` is true, and otherwise runs `perform_offline_backup` under deployment and root leases.
- `scripts/instance_guard.py` (`L104-L157`) and `scripts/publish_pack.py` (`L62-L78`) check `_live_owner`, `ensure_previous_exited`, and `assert_no_foreign_game` alongside OS `Lease` acquisition.
- `scripts/tooling_provenance.py` (`L19-L20`) requires `requirements.txt`, `scripts/serverctl.py`, `scripts/instance_backup.py`, `scripts/instance_context.py`, and `scripts/instance_lifecycle.py` to exist in the operational script inventory.
- On Linux, `Lease` (`scripts/instance_process.py:L97-L103`) uses nonblocking `fcntl.flock(LOCK_EX | LOCK_NB)`; making those file descriptors inheritable before `os.execv` keeps both leases held by the Java process itself until kernel process exit.

## Requirements

- **R1. Direct JVM Execution Without Resident Python Owner**:
  - `serverctl.py run [INSTANCE] [--world NAME]` performs stateless preflight, acquires deployment + instance root OS file leases, performs optional cold-start offline backup (if configured), writes any required world resource-pack properties projection, binds instance identity, and then hands off directly to Paper Java:
    - On Linux: sets both lease FDs inheritable (`os.set_inheritable(fd, True)`), changes working directory to `context.data_dir`, and replaces the Python process via `os.execv` so zero resident Python process remains and Paper owns the native TTY directly.
    - On Windows: runs Java directly in the foreground via `subprocess.run(argv, cwd=context.data_dir)` inheriting native console `stdin`/`stdout`/`stderr` (no pipes, no background reader threads, no suspended JobObject creation), releases leases after Java exits, and propagates Java's exit code.
  - `scripts/start.sh` and `scripts/start.cmd` keep their existing CLI flags (`--instance ID`, `--world NAME`, and `-pause` on Windows) and exit codes (`0` / Java exit code, `2` invalid preflight/usage, `3` lease busy).
- **R2. Remove Resident Control Plane, IPC, Readiness, and Process/Port Scanning**:
  - Delete `scripts/instance_readiness.py` completely (no log regexes, no `iphlpapi` ctypes port tables, no `/proc/net` parsing, no Minecraft SLP probe).
  - Delete `scripts/instance_inspect.py` completely (no `/proc/*/cmdline` or `NtQueryInformationProcess` process scanning).
  - Remove `Owner`, `ControlServer`, `request()`, `Readiness`, `switch`, `start`, `_owner`, `status`, `stop`, `_console`, `run_owner`, `background_start`, `_status`, `state.json`, `ipc.json`, `launch.json`, `owner.log`, and `generations/` creation from `scripts/instance_lifecycle.py` and `scripts/serverctl.py`.
  - Remove `SuspendedProcess`, `process_identity`, `alive`, `ensure_previous_exited`, `Child`, and `launch()` from `scripts/instance_process.py` and `scripts/instance_process_windows.py`; keep only `ProcessSafetyError`, `LeaseBusy`, `_checked_path`, `root_lease_path`, `deployment_lease_path`, `Lease`, `atomic_json`, and the minimal Windows `lock()` + `durable_replace()` helpers.
  - Remove obsolete IPC/owner/foreign-process checks (`_live_owner`, `ensure_previous_exited`, `assert_no_foreign_game`, `owned_deployment_child`) from `scripts/backup_instance.py`, `scripts/instance_guard.py`, and `scripts/publish_pack.py`; concurrency exclusion uses OS `Lease` locks exclusively.
- **R3. Stateless `serverctl.py` CLI Surface**:
  - Retain only stateless subcommands:
    - `list`
    - `run [INSTANCE] [--world NAME] [--check]`
    - `adopt INSTANCE`
    - `backup INSTANCE`
  - Preserve `--check` read-only preflight behavior (exit `0` on pass, `2` on invalid/unsafe preflight).
  - Preserve exit codes: `0` success, `1` runtime/backup failure, `2` invalid/unsafe preflight or bad arguments, `3` lease busy.
- **R4. Native Scene Teardown (`scripts/scenes/frpc.sh`)**:
  - `frpc.sh down` no longer requires Python or calls `serverctl.py stop`.
  - When a live non-deferred `server` window exists (`pane_dead != 1`), `frpc.sh down` sends `stop` + Enter to the `server` tmux pane via `tmux send-keys` and polls `pane_dead == 1` up to `FRPC_STOP_TIMEOUT` (`STOP_TIMEOUT`); if the server pane is already dead (`pane_dead == 1`), it skips `send-keys` and kills the session; if the pane does not exit before timeout, it prints a warning, returns `1`, and leaves the session and sidecars intact (never force-kills).
  - `frpc-shared-tcp.sh` preflight (`scripts/check_scene.py`) continues to validate entry/packs/runtime/config before starting sidecars, without endpoint/foreign-process scanning.
- **R5. Pure Offline Backup Dispatch**:
  - `scripts/backup_instance.py` (`dispatch_backup`) and `scripts/serverctl.py backup INSTANCE` acquire the deployment lease and instance root lease and run `perform_offline_backup` directly.
  - If the server is currently running (holding its leases), backup fails cleanly with `LeaseBusy` (exit code `3`) telling the operator to stop the server first.
- **R6. Production Catalog v2 Zero-Migration Compatibility**:
  - Existing `settings/instances.json` files (including `control_dir`, `timeouts`, `deployment_id`, `entry`, `backup`, `instances`) continue to load cleanly with zero manual edits required on `minecraft-server.lan`.
  - `scripts/tooling_provenance.py` continues to pass because `scripts/serverctl.py`, `scripts/instance_backup.py`, `scripts/instance_context.py`, `scripts/instance_lifecycle.py`, and `requirements.txt` remain present.
- **R7. Test Suite & Harness Alignment**:
  - Remove obsolete tests and harnesses that exclusively tested removed resident-owner/IPC/readiness/switch/background/Windows-Job features (`test_instance_readiness.py`, `test_instance_background.py`, `test_instance_switch.py`, `test_native_instance_runtime.py`, `native_instance_runtime.py`).
  - Update remaining tests (`test_instance_process.py`, `test_instance_lifecycle.py`, `test_instance_entrypoints.py`, `test_deployment_backup_policy.py`, `test_python_environment.py`, `test_frpc_scene_*.py`, `test_instance_guard.py`, `test_resource_pack_assets.py`, etc.) to assert the new stateless direct-launch, lease-only exclusion, and tmux `send-keys stop` contracts.

## Acceptance Criteria

- [ ] **AC1**: `scripts/instance_readiness.py` and `scripts/instance_inspect.py` do not exist; no file under `scripts/` imports or references `instance_readiness`, `instance_inspect`, `ControlServer`, `Owner`, `Readiness`, `SuspendedProcess`, `ensure_previous_exited`, `_live_owner`, `ipc.json`, `state.json`, or `launch.json`.
- [ ] **AC2**: `python -B scripts/serverctl.py --help` exposes only `list`, `run`, `adopt`, `backup`; invoking removed commands (`start`, `switch`, `status`, `stop`, `_owner`) exits non-zero with usage error (exit `2`).
- [ ] **AC3**: Running `serverctl.py run [INSTANCE] [--world NAME]` executes preflight, optional cold-start backup, pack projection, and identity binding, then on Linux replaces itself via `os.execv` with both deployment and root `Lease` FDs inheritable (zero Python parent process remains; concurrent `run` or `backup` fails with `LeaseBusy` exit `3` while the launched process runs, and succeeds immediately after it exits), and on Windows runs the child directly in foreground inheriting native `stdin`/`stdout`/`stderr` (no pipes) while holding leases and propagating the child exit code.
- [ ] **AC4**: `scripts/scenes/frpc.sh down` stops a live `server` pane by sending `stop` via `tmux send-keys` without requiring Python, waits for `pane_dead == 1` up to `FRPC_STOP_TIMEOUT`, skips `send-keys` if `pane_dead == 1`, and leaves the session intact returning `1` on timeout.
- [ ] **AC5**: `scripts/backup_instance.py` / `scripts/serverctl.py backup` performs offline backup directly under deployment + root leases and returns exit `3` (`LeaseBusy`) when a running instance holds the lease.
- [ ] **AC6**: Existing catalog v2 `settings/instances.json` fixtures (containing `control_dir` and `timeouts`) pass `serverctl.py run --check`, `scripts/check_scene.py`, `serverctl.py list`, and `serverctl.py backup` without schema migration.
- [ ] **AC7**: `scripts/instance_process_windows.py` retains only `lock()` and `durable_replace()` (and Windows atomic replacement regression test `test_instance_windows_publication.py` passes).
- [ ] **AC8**: The full remaining unit test suite (`python -m unittest discover -s tests`) passes cleanly with zero failures or errors.

## Out of Scope

- Simplifying `paper_profile.py` startup semantic checks, `instance_guard.py` adoption ceremony, `instance_backup.py` layout6 provenance/recovery, `tooling_provenance.py`, or `legacy_backup.py` (deferred to Child 2: `11-30-simplify-config-and-backup`).
- Changing `settings/instances.json` schema v2 fields or requiring migration of `minecraft-server.lan` configs.
- Modifying `scripts/scenes/frpc-shared-tcp.sh` HAProxy/TLS/packs routing or `scripts/serve_packs.py`.
- Modifying `.trellis/spec/` files during implementation (spec updates happen in Phase 3.3 after implementation passes review).
- Deploying to `minecraft-server.lan` (operator rollout happens after implementation and verification).
