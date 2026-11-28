# Single-JVM instance selection

Proposed contract, not shipped behavior. Baseline: `feat/single-world-start`
at `0911d50`. Requirements: `prd.md`. Source evidence:
`research/repository-evidence.md`.

## 1. Architecture and ownership

```text
Java -> existing frp / HAProxy -> selected Paper
Bedrock -> existing signalling / UDP -> Geyser-Spigot in selected Paper

serverctl -> local Python lifecycle owner -> one Paper child
             resolved context / leases / state / owned stdin

frp / HAProxy / pack HTTP: independently owned entry processes
```

The small Python owner holds the child's stdin/output and process identity;
it is not another JVM. RCON and the management API currently are disabled,
so do not assume remote console support or enable it silently. A single decoded
`InstanceContext` supplies canonical ID, profile, data/settings roots, Java argv,
effective save, generated-output path, control root and backup namespace to all
consumers. No consumer rediscovers a different selection from caller cwd.

## 2. Files and configuration contracts

```text
profiles/<profile>/profile.json          tracked engine/Java declaration
profiles/<profile>/runtime.lock.json     existing precise build/hash grammar
profiles/<profile>/config.lock.json      existing template manifest grammar
profiles/<profile>/config/               full templates, instance-relative
profiles/<profile>/admission.json        reviewed exact-build validation record
settings/instances.json                  ignored host catalog
settings/instances.example.json          tracked example only
settings/<instance>.json                 ignored existing host-settings schema
instances/<instance>/                    ignored complete runtime + mutable data
server/                                 existing legacy data; not moved
.tmp/startup/<instance>/                 disposable properties projection
var/instance-control/                    ignored leases/state/local IPC token
<backup-base>/<instance>/<timestamp>/    isolated retention
```

Profiles define runtime/configuration; instances define persistent data.
Multiple instances may use a profile but cannot share writable state. IDs use
lowercase `[a-z0-9][a-z0-9_-]*`, reject Windows device names, and are unique
case-insensitively everywhere. Stable instance IDs also identify backups.

Proposed profile example (the known baseline, not new version pins):

```json
{
  "schema_version": 1,
  "engine": "paper",
  "minecraft_version": "26.2",
  "java_major": 25,
  "jvm_args": ["-Xms2G", "-Xmx4G", "-XX:+UseG1GC", "-Dpaper.disableStartupVersionCheck=true"]
}
```

Only Paper is supported initially; keep canonical `paper-server.jar`. The lock
owns the exact build and checksum. Profile Java major is the validated major,
not a generic newest-Java fallback. JVM args are an argv array restricted to
heap/GC/approved properties; disallow entrypoint/classpath/agent/argument-file
overrides and shell command strings. Each admitted build has known native CLI,
properties and Geyser readiness behavior.

Proposed catalog example:

```json
{
  "schema_version": 1,
  "deployment_id": "48d4bd9e-bb81-4904-865b-1c255cb26a28",
  "default_instance": "legacy",
  "control_dir": "var/instance-control",
  "entry": {
    "java_target": "127.0.0.1:25565",
    "signalling_target": "127.0.0.1:19132",
    "media_target": "127.0.0.1:19132",
    "geyser_advertise_address": "bedrock.example.com:34003"
  },
  "instances": {
    "legacy": {
      "profile": ".",
      "directory": "server",
      "settings": "settings/minecraft-server.json",
      "java": "/path/to/jdk-25/bin/java"
    }
  }
}
```

Exact allowed keys are those above. `deployment_id` is an operator-created
stable UUID shared by checkouts of that deployment; never regenerate it on
startup or clone it for an unrelated deployment. Optional `timeouts` holds
integer seconds: `announce` 0..300 (default 10), `stop` 1..3600 (120),
`ready` 1..3600 (180).
Unknown/duplicate keys and malformed values refuse. Relative paths are
deployment-root-relative; host paths may be absolute. Check lexical ancestors,
links/junctions, drive-relative paths and platform aliases before canonical
resolution. Reject aliased/nested instance roots, writable paths outside an
instance, and improper overlaps with profiles/settings/control/backups.
Control and settings files require operator-only access when containing tokens.

Missing catalog selects an implicit `legacy` context: root locks, root config,
`server/`, `settings/minecraft-server.json`, current Java selection/default argv.
A present invalid catalog never falls back. Adoption may explicitly register
existing `server/`; it does not copy files, apply templates or change identity.
The exact reserved `profile: "."` selects the root bundle and a synthesized
descriptor for Paper 26.2 build 135 / Java 25 / existing JVM args. It is allowed
only for instance `legacy` at `directory: "server"`; its admission record is
`profiles/legacy-root/admission.json`. Hash the synthesized descriptor as
canonical JSON. Other profile paths require complete profile files. Implicit
legacy identity derives from the canonical deployment root; offline adoption
explicitly binds its identity marker to the catalog UUID. No live lease transfer
or implicit adoption from another worktree.

Each catalog profile has a complete bundle; do not invent YAML inheritance.
Per-instance host documents keep `values`, `resource_packs`, `backup` exactly
as currently decoded. The catalog is a different document and decoder.
The renderer receives only the selected settings file; unused placeholder
keys remain errors. Public entry coordinates are explicitly repeated where
needed and checked against `entry`; no scraping private frpc account files.
Credentials stay `env:NAME`, resolved only during explicit config application.

Catalog admission is a tracked reviewed artifact with exactly `schema_version`,
`profile_sha256`, `runtime_lock_sha256`, `config_lock_sha256`, `platforms`,
`readiness_adapter`, and `evidence`. Digests cover committed bytes (or the
synthesized descriptor); locks cover templates/artifacts. `platforms` lists
tested `linux` and/or `windows`; adapter ID is an implementation enum, never
a dynamically loaded script. Evidence paths reference repository-local reports
for the exact Java/build/plugin load, native save round-trip, Java/Bedrock UUID
and login, real IP, packs and readiness. Missing/stale record or unsupported
platform refuses catalog startup. Only reviewed native evidence admits a
profile. Implementation must establish lifecycle admission even for 26.2;
this design review does not supply that evidence.

Bootstrap evidence through the isolated native acceptance harness against
explicit scratch copies on a separate test deployment, exercising the same
owner/reader primitives with a test candidate context. Production catalog
commands have no `--skip-admission` bypass. Test harness authorization and
scratch-root checks prevent admission collection from starting a second game
in the user's deployment or mutating its data.

One `paper_profile` reader owns semantic config checks and readiness adapters.
Reuse Java Properties decoding and add a pinned PyYAML safe-loader dependency;
refuse duplicate keys, aliases/merges, custom tags and wrong scalar types.
Never grep YAML or deserialize arbitrary objects. Check effective Java
bind/port, incoming PROXY/Velocity flags, auth, Geyser transport/ports/clone-port,
signalling, advertise/trusted-relay fields and Java-side PROXY settings against
the admitted contract; do not rewrite other plugin-owned fields. Catalog mode
requires the current Geyser/NetherNet capabilities. Missing/disabled Geyser is
not a ready state; optional capability frameworks are outside this release.

| Mode | Save and compatibility behavior |
| --- | --- |
| Implicit legacy cold start without explicit world | Preserve native first-run creation and missing-properties/no-policy behavior; no new admission gate. Current version checks plus ownership safety remain. |
| Any explicit `--world NAME` | Existing native marker required before Java/backup. |
| Catalog start | Resolve an existing prepared primary save, require marker and digest-bound profile admission; no automatic world creation. |
| Catalog switch | Existing target save, full switch preflight and admission; no first-run exception. |
| Implicit legacy switch request | Refuse before side effects with explicit catalog-adoption guidance; manual stop/select/start remains supported. |

A marker proves existence, not world-format compatibility. Operators prepare
or adopt saves offline for the pinned profile; native tests use copies. No
automatic whole-world format detector or per-chunk compatibility promise.

## 3. Operator commands and mutations

```text
python -B scripts/serverctl.py list
python -B scripts/serverctl.py status
python -B scripts/serverctl.py run [INSTANCE] [--world NAME]
python -B scripts/serverctl.py start [INSTANCE] [--world NAME]
python -B scripts/serverctl.py switch INSTANCE [--world NAME]
python -B scripts/serverctl.py stop
python -B scripts/serverctl.py backup INSTANCE
```

`run` owns the server in foreground; `start` launches the same owner in
background and waits for readiness. Windows background helpers are hidden.
`switch` requires an owned running server; use `start` for an empty deployment.
It also requires an explicitly adopted catalog. Implicit legacy supports
run/start/stop/backup and manual stop/select/start, preserving first-boot and
flat-snapshot semantics; `switch` refuses there with adoption instructions.
Same instance/effective save returns unchanged. A different save in the same
instance uses the full switch path. Omitted save resolves canonical native
`level-name`, not another instance's previous selection. Rollback records the
original effective save explicitly.

Exit `0`: requested outcome achieved; `1`: runtime failure, including successful
recovery to the original instance; `2`: invalid/unsafe/preflight refusal; `3`:
mutation busy. Foreground `run` propagates child exit status after successful
startup, preserving existing launcher behavior. Status reports observed phase,
instance/save, process identity, requested target and last failure separately.

Foreground run bridges console input/output. Interactive commands go through
one serialized stdin writer only while RUNNING; pause/refuse them during
transitions so queued text never hits the next instance. IPC remains lifecycle
verbs only. Console `stop`, Ctrl+C and normal terminal/Windows close signals
request graceful shutdown where the OS permits. Unavoidable forced terminal
loss follows crash containment. Background mode provides logs and lifecycle
commands, not an arbitrary remote-console endpoint.

Run survives successful switches and recovered failures. Explicit stop exits
after confirmed child exit; spontaneous final child exit propagates that
child's code. Failed operations leaving the deployment empty exit 1. Ambiguous
liveness keeps the owner alive in RECOVERY_REQUIRED. A recovered switch leaves
run alive but its caller receives 1. An intermediate generation's exit cannot
terminate an otherwise healthy owner.

Shell/CMD launchers delegate to `run`, retaining `--world` and `-pause`, adding
`--instance ID`. All repository launch paths and server-owning scenes use the
same ownership contract. Manual `java -jar` is outside that advisory control;
unowned processes/listeners are refused, never adopted or killed automatically.

Install/apply retain existing explicit path arguments and checksum validation.
Mutating a registered instance obtains the same offline instance lease; raw
paths aliasing it must take that lease or refuse. Read-only checks remain
read-only. Switching never installs or renders canonical config. Preflight
checks lock/template integrity, installed runtime and semantic listener/auth
fields, not byte equality of Paper-reformatted native files. It never resolves
unrelated environment credentials or silently fixes configuration drift.

Every writer takes the canonical root lease even without a local catalog.
`.instance-control/identity.json` binds an adopted root to deployment UUID,
instance ID and control/catalog paths. Raw tools resolve that marker to the
declared context or refuse if unavailable/inconsistent; another checkout cannot
treat it as unregistered legacy. Unmarked raw roots retain legacy CLI semantics
but still take the root lease. Only explicit offline adoption or initial
implicit-legacy startup binds identity, never an installer guess.

## 4. Process ownership and crash recovery

Use OS-backed deployment and instance leases, never pidfiles as locks. A
shared explicit `control_dir` identifies a deployment across worktrees.
Canonical instance roots also hold leases, so different control dirs cannot
own the same data. Reserve `.instance-control/` under each instance for tool
locks, exclude it from snapshots/runtime inventory. Validate no overlapping
save/plugin data trees. One command serializer handles mutating requests.

Local IPC binds loopback at an OS-assigned port with a random generation token
in an operator-only state file. Requests are bounded structured actions, not
arbitrary console commands or scripts. Use Python stdlib and small OS adapters;
no external web framework, database or public API. An operation ID permits
status inspection after a client disconnect; retries do not create another
concurrent switch. A busy owner returns a stable busy result.

On Linux, use `flock` and inherit BOTH deployment and active-instance lease
descriptors into the game child until exit. Owner death must not allow a
different instance to start. The owner retains its handles during switching.

On supported Windows 10+/11, use `LockFileEx` for leases and atomic Job
association via `PROC_THREAD_ATTRIBUTE_JOB_LIST` with suspended creation.
Configure kill-on-close Job, persist launch intent, atomically create the
suspended Job member, persist PID/creation identity, then resume. Unsupported
atomic association refuses before creation; no create-then-assign fallback.
Owner loss kills Job members: abrupt crash containment may lose unsaved state
and is an explicit exception to normal no-force-kill-on-stop-timeout policy.
Incomplete launch intents block replacement starts until possible children are
proven absent, including asynchronous Job termination. Inject owner failure
before/after intent, creation, identity publication and resume in the helper
spike. Released owner locks alone are insufficient evidence of game exit.
Validate these crash/handle semantics on both OSes before implementing switching.
Do not substitute a pidfile-only shortcut if the containment spike fails.

Atomically persisted state includes generation, owner and child PID + OS
creation identity, cwd/argv, profile digest, effective save, operation phase
and last snapshot. A PID alone is never authority. Query `/proc` on Linux and
process handles/creation time on Windows; inaccessible evidence fails closed.
Only successful readiness publishes observed `RUNNING` selection.

Capture immutable generation provenance before launch: descriptor/admission,
locks/templates, selected settings with unresolved secret references, argv,
effective save and relevant digests. Store it privately in the control root;
no resolved credentials in metadata/logs. Snapshots/recovery use this captured
source, not later Git/settings contents. Actual shutdown-native config is
snapshotted separately with hashes. Before recovery, verify installed runtime
and launch-critical semantic inputs still match the captured generation;
external drift requires operator recovery, never automatic apply/restore.

After owner loss, status reports `RECOVERY_REQUIRED` while a game process may
remain. An inherited lease or live recorded child blocks new starts. No orphan
adoption or PID-based forced kill in recovery; the Windows Job crash-containment
exception above is explicit. Operator recovery uses the
actual console/process. Once exit is proven, explicit start can establish a
new generation. Check all registered instance roots and expected listeners
for foreign activity; a free port alone does not prove a stopped game server.
Do not use a `current` symlink as an atomic process/data switch.

## 5. Switch state machine

```text
RUNNING A -> PREFLIGHT B -> ANNOUNCING -> STOPPING A
          -> SNAPSHOTTING A -> STARTING B -> VERIFYING B -> RUNNING B
                                                   failure |
                   RUNNING A <- RECOVERING A <- STOPPING B
```

1. Retain A's lease and reserve B BEFORE preflight/interruption. Multi-root
   requests acquire nonblocking leases in canonical-root order; conflict
   releases newly acquired leases and reports busy while A keeps running.
   Same-instance switching reuses the held lease. Keep A+B reserved through
   snapshot, launch and failure recovery; release inactive roots only at a
   terminal outcome. Then validate B's runtime, Java, save marker, settings,
   admitted compatibility, entry contract and backup destinations before A is
   interrupted. Owned A's listener occupancy is expected; foreign conflicts
   refuse. Revalidate digests/paths before use to detect intervening changes.
2. Send a fixed `say` announcement through owned stdin, wait the configured
   grace period, then `save-all flush` and `stop`. Require actual child exit.
   Timeout, identity ambiguity or console write failure blocks further starts;
   do not force-kill automatically.
3. Make a fresh offline snapshot of A, ignoring startup interval/skip variables.
   Primary or required-mirror failure leaves `BACKUP_FAILED`, stopped, requiring
   explicit operator recovery. Optional mirror failure is a visible warning,
   preserving `BACKUP_REQUIRE_ALL`. Do not automatically resume play when the
   required preservation step failed.
4. With B's reserved lease, confirm A has exited and foreign listeners are absent,
   generate its disposable pack properties, and launch argv in B's cwd.
5. Require the current generation's Paper `Done` event, continuing child
   liveness, and a valid Minecraft status response on the local connection
   with the required PROXY header. Also require admitted Geyser startup success
   plus the expected owned signalling/media listeners. Local readiness is not
   proof of public login or correct gameplay. Timeout is failure, never ready.
6. On B failure, request normal stop if needed and confirm exit. Preserve B's
   files/logs. Start A once using its original context/save without restoring
   files from backup. Success reports `SWITCH_FAILED_RECOVERED` with exit 1;
   failure leaves `FAILED`/`RECOVERY_REQUIRED`, with no restart loop. If A and B
   are the same instance this is process recovery, not data undo.

`stop` saves/exits without a switch snapshot; explicit offline `backup` follows
if wanted. Cold start preserves current interval and warn-and-continue backup
behavior; the mandatory switch snapshot is a deliberately stronger gate.
Store phase/failure before reporting command completion. Lost clients inspect
status rather than assume cancellation or start a second operation.

## 6. Resource packs, backups and compatibility

Parameterize pack selection using context while retaining current Java
Properties parsing, null/default/world overrides and no-unrelated-secret
resolution. Namespace generated output by instance. Missing policy/failed
selection never reuses stale output. Legacy context preserves its old projection
path until its compatibility tests cover the change. Immutable uniquely named
pack ZIPs may be shared by the independent HTTP service; do not overwrite the
bytes behind a shared URL during switching. Datapacks keep explicit lock paths;
`--world` never silently redirects installation to a different save.

Reuse backup manifests, COMPLETE markers, native save discovery, path checks,
mirrors and safe cleanup. Catalog mode appends the stable instance ID to each
backup base; freshness/KEEP/pruning apply only inside that namespace. Validate
targets against ALL registered data/settings/control roots. Legacy mode keeps
its current layout; adoption starts a new `legacy/` namespace without pruning
previous snapshots or copying them automatically.

Each catalog namespace has `<base>/<instance>/OWNER.json` with schema 1,
deployment UUID and instance ID, outside its timestamp children. Claim a new
empty namespace atomically; refuse nonempty unmarked namespaces, mismatched
identities or a held namespace lock before freshness/copy/pruning. Unrelated
deployments use separate backup bases. Worktrees of the same deployment share
UUID/namespace lock. Never adopt another timestamp tree just by matching its ID.

New catalog snapshots use layout version 2:

```text
<timestamp>/snapshot.json            version, identities, save, generation
<timestamp>/data/<instance-path>     copied runtime-relative mutable state
<timestamp>/provenance/              captured profile/locks/templates/settings
<timestamp>/manifest.sha256          hashes of data + provenance + metadata
<timestamp>/COMPLETE                 written last after verified copy
```

Saves stay under `data/`, so a save called `provenance` cannot collide with
metadata. Retain rejection of native config/plugins/settings collisions and
reserve `.instance-control` before any copy. Legacy flat snapshots keep their
restore recipe. Version-2 restore reads snapshot.json and restores only data/
into the instance; provenance is reviewed re-provisioning input, never blindly
copied into the runtime. Missing/unknown layout or incomplete manifests refuse.

Snapshot all native saves and non-regenerable plugin/operator/identity state
belonging to the instance. Include selected settings, a catalog mapping without
IPC credentials or other instances, the profile, runtime/config manifests and
template sources, effective save and implementation revision. Preserve runtime
digests for exact reinstall; JARs and known regenerable caches remain excluded.
Exclude generated control state. Secret references still require separate
operator secret backup; they are not a substitute for secret recovery.

Switch snapshots use the running generation's captured provenance. An explicit
backup without a known generation labels its source `offline-observed`, checks
installed locks and captures current sources without claiming they generated
historical gameplay. Managed backup holds the selected root lease or executes
inside the owner's serialized transaction; never re-enter a wrapper that would
deadlock on that lease. Check that instance's process identity, so stopped B
can be backed up while A runs.

Catalog backup refuses `ALLOW_ONLINE=1` and conflicting SETTINGS_DIR/destination
overrides. Switch ignores interval/skip variables and refuses online overrides.
Unmarked raw roots retain legacy backup semantics/global conservative process
detection. Registered raw paths resolve marker/context and cannot use legacy
overrides as a bypass. Debug CMD remains a delegate; cleanup receives only
validated namespace/timestamp paths.

Restoration is explicit and offline: verify COMPLETE and manifest, restore
the same instance identity and original pinned runtime/config. Never restore
over another instance automatically. A newer version gets a separate prepared
copy of a compatible save; old/new progress subsequently diverges. Switching
back does not downgrade the newer copy or merge progress. Existing save marker
checks prove existence, not whole-world version compatibility.

Current identity baseline is Paper `online-mode=false`, Geyser `auth-type:
online`. The Floodgate JAR's presence does not establish active Floodgate auth.
Preserve UUID derivation, prefixes, keys/linking and login policy during
orchestration. New instance preparation validates known Java/Bedrock UUIDs;
no automatic cross-instance auth database or key sharing.

## 7. Network and scene integration

| Listener | Existing default | Owner |
| --- | --- | --- |
| Paper backend target | 127.0.0.1:25565 | selected instance |
| Geyser signalling/media | 19132 TCP/UDP per admitted transport | selected instance |
| Shared mux | 127.0.0.1:25566 | entry scene |
| TLS internal stage | 127.0.0.1:25567 | entry scene |
| LAN Java | 0.0.0.0:25564 | entry scene |
| Pack HTTP | 127.0.0.1:8000 | pack service |

Keep current bind exposure unless explicitly configured otherwise; a loopback
backend target does not by itself change a wildcard bind. Validate each
profile's semantic settings against catalog `entry` and actual scene args.
Retain HAProxy `send-proxy-v2`, Paper incoming PROXY support and matching
Geyser Java-side behavior, plus signalling trust/media relay real-IP policy.
25567 is already TLS; do not reuse the earlier discussion's example as a new
game backend port.

Scenes forward `--instance`, validate before sidecars and run the owner via
the launcher in their server window. That owner remains during a switch;
the pane is no longer raw Java. `down` calls authenticated lifecycle `stop`,
confirms game exit, then tears down sidecars. On failed shutdown leave the
session intact and report failure; never send `stop` to the Python prompt or
kill the session while the game may remain. Server-less scenes remain valid.
Normal switch never calls scene down/up/reload. Preserve `--defer-server`.

Successful teardown also waits for owner completion before destroying its pane.
Shared pack serving receives an explicit immutable asset directory outside all
instance roots; catalog mode refuses an instance-owned pack-service directory.
Standalone legacy pack scripts retain current defaults outside catalog mode.

Implementation entrypoint inventory:

| Owner | Files requiring integration/regression review |
| --- | --- |
| Context/lifecycle | new instance_context.py, instance_lifecycle.py, paper_profile.py, serverctl.py; small platform adapters as needed |
| Launch | start.sh, start.cmd |
| Runtime/config | verify_runtime.py, install_runtime.py, apply_config.py, host_settings.py |
| Packs | select_resource_pack.py, serve_packs.py, serve-packs.sh, serve-packs.cmd |
| Snapshots | backup_settings.py, backup.sh, backup.cmd, backup-debug.cmd, backup_cleanup.ps1 |
| Entry composition | scenes/frpc.sh, scenes/frpc-shared-tcp.sh, examples and forwarding tests |

This inventory prevents missed fixed-root consumers; an already sufficient
explicit interface needs regression coverage, not an unnecessary rewrite.

## 8. Future Velocity boundary

Velocity has additional performance cost and no current requirement justifies
it; integration is deferred. No sizing research or benchmark work is included.

A future separately approved migration pins Velocity and Geyser-Velocity,
allocates non-conflicting ports, redirects Java entry to Velocity, and moves
signalling/media ownership to the validated proxy Geyser build. Velocity then
receives HAProxy PROXY headers and forwards to Paper with modern forwarding
and its secret. Change both ends together, remove Paper's previous incoming
PROXY expectation, and restrict backend access appropriately.

That migration must explicitly preserve/adapt authentication, UUIDs, Floodgate
keys/linking, permissions and bans; repeat Java/Bedrock, NetherNet, real-IP,
packs and reconnect acceptance. Instance IDs/data/backup namespaces/lifecycle
commands stay intact. No unused `velocity` mode, proxy runtime, generic adapter
framework or lobby is built now.
