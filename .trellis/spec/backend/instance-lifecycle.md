# Isolated instance lifecycle

## 1. Scope and trigger

Applies to `serverctl.py`, instance context/process/lifecycle/backup modules,
Paper semantic checks, launch/backup wrappers, offline writers and server-owning
scenes. This supersedes the no-catalog clause in `single-world-start.md`.
Velocity has additional performance cost and remains deferred; Geyser-Spigot
runs inside the selected Paper JVM. No proxy/lobby JVM is provisioned.

## 2. Signatures

```text
python -B scripts/serverctl.py list|status|stop
python -B scripts/serverctl.py run|start [INSTANCE] [--world NAME] [--check]
python -B scripts/serverctl.py switch INSTANCE [--world NAME] [--check]
python -B scripts/serverctl.py adopt INSTANCE
python -B scripts/serverctl.py backup INSTANCE
scripts/start.sh [--instance ID] [--world NAME]
scripts/start.cmd [--instance ID] [--world NAME] [-pause]
scripts/backup.sh [SERVER_DIR] [--instance ID]
scripts/backup.cmd [SERVER_DIR] [--instance ID]
```

Backup chooses a raw directory OR an instance ID, never both. Python 3.11+
and Linux or Windows are required. Catalog semantic checks use pinned
`PyYAML==6.0.3` from `requirements.txt`.

## 3. Contracts

`instance_context.py` owns strict catalog/profile/admission decoding and frozen
resolved paths. Missing catalog selects implicit legacy. Present malformed,
unreadable, linked or incomplete catalog refuses without fallback. The exact
root-profile adapter is only `legacy`, `profile: "."`, `directory: "server"`.
Other profiles contain complete locks/templates; no YAML inheritance exists.
`paper_profile.py` owns semantic Paper/Geyser checks with the shared Java
Properties parser and safe YAML reader. Duplicate keys, aliases, merges, custom
tags and incorrect native types refuse.

Admission binds descriptor/runtime/config hashes, platform and fixed readiness
adapter to repository-local native evidence. Hash integrity alone is not
version compatibility. No runtime admission is supplied until native gameplay
and lifecycle evidence exists. Fixture tests do not authorize 26.3/1.21 or the
baseline catalog for production use.

`tests/native_instance_acceptance.py` is the only test-only candidate bootstrap.
It requires explicit authorization, a prepared scratch deployment disjoint from
all source paths, independent UUID/listener ports and no copied admission or
production registration. Candidate paths stay inside scratch; links/hardlinks
and special files refuse. `--check` is read-only and never executes Java.
The production `validate_semantics()` admission gate remains intact; the harness
uses the shared private semantic reader only after its isolation checks.
Candidate snapshots require a held canonical root lease and a separate labelled
envelope, never production admission or layout-2 evidence. Observations keep
manual native acceptance pending. Test-owner status/stop use a private immutable
root/control binding, independent of later runtime or source validation failures.

`instance_process.py` owns nonblocking deployment and canonical-root leases.
Never unlink lock files. Linux inherits both lock descriptors into the child
and never uses `LOCK_UN` on shared descriptions. Windows uses `LockFileEx` and
atomic suspended Job-list process creation with kill-on-close containment.
No create-then-assign fallback exists. Durable launch intent/creation identity
is stored at both deployment and instance scope. Incomplete evidence refuses
replacement even when an owner lock is free. PID reuse grants no authority.

`instance_guard.py` resolves registered raw paths back to their catalog.
Install/apply and mutating standalone pack selection take the same root lease,
including unmarked roots. A raw directory below a registered instance refuses
before creating a second lease. Managed apply must explicitly supply the
declared settings path; omitted settings cannot fall back to environment input.
Per-root launch evidence is checked even when no identity marker exists. Managed
adoption is explicit and offline; it does not move data or render templates.
An old implicit legacy marker can be rebound only to its exact same-root
catalog adapter. Other deployment identities refuse.

The Python owner holds stdin/output and authenticated bounded loopback IPC.
Shutdown drains bounded IPC handlers before process exit so a successful stop
reply reaches its caller. Background startup compares the full process creation
identity, never only the PID, before accepting a ready state.
Control state/provenance is private (POSIX permissions, Windows DACL). Only
lifecycle verbs cross IPC. Console input is serialized and generation-bound;
transition-time input cannot reach the next instance. Stop timeouts retain
ownership and never force-kill. Windows owner crash containment is a distinct
exception and may lose unsaved data.
POSIX SIGHUP requests the same graceful stop as SIGINT/SIGTERM.

Switch reserves the target while retaining the original lease, checks target
listeners against the outgoing process identity and validates outgoing snapshot
sources/destinations before interruption. It completes preflight,
announces/saves/stops, confirms exit, makes a fresh outgoing snapshot,
then starts and verifies the target. Snapshot skip/interval cannot bypass this
gate, including a malformed interval value. Target failure permits one recovery
of the original generation after confirmed target exit. Source/installed semantic
drift refuses recovery. Successful
recovery returns failure to the switch caller and keeps foreground run alive.
Recovery pack selection uses the captured world even when the original caller
omitted `--world`; changed native `level-name` cannot select a different pack.

Readiness requires fresh Paper/Geyser startup events, continued process identity,
Minecraft status with the configured PROXY header and owned Java/signalling/media
listeners. This proves local readiness, not public client login.

Catalog snapshots use `<base>/<instance>/<UTC timestamp>/` with namespace
`OWNER.json` and a namespace lease. Layout 2 separates `data/`, `provenance/`,
`snapshot.json`, `manifest.sha256` and completion-last `COMPLETE`. The outgoing
generation's captured sources enter its snapshot. Manual snapshots are labeled
`offline-observed`. Namespace/snapshot files restrict access to the operator on
POSIX and Windows; permission-setting failure cannot publish `COMPLETE`.
Retention checks identity and containment, and cannot prune
historical flat snapshots or another instance/deployment.

Implicit legacy keeps flat `MANIFEST.txt` snapshots and startup warning/interval
behavior. The shared Python copy core runs under an already-held root lease;
wrappers never re-enter that lease or accept an environment bypass. Explicit
`--world` still requires a native marker; omitted legacy world preserves first
boot. Managed starts require prepared saves. All modes preserve authentication
and UUID configuration; installed Floodgate alone does not imply active use.
Legacy backup wrappers explicitly pass their shell path format. Git Bash on
Windows retains literal shell paths, while CMD retains its metacharacter refusal;
the Python copy core does not infer command-shell restrictions from the OS.

Scenes preflight before sidecars, forward selection, and leave entry services
running during switch. Scene down authenticates stop and waits for owner-pane
completion before teardown. Shutdown failure leaves sidecars/session intact.
Catalog pack assets are outside instance roots and use immutable URLs.

## 4. Validation and errors

| Condition | Outcome |
| --- | --- |
| Invalid profile/settings/save/admission/runtime/Java | Refuse before interrupting current server |
| Held lease or concurrent mutation | Busy; no second game process |
| Unknown/inaccessible creation evidence | Recovery required; no orphan adoption/kill |
| Stop timeout | Owner and active-root lease remain held |
| Required outgoing snapshot failure | Stopped `BACKUP_FAILED`; no automatic restart |
| Target failed and original recovered | `SWITCH_FAILED_RECOVERED`, switch exit 1 |
| Source drift during recovery | Refuse automatic recovery |
| Namespace identity mismatch/link/overlap | Refuse before destination copy or pruning |
| Implicit legacy automatic switch | Refuse with explicit adoption guidance |

Lifecycle exit codes: 0 success, 1 runtime failure, 2 invalid/unsafe preflight,
3 busy. Foreground run propagates the final child exit after startup.
Legacy backup wrappers preserve failure exit 1; busy is 3.

## 5. Good/base/bad cases

- Base: no catalog, run existing `server/` with its root locks/settings.
- Good: prepare independent complete roots, admit exact builds, adopt offline,
  then switch with a player reconnect and outgoing snapshot.
- Bad: point both instances at one writable save/plugin database.
- Bad: relabel baseline runtime hashes as a different version or synthesize an
  admission record from fixture test results.
- Bad: treat owner death, a free port or a stale PID file as proof of game exit.

## 6. Required tests

Native helper-process tests must run on both operating systems before changing
ownership primitives: crash at every intent/create/publish/resume boundary,
both inherited Linux leases, atomic Windows Job membership, PID identity,
concurrent requests and owned stdin. Verify actual workload PID, not an
interpreter shim PID. Zombie leader observation does not prove all inherited
descriptors closed; observe lease reacquisition too.

Context/semantic suites cover strict schemas, exact adoption, unsafe paths,
immutability, admission drift and safe YAML. Lifecycle/switch suites cover
ordered stop/snapshot/start, stop timeout, snapshot failure, one recovery,
source drift, same-root switching, console/IPC generation isolation and retries.
Snapshot tests cover manifests, namespaces, mirrors, freshness, retention and
captured sources. Entrypoint suites cover actual CMD/Bash arguments, exits,
scene teardown and stable sidecar composition. Public Java/Bedrock login,
UUID/inventory/save/pack/real-IP and reconnect require separate native evidence.

Candidate-harness tests cover isolation, source-port separation, unchanged
production admission refusal, read-only preflight, real helper A-to-B-to-A
transitions, candidate snapshots, restricted stop after mutable-source damage,
and owner retention after stop timeout. These helpers do not run Paper/Geyser.

## 7. Wrong versus correct

Wrong: `if not pid_exists: subprocess.Popen(java)`.
Correct: acquire deployment + root leases, verify durable creation evidence,
publish intent, create an owned child atomically and publish readiness only
after generation-specific application checks.

Wrong: backup by invoking a wrapper while the owner already holds its root
lease, or setting `INSTANCE_LEASE_HELD=1` to bypass it.
Correct: call the snapshot core with the owner's held lease and captured
provenance after actual child exit.
