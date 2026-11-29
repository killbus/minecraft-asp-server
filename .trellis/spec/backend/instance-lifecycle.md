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
resolved paths. Missing/v1 catalog requires offline migration. Malformed,
unreadable, linked or incomplete catalog refuses without fallback. The exact
root-profile adapter is only `legacy`, `profile: "."`, `directory: "server"`.
Other profiles contain complete locks/templates; no YAML inheritance exists.
Operational `profiles/<id>/` bundles are deployment-local ignored inputs, not
public version directories. Only `profiles/README.md` is tracked there. Root
templates/locks remain the finite public baseline; provisioning and later local
profile updates are explicit, never an automatic consequence of Git pull.
`paper_profile.py` owns semantic Paper/Geyser checks with the shared Java
Properties parser and safe YAML reader. Duplicate keys, aliases, merges, custom
tags and incorrect native types refuse. Entry owns the three native ports and
advertised address; settings/CLI/render-environment duplicates refuse. Profile
bind/auth/forwarding options remain independent. Pure rendered validation uses
the same evaluator as installed checks; production wrappers retain automated
runtime/semantic checks, and startup/switch never apply. Source validation requires the
exact reserved template bindings without resolving unrelated credentials.

Admission2 binds descriptor/runtime/config hashes, platform and fixed readiness
adapter to repository-local native evidence with exact `{path, sha256}` report
references. Explicit evidence validation/publication remains strict and returns
frozen original admission/report bytes. Normal selection/start/switch never requires
this optional record. Generation provenance safely observes its actual state and
rechecks both bytes and absence; the layout5 verifier accepts all safe observation
states even for a non-null generation. Unsafe reads or capture drift still refuse.
Admission1 can use the optional reviewed migration procedure; missing evidence is
never synthesized. Neither matching hashes nor successful startup proves gameplay
compatibility. Fixture tests are not native 26.3/1.21 or baseline acceptance.
The supported Paper/Geyser readiness adapter comes from installed semantic checks,
not an Admission object. No strict policy field or bypass flag is added.
Successful `serverctl --check` includes `admission_status` and `admission_reasons`
from the captured observation. Scene preflight prints the same captured status
as optional acceptance evidence; neither path independently reparses the record.

`tests/native_instance_acceptance.py` is an optional isolated candidate harness.
It requires explicit authorization, a prepared scratch deployment disjoint from
all source paths, independent UUID/listener ports and no copied admission or
production registration. Candidate paths stay inside scratch; links/hardlinks
and special files refuse. `--check` is read-only and never executes Java.
Normal startup and the harness retain the installed semantic/readiness contract;
the harness keeps its isolation checks without manufacturing an Admission object.
Both source and candidate require v2 before scratch writes. Candidate snapshots
require a held canonical root lease and a separate labelled envelope, never
production admission or layout5 evidence. Their tooling manifest identifies the
executing checkout, which can differ from the candidate deployment root. They use the shared frozen policy and
mirror outcomes, always copy fresh even when cold backups are disabled, never
prune, and label keep/cold enable/interval as unapplied. Captured destinations
are rechecked against current candidate and source protected paths. Observations keep
manual native acceptance pending. Test-owner status/stop use a private immutable
root/control binding, independent of later runtime or source validation failures.

`instance_process.py` owns nonblocking deployment and canonical-root leases.
Never unlink lock files. Linux inherits both lock descriptors into the child
and never uses `LOCK_UN` on shared descriptions. Windows uses `LockFileEx` and
atomic suspended Job-list process creation with kill-on-close containment.
No create-then-assign fallback exists. Durable launch intent/creation identity
is stored at both deployment and instance scope. Incomplete evidence refuses
replacement even when an owner lock is free. PID reuse grants no authority.

`instance_guard.py` resolves registered raw paths back to their catalog and
unmarked paths to an exact declared v2 root. Undeclared/nested paths refuse.
Install/apply and mutating standalone pack selection take the same root lease,
including unmarked roots. A raw directory below a registered instance refuses
before creating a second lease. `apply_config --instance ID` derives all selected paths and rejects raw path
flags; raw apply/check/dry-run must explicitly supply matching settings. No
missing declaration or settings falls back to environment/artifact input.
Per-root launch evidence is checked even when no identity marker exists. Declared
adoption is explicit and offline; it does not move data or render templates.
Preparation may precede installed runtime/admission. Startup retains automatic
runtime/config checks; backup records admission status while requiring valid sources
and installed runtime bytes. Explicit `--artifact --check|--dry-run` alone
permits generic byte comparison; it makes no catalog consistency/admission claim
and rejects reserved entry inputs. See config-bundle for source capture details.
An old implicit legacy marker can be rebound only to its exact same-root
catalog adapter. Other deployment identities refuse.

The Python owner holds stdin/output and authenticated bounded loopback IPC.
Shutdown drains bounded IPC handlers before process exit so a successful stop
reply reaches its caller. Background startup compares the full process creation
identity, never only the PID, before accepting a ready state.
Control state/provenance is private (POSIX permissions, Windows DACL). IPC
requests/responses bind owner identity, generation and deployment UUID. Only
lifecycle verbs cross IPC. Console input is serialized and generation-bound;
transition-time input cannot reach the next instance. Stop timeouts retain
ownership and never force-kill. Windows owner crash containment is a distinct
exception and may lose unsaved data.
POSIX SIGHUP requests the same graceful stop as SIGINT/SIGTERM.

Windows state publication uses MoveFileExW REPLACE_EXISTING | WRITE_THROUGH.
Ordinary state-file readers may temporarily deny replacement even when ownership
and permissions are valid. The shared durable_replace helper retries only
WinError 5/32 against the same staged bytes, with a one-second monotonic bound
and sleep capped to the remaining time. Persistent denial and all other errors
still fail. Do not fall back to non-atomic copy/delete or regenerate launch
evidence during retry. Regression tests must hold a real destination read handle:
release during the bound permits replacement; continued holding preserves the
old target and staged source and returns an error.

Switch reserves the target while retaining the original lease, checks target
listeners against the outgoing process identity and validates outgoing snapshot
sources/destinations before interruption. It completes preflight,
announces/saves/stops, confirms exit, makes a fresh outgoing snapshot,
then starts and verifies the target. Snapshot skip/interval cannot bypass this
gate. Retired backup environment variables refuse mutations even when set to
`0`. Policy/bases are frozen for the owner lifetime; same-selection and prepared
transitions revalidate them. Only safe policy edits permit a captured outgoing
snapshot to retain its old policy; topology drift refuses copy/prune/cleanup.
Target failure permits one recovery
of the original generation after confirmed target exit. Source/installed semantic
drift refuses recovery. Successful
recovery returns failure to the switch caller and keeps foreground run alive.
Recovery pack selection uses the captured world even when the original caller
omitted `--world`; changed native `level-name` cannot select a different pack.

Readiness requires fresh Paper/Geyser startup events, continued process identity,
Minecraft status with the configured PROXY header and owned Java/signalling/media
listeners. This proves local readiness, not public client login.

Tooling identity freezes in `Services.initialize_tooling(repository)` when Owner
initializes. Fresh prepare/revalidate/manual effects verify exact operational file
membership and bytes against it. Stopped-B manual backup receives the same frozen
Tooling through Owner into `perform_offline_backup`; it cannot invent a new identity.
Outgoing generation snapshots retain captured source/tooling after disk changes;
status/stop remain available. Updates require stopping the owner and child first.

Current snapshots use `<base>/<instance>/<UTC timestamp>/` with namespace
`OWNER.json` and a namespace lease. Layout5 separates `data/`, `assets/`, `provenance/`,
`snapshot.json`, `manifest.sha256` and completion-last `COMPLETE`; provenance
records catalog2 policy/bases, full deployment catalog, admission observation and
safe report payloads, selected local pack inventory, tooling and recovery2. The outgoing generation's captured
sources enter its snapshot. Manual snapshots are labelled `offline-observed`
and capture one fresh coherent context. Namespace/snapshot files restrict
access to the operator on POSIX and Windows. Retention/freshness count only
verified owned layout5; old/unknown/foreign history stays untouched. Old flat,
layout2/layout3/layout4 verification belongs only to standalone `legacy_backup.py`.

All manual routes share `dispatch_backup(context)`. A live owner receives
authenticated IPC before any selected root lease. Failed/uncertain IPC refuses;
offline copy holds deployment then root leases through publication and pruning.
The internal direct-copy function requires both canonical held leases.
No-catalog startup, first-boot fallback and legacy core copying are removed.
Native saves must be prepared; explicit and implicit world selection both need
a native marker. Authentication/UUID configuration remains instance-owned;
installed Floodgate alone does not imply active use.

`load_control_reference()` is v2-only and reads duplicate-free valid JSON,
deployment UUID, control directory and timeouts independently of broken backup,
settings or backup media. Status/stop ignore retired backup environment variables.
Stop itself does not take a backup. Stop/backup with the previous release before
upgrading a live no-catalog/v1 deployment. After root adoption, identity rollback
requires an explicit compatible prior catalog or separate offline review;
never delete markers to force implicit operation.

Scenes preflight before sidecars, forward selection, and leave entry services
running during switch. Scene down authenticates stop and waits for owner-pane
completion before teardown. Shutdown failure leaves sidecars/session intact.
Catalog pack assets are outside instance roots and use immutable URLs.

Interpreter selection and detached startup follow
[python-entry-environment.md](python-entry-environment.md). Preserve sys.executable
through a venv launcher; readiness binds the parent-selected owner UUID to the
published actual process identity and authenticated status. IPC waits cannot
outlive the remaining overall startup deadline. Explicit admission maintenance
follows [admission-publication.md](admission-publication.md); it preserves strict
record validation and does not launch a JVM or grant a runtime capability.

## 4. Validation and errors

| Condition | Outcome |
| --- | --- |
| Invalid profile/settings/save/runtime/Java | Refuse before interrupting current server |
| Held lease or concurrent mutation | Busy; no second game process |
| Unknown/inaccessible creation evidence | Recovery required; no orphan adoption/kill |
| Stop timeout | Owner and active-root lease remain held |
| Required outgoing snapshot failure | Stopped `BACKUP_FAILED`; no automatic restart |
| Target failed and original recovered | `SWITCH_FAILED_RECOVERED`, switch exit 1 |
| Source drift during recovery | Refuse automatic recovery |
| Namespace identity mismatch/link/overlap | Refuse before destination copy or pruning |
| Missing/v1 catalog | Refuse with migration guidance, including stop/status |
| Changed policy during switch/manual | Refuse; stop/edit/start a new owner |
| Broken backup/settings with valid v2 control fields | Status/stop still route to authenticated owner |
| Tooling source changes during owner lifetime | Fresh preparation/manual backup refuses; status/stop and captured outgoing backup remain available |
| Missing/safe invalid/stale/other-platform admission | Observe actual status; normal automatic preflight continues |
| Unsafe/unreadable evidence or changed capture | Refuse provenance capture without claiming absence |
| Explicit publication with invalid/stale evidence | Refuse under the unchanged reviewed publication contract |

Lifecycle exit codes: 0 success, 1 runtime failure, 2 invalid/unsafe preflight,
3 busy. Foreground run propagates the final child exit after startup.
Backup wrappers return 1 for local validation/copy failure, propagate owner IPC
lifecycle codes (including invalid-policy 2), and report busy as 3.

## 5. Good/base/bad cases

- Base: catalog2 declares `legacy` at `server/`, one shared policy and explicit settings.
- Good: prepare independent complete roots, adopt offline, run automatic preflight,
  then switch with a player reconnect and outgoing snapshot. Test client behavior
  separately and optionally retain reviewed evidence.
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
captured sources, coherent manual observation, mixed historical inventory and
policy/topology drift, tooling lifetime and stopped-B propagation. `test_deployment_backup_policy.py` exercises real Services,
shared dispatch, lease ordering and narrow control routing. Entrypoint suites cover actual CMD/Bash arguments, exits,
scene teardown and stable sidecar composition. Public Java/Bedrock login,
UUID/inventory/save/pack/real-IP and reconnect require separate native evidence.

Candidate-harness tests cover isolation, source-port separation, unchanged
ordinary no-admission startup, read-only preflight, real helper A-to-B-to-A
transitions, candidate snapshots, restricted stop after mutable-source damage,
and owner retention after stop timeout. Test fixtures generate native files
through an internal no-write selected builder only after candidate authorization
and isolation; a scratch-only fixture writer publishes them. Runtime harness
prepare/start/check never render. Candidate provenance includes its entry.
These helpers do not run Paper/Geyser.

## 7. Wrong versus correct

Wrong: `if not pid_exists: subprocess.Popen(java)`.
Correct: acquire deployment + root leases, verify durable creation evidence,
publish intent, create an owned child atomically and publish readiness only
after generation-specific application checks.

Wrong: backup by invoking a wrapper while the owner already holds its root
lease, or setting `INSTANCE_LEASE_HELD=1` to bypass it.
Correct: call the snapshot core with the owner's held lease and captured
provenance after actual child exit.
