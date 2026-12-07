# Isolated instance lifecycle

## 1. Scope and trigger

Applies to `serverctl.py`, instance context/process/lifecycle/backup modules,
launch/backup wrappers, offline writers and server-owning scenes. Every
operational deployment requires catalog v2, including one server. Backup
policy/snapshot format: [deployment-backup.md](deployment-backup.md). Velocity
has additional performance cost and remains deferred; Geyser-Spigot runs inside
the selected Paper JVM. No proxy/lobby JVM is provisioned.

## 2. Signatures

```text
python -B scripts/serverctl.py list
python -B scripts/serverctl.py run [INSTANCE] [--check]
python -B scripts/serverctl.py backup INSTANCE
python -B scripts/serverctl.py restore INSTANCE [--revision N] [--target INDEX] [--to DIR] [--dry-run] [--chunks]
scripts/start.sh [--instance ID]
scripts/start.cmd [--instance ID] [-pause]
scripts/backup.sh [SERVER_DIR] [--instance ID]
scripts/backup.cmd [SERVER_DIR] [--instance ID]
```

Retired lifecycle verbs (`adopt`, `start`, `switch`, `status`, `stop`,
`_owner`) and the retired `--world` option are rejected with usage exit code `2`
(`per-world per-instance`: each native world save belongs to its own catalog v2
instance so stateful plugins such as CoreProtect and GriefPrevention remain
isolated per world). Backup chooses a raw directory OR an instance ID, never both.
All operational scripts require Python 3.11+ standard library only (zero
third-party pip packages; `PyYAML` is retired).

## 3. Contracts

`instance_context.py` owns strict catalog/profile decoding, frozen resolved
paths, `read_native_level_name(directory)` (via the shared `select_resource_pack.read_properties`
parser), and `validate_single_world(data_dir, selected_world=None)` (refusing
multiple top-level `level.dat` native saves other than companion `_nether`/`_the_end`
dimensions under one instance). Missing/v1 catalog requires offline migration. Malformed, unreadable,
linked or incomplete catalog refuses without fallback. Existing catalog v2
files (including `control_dir` and optional `timeouts`) load without migration.
Every instance must declare an explicit `profiles/<profile-id>` bundle with
complete locks, templates, and an on-disk `profile.json` (the historical
`profile: "."` root adapter is retired). No YAML inheritance exists.
Git-tracked public reference bundles live under `baselines/<profile-id>/`, while
operational `profiles/<id>/` bundles are deployment-local ignored inputs. Paper
and Geyser own their native YAML configuration files (`paper_profile.py` is
retired).

`instance_process.py` owns nonblocking OS file leases (`deployment.lock` under
`control_dir` and `.instance-control/lease.lock` under each instance root) and
same-directory `atomic_json`. Never unlink lock files. Linux uses nonblocking
`fcntl.flock(LOCK_EX | LOCK_NB)` and marks both lease FDs inheritable via
`Lease.set_inheritable()` before `os.execv` (never calling `LOCK_UN`), so the
Java process itself holds both locks until kernel process exit. Windows uses
`instance_process_windows.py`, which provides only `lock(fd)` (`LockFileEx`)
and `durable_replace(source, destination)` (`MoveFileExW` `REPLACE_EXISTING |
WRITE_THROUGH` with a 1-second monotonic bounded retry on WinError 5/32).

`instance_guard.py` resolves raw paths strictly against declared catalog v2
roots (`declared_context`, rejecting undeclared or nested descendant paths),
validates selected source paths (`validate_selected_paths`), and coordinates
offline mutators (`apply_config`, `install_runtime`, `select_resource_pack`)
through root `Lease` locks (`offline_writer`). There is no `adopt` command or
`.instance-control/identity.json` marker: any declared catalog v2 instance can
be started, backed up, or configured directly.

`instance_lifecycle.py` owns the stateless preflight and direct launch
pipeline:
- `preflight(context)` runs read-only validation of backup environment,
  `runtime.lock.json` SHA-256 integrity, Java major version, resource-pack
  selection, and backup target path safety.
- `run_instance(deployment, instance=None, *, executor=None)`
  acquires the deployment lease then instance root lease, reloads and runs
  `preflight`, performs an optional cold-start offline snapshot via
  `instance_backup.create_snapshot(..., operation="cold")` if enabled (distinguishing
  primary `pre-start primary backup failed` vs optional mirror `optional snapshot mirror`
  warnings and continuing on failure), refreshes any resource-pack properties
  projection via `select(..., check=False)`, and then hands off directly to the
  Paper JVM without passing `--world` (Paper reads `server.properties` `level-name`):
  - **Linux**: sets both lease FDs inheritable, flushes stdio, changes cwd to
    `context.data_dir`, and calls `os.execv(argv[0], list(argv))`. No resident
    Python process remains; Paper owns the native TTY directly.
  - **Windows**: runs `subprocess.run(list(argv), cwd=context.data_dir)` with
    inherited native console `stdin`/`stdout`/`stderr` (no pipes), releases
    leases in `finally`, and propagates Java's exit code.

There is no resident Python supervisor, loopback IPC server, background daemon,
startup readiness probe, `paper_profile` YAML gate, or automated online switch.
Operators stop Paper directly in its console (`stop`) or via
`scripts/scenes/frpc.sh down` (`tmux send-keys stop` + bounded `pane_dead`
wait). Switching instances is an explicit stop followed by starting
the target `--instance` while leaving independent frp/HAProxy/packs
windows intact. Each first-class world runs in its own declared catalog v2
instance (`per-world per-instance`).

All manual backup routes share `backup_instance.dispatch_backup(context)`,
which acquires deployment and root OS `Lease` locks and runs thin offline
snapshots directly. If the server is running and holds its leases, backup fails
with `LeaseBusy` (exit `3`).

Scenes preflight via `check_scene.py` (`instance_lifecycle.preflight`) before
sidecars and forward instance selection to `scripts/start.sh`. Scene
`down` requires no Python.

Interpreter selection follows [python-entry-environment.md](python-entry-environment.md).

## 4. Validation and errors

| Condition | Outcome |
| --- | --- |
| Invalid profile/settings/save/runtime/Java/backup target | Refuse preflight (exit 2) before launching JVM |
| Held deployment or instance lease | `LeaseBusy` (exit 3); no concurrent JVM or offline mutation |
| Retired CLI verb (`adopt`, `start`, `switch`, `status`, `stop`, `_owner`) or retired `--world` option | Usage refusal (exit 2) |
| Multiple top-level `level.dat` native saves under one instance `data_dir` | Refuse startup, backup, and restore (`VerificationError`) |
| Cold-start backup copy or safety failure (`OSError`, `RuntimeFailure`, `ValueError`, `VerificationError`) | Print warning and continue JVM launch |
| Missing/v1 catalog | Refuse with migration guidance (exit 2) |
| Retired admission file/reference malformed, missing, linked or unreadable | Not consulted by normal operation |
| Required source/runtime/native/pack file unsafe or changed | Refuse with safety checks (exit 2) |

Exit codes: `0` success (or Java exit code on `run`), `1` runtime/backup
failure, `2` invalid/unsafe preflight or usage error, `3` lease busy.

## 5. Good/base/bad cases

- Base: catalog v2 declares `main` (`profiles/paper-26-2-b135` at
  `instances/main`), one shared backup policy, and explicit host settings.
- Good: `start.sh --instance trials` runs stdlib-only stateless preflight,
  enforces single-world-per-instance, acquires `flock` leases, and `os.execv`s
  Paper directly with native TTY without prior `adopt` or `PyYAML`; concurrent
  `serverctl.py backup trials` or `serverctl.py restore trials` returns exit `3`
  until Paper exits.
- Bad: place two first-class native saves (`world/` and `trials/`) in one instance
  sharing `plugins/CoreProtect/database.db` or `plugins/GriefPreventionData/`.
- Bad: point two instances at one writable save/plugin database.
- Bad: reintroduce `PyYAML` startup whitelists, `identity.json` adoption gates,
  stdout regex readiness probes, or resident Python pipe wrappers.

## 6. Required tests

- `test_instance_process.py`: nonblocking `Lease` exclusion, `LeaseBusy`,
  `set_inheritable()` POSIX handoff to a disposable child process, and
  `atomic_json`.
- `test_instance_windows_publication.py`: `durable_replace` WinError 5/32
  bounded retry against a real destination read handle.
- `test_instance_lifecycle.py`: stateless `preflight`, `run_instance` lease
  ordering, cold-start `VerificationError`/`OSError` warn-and-continue, direct
  `execv` / Windows foreground invocation, and exit-code propagation.
- `test_instance_entrypoints.py`, `test_removed_admission.py`,
  `test_deployment_backup_policy.py`, `test_instance_backup.py`,
  `test_frpc_scene_manifest.py`, `test_python_environment.py`,
  `test_instance_guard.py`, `test_apply_config.py`, `test_entry_config.py`,
  `test_install_runtime.py`: CLI surface (`list`/`run`/`backup` only, retired
  `adopt` and lifecycle verbs exit `2`), stdlib-only execution with no `PyYAML`
  installed, pure offline backup `LeaseBusy` exit `3`, no-`identity.json`
  declared-instance operation, and Python-free `frpc.sh down`.

## 7. Wrong versus correct

Wrong: require `PyYAML`, 30-key YAML startup assertions, and `serverctl adopt`
before launching or backing up a declared instance.
Correct: verify `runtime.lock.json`, Java major, resource-pack selection, and
backup target safety using Python stdlib only, hold OS `Lease` locks, and hand
off directly to Paper.

Wrong: catch only `OSError` around cold-start backup while `create_snapshot`
can emit `VerificationError`.
Correct: degrade all cold-start backup copy/safety failures to a warning and
continue launching the JVM.
