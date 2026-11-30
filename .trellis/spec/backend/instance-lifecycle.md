# Isolated instance lifecycle

## 1. Scope and trigger

Applies to `serverctl.py`, instance context/process/lifecycle/backup modules,
Paper semantic checks, launch/backup wrappers, offline writers and server-owning
scenes. Every operational deployment requires catalog v2, including one server.
Backup policy/evidence: [deployment-backup.md](deployment-backup.md).
Velocity has additional performance cost and remains deferred; Geyser-Spigot
runs inside the selected Paper JVM. No proxy/lobby JVM is provisioned.

## 2. Signatures

```text
python -B scripts/serverctl.py list
python -B scripts/serverctl.py run [INSTANCE] [--world NAME] [--check]
python -B scripts/serverctl.py adopt INSTANCE
python -B scripts/serverctl.py backup INSTANCE
scripts/start.sh [--instance ID] [--world NAME]
scripts/start.cmd [--instance ID] [--world NAME] [-pause]
scripts/backup.sh [SERVER_DIR] [--instance ID]
scripts/backup.cmd [SERVER_DIR] [--instance ID]
```

Retired lifecycle verbs (`start`, `switch`, `status`, `stop`, `_owner`) are
rejected with usage exit code `2`. Backup chooses a raw directory OR an
instance ID, never both. Python 3.11+ and Linux or Windows are required.
Catalog semantic checks use pinned `PyYAML==6.0.3` from `requirements.txt`.

## 3. Contracts

`instance_context.py` owns strict catalog/profile decoding and frozen resolved
paths. Missing/v1 catalog requires offline migration. Malformed, unreadable,
linked or incomplete catalog refuses without fallback. Existing catalog v2
files (including `control_dir` and optional `timeouts`) load without migration.
The exact root-profile adapter is only `legacy`, `profile: "."`,
`directory: "server"`. Other profiles contain complete locks/templates; no YAML
inheritance exists. Operational `profiles/<id>/` bundles are deployment-local
ignored inputs, not public version directories.

`paper_profile.py` owns semantic Paper/Geyser checks with the shared Java
Properties parser and safe YAML reader. Duplicate keys, aliases, merges, custom
tags and incorrect native types refuse. Entry owns the three native ports and
advertised address; settings/CLI/render-environment duplicates refuse. Normal
operation has no admission model, report paths, publication command or
acceptance status.

`instance_process.py` owns nonblocking OS file leases (`deployment.lock` under
`control_dir` and `.instance-control/lease.lock` under each instance root) and
same-directory `atomic_json`. Never unlink lock files. Linux uses nonblocking
`fcntl.flock(LOCK_EX | LOCK_NB)` and marks both lease FDs inheritable via
`Lease.set_inheritable()` before `os.execv` (never calling `LOCK_UN`), so the
Java process itself holds both locks until kernel process exit. Windows uses
`instance_process_windows.py`, which provides only `lock(fd)` (`LockFileEx`)
and `durable_replace(source, destination)` (`MoveFileExW` `REPLACE_EXISTING |
WRITE_THROUGH` with a 1-second monotonic bounded retry on WinError 5/32). There
is no `SuspendedProcess`, JobObject launcher, `launch.json`, `state.json`,
`ipc.json`, `instance_readiness.py`, or `instance_inspect.py`.

`instance_guard.py` resolves registered raw paths back to their catalog and
unmarked paths to an exact declared v2 root. Undeclared/nested paths refuse.
Install/apply, adoption, and mutating standalone pack selection coordinate
solely through OS `Lease` locks. Declared adoption is explicit and offline; it
does not move data or render templates.

`instance_lifecycle.py` owns the stateless preflight and direct launch
pipeline:
- `preflight(context, *, tooling=None)` runs read-only validation of backup
  environment, tooling inventory, instance adoption, runtime lock, Java major,
  Paper/Geyser semantics, resource-pack selection, and backup request safety.
- `run_instance(deployment, instance=None, world=None, *, executor=None)`
  acquires the deployment lease then instance root lease, reloads and runs
  `preflight`, performs an optional cold-start offline layout6 snapshot if
  enabled (warning and continuing on copy failure), writes any world
  resource-pack properties projection, binds instance identity, and then hands
  off directly to the Paper JVM:
  - **Linux**: sets both lease FDs inheritable, flushes stdio, changes cwd to
    `context.data_dir`, and calls `os.execv(argv[0], list(argv))`. No resident
    Python process remains; Paper owns the native TTY directly.
  - **Windows**: runs `subprocess.run(list(argv), cwd=context.data_dir)` with
    inherited native console `stdin`/`stdout`/`stderr` (no pipes), releases
    leases in `finally`, and propagates Java's exit code.

There is no resident Python supervisor, loopback IPC server, background daemon,
startup readiness probe, or automated online switch. Operators stop Paper
directly in its console (`stop`) or via `scripts/scenes/frpc.sh down` (`tmux
send-keys stop` + bounded `pane_dead` wait). Switching instances or worlds is
an explicit stop followed by starting the target `--instance` / `--world` while
leaving independent frp/HAProxy/packs windows intact.

All manual backup routes share `backup_instance.dispatch_backup(context)`,
which acquires deployment and root OS `Lease` locks and runs offline layout6
backup directly. If the server is running and holds its leases, backup fails
with `LeaseBusy` (exit `3`).

Scenes preflight via `check_scene.py` (`instance_lifecycle.preflight`) before
sidecars and forward instance/world selection to `scripts/start.sh`. Scene
`down` requires no Python.

Interpreter selection follows [python-entry-environment.md](python-entry-environment.md).

## 4. Validation and errors

| Condition | Outcome |
| --- | --- |
| Invalid profile/settings/save/runtime/Java | Refuse preflight (exit 2) before launching JVM |
| Held deployment or instance lease | `LeaseBusy` (exit 3); no concurrent JVM or offline mutation |
| Retired CLI verb (`start`, `switch`, `status`, `stop`, `_owner`) | Usage refusal (exit 2) |
| Cold-start backup copy failure | Print warning and continue JVM launch |
| Missing/v1 catalog | Refuse with migration guidance (exit 2) |
| Retired admission file/reference malformed, missing, linked or unreadable | Not consulted by normal operation |
| Required source/runtime/native/pack file unsafe or changed | Refuse with safety checks (exit 2) |

Exit codes: `0` success (or Java exit code on `run`), `1` runtime/backup
failure, `2` invalid/unsafe preflight or usage error, `3` lease busy.

## 5. Good/base/bad cases

- Base: catalog v2 declares `main` (or `legacy` at `server/`), one shared
  backup policy, and explicit host settings.
- Good: `start.sh --instance main --world trials` runs stateless preflight,
  acquires `flock` leases, and `os.execv`s Paper directly with native TTY;
  concurrent `serverctl.py backup main` returns exit `3` until Paper exits.
- Bad: point two instances at one writable save/plugin database.
- Bad: reintroduce console stdout regexes as a hard startup readiness gate or
  spawn a resident Python pipe wrapper around Paper's TTY.

## 6. Required tests

- `test_instance_process.py`: nonblocking `Lease` exclusion, `LeaseBusy`,
  `set_inheritable()` POSIX handoff to a disposable child process (busy while
  running, released immediately on exit), and `atomic_json`.
- `test_instance_windows_publication.py`: `durable_replace` WinError 5/32
  bounded retry against a real destination read handle.
- `test_instance_lifecycle.py`: stateless `preflight`, `run_instance` lease
  ordering, optional cold-start backup, direct `execv` / Windows foreground
  invocation, and exit-code propagation.
- `test_instance_entrypoints.py`, `test_removed_admission.py`,
  `test_deployment_backup_policy.py`, `test_frpc_scene_manifest.py`,
  `test_python_environment.py`, `test_instance_guard.py`,
  `test_apply_config.py`, `test_resource_pack_assets.py`,
  `test_recovery_tooling.py`: CLI surface (`list`/`run`/`adopt`/`backup` only,
  retired verbs exit `2`), pure offline backup `LeaseBusy` exit `3`, lease-only
  offline writers, and Python-free `frpc.sh down` bounded `tmux send-keys stop`.

## 7. Wrong versus correct

Wrong: wrap Paper in a resident Python owner reading stdout pipes and killing
the JVM when a console log regex times out.
Correct: run stateless preflight, acquire OS file `Lease` locks, and hand off
directly to Paper via `os.execv` (Linux with inheritable FDs) or native
console `subprocess.run` (Windows).

Wrong: scan OS process or port tables (`NtQueryInformationProcess`, `/proc/net`,
`iphlpapi`) to infer whether an instance is running.
Correct: rely on nonblocking OS `Lease` locks (`flock` / `LockFileEx`) held by
the active launch and all offline mutators.
