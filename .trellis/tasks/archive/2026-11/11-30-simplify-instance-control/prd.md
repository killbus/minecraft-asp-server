# Simplify instance lifecycle control plane (Parent)

## Goal

Eliminate over-engineered Python glue across instance lifecycle management, startup verification, and offline backup so the server operates as a native, simple, single-JVM deployment: direct Paper + Geyser execution with native TTY, thin stateless operational scripts, and minimal maintenance surface.

## Confirmed Facts

- Production (`minecraft-server.lan`) runs a single Paper 26.2 + Geyser-Spigot JVM behind independent `tmux` entry sidecars (`frpc` + HAProxy mux + TLS + `serve_packs.py`), configured via catalog v2 (`settings/instances.json`).
- A production outage (`ERROR: local readiness timed out`) occurred when the resident Python lifecycle owner (`scripts/instance_lifecycle.py` + `scripts/instance_readiness.py`) failed to match Paper's console `stdout` format (`[HH:MM:SS INFO]: ...` vs `latest.log`'s `[HH:MM:SS] [Server thread/INFO]: ...`) and shut down a healthy server with an active Bedrock player after 180 seconds.
- `scripts/` currently contains ~8,000 lines of Python across three heavy glue layers:
  1. Resident control plane (~1,800 lines): `instance_lifecycle.py`, `instance_readiness.py`, `serverctl.py`, `instance_process.py`, `instance_process_windows.py`, `instance_inspect.py`.
  2. Heavy startup semantic/registration guards (~1,500 lines): `paper_profile.py`, `instance_guard.py`, `instance_context.py` control/adoption ceremony.
  3. Heavy backup provenance/recovery ceremony (~3,400 lines): `instance_backup.py`, `backup_recovery.py`, `tooling_provenance.py`, `legacy_backup.py`.

## Child Task Map

| Order | Child Task | Deliverable | Status |
| --- | --- | --- | --- |
| 1 | `11-30-native-direct-jvm-launcher` | Remove resident Python owner, IPC, readiness gate, and OS process/port tables; run Paper directly with OS file locks and tmux `stop` | Planning |
| 2 | `11-30-simplify-config-and-backup` | Remove heavy startup YAML semantic gate, adopt/guard ceremony, and provenance/recovery backup bloat in favor of thin native tools (depends on Child 1 completion) | Planning |

## Cross-Child Acceptance Criteria

- [ ] No resident Python lifecycle supervisor or IPC server runs alongside the Paper JVM on Linux (`exec java` handoff with native TTY).
- [ ] Starting, stopping, backing up, and switching worlds/instances work cleanly through thin stateless scripts without false readiness kills.
- [ ] Existing Linux production deployment (`minecraft-server.lan`, `frpc-shared-tcp.sh`) and Windows foreground launcher (`start.cmd`, `backup.cmd`) operate cleanly.
- [ ] `.trellis/spec/` and operator docs reflect the simplified native architecture after both children complete.
