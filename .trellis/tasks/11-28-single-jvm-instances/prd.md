# Select isolated server instances without a proxy

## Goal

Select independently stored Minecraft server instances, including different
Paper versions, while running at most one game-server JVM per deployment.
Keep existing public Java/Bedrock addresses and permit later insertion of
Velocity without moving saves or replacing lifecycle control.

## Authorization and background

The user accepted isolated instances, mutually exclusive operation,
Geyser-Spigot in Paper, disconnection/reconnection during switching, and
deferred Velocity. They requested Trellis design, independent review,
corrections where necessary, and delivery. The reviewed design was delivered
in commit `0d58023`. On 2026-11-28 the user approved implementation. Code and
isolated tests are authorized; live runtime start/stop, data migration and
production rollout remain outside this implementation session.

During implementation the user requested that Windows platform tests pause.
Do not resume them without user authorization. Preserve completed Windows
evidence and label later fixes as pending Windows regression; Linux validation
and review may continue.

The latest steering explicitly ends performance research: record that Velocity
has additional performance cost and is deferred. No resource sizing or
benchmark investigation belongs to this task.

Baseline: `feat/single-world-start` at `0911d50`, in the existing
`.tmp/single-world-start` worktree. The outer checkout is frozen Multiverse
work. Existing runtime data and unrelated journals are not modification targets.
Repository constraints and source anchors are in `research/repository-evidence.md`.

## Requirements

| ID | Requirement |
| --- | --- |
| R1 | At most one managed game-server JVM runs per deployment. Versions may be installed together; no proxy, lobby or standalone-Geyser JVM. A short Java version probe is not a second game server. |
| R2 | Each instance binds an exact Paper build, compatible Java, plugin/datapack inventory, configuration, complete saves, player state and plugin data. No shared writable save or plugin-data directories. |
| R3 | Operators can list, inspect, start, stop and switch instances. Native `--world NAME` selects a complete save inside the chosen instance. The existing `server/` remains usable without moving its data. |
| R4 | Target preflight happens before interrupting the current server. Switching announces interruption, saves/stops normally, confirms process exit, completes a fresh offline snapshot, starts the target and verifies local application readiness. |
| R5 | Failure never permits overlapping game servers. After a failed target is confirmed stopped, attempt the original selection once; preserve both instances' files. Unknown ownership or failed termination blocks further starts. |
| R6 | Preserve public coordinates and agreed internal listener contracts. frp, HAProxy, TLS and pack HTTP processes survive switching. Geyser-Spigot stops/starts with Paper; player reconnection is expected. |
| R7 | Install/apply remain explicit offline operations. Switching does not download artifacts, render canonical configuration, import saves or change authentication/UUID policy. Native server writes stay within its assigned instance. |
| R8 | Settings, pack projections, snapshots and retention resolve from the selected instance. Snapshots include all its native saves and non-regenerable plugin/operator state with reproducible runtime/config provenance. |
| R9 | Linux and Windows share lifecycle decisions and preserve current native save validation, `-pause`, runtime hashing and path safety. Managed-mode changes to launch/backup/scene behavior are explicit. |
| R10 | Velocity remains a future entry-layer migration, with documented forwarding/identity/Geyser changes. Record its performance cost and deferral; ship no unused proxy framework. |

## Acceptance criteria

These are implementation gates. The design delivery did not claim these tests
had run; implementation evidence is recorded separately under `research/`.

| ID | Observable outcome | Requirements |
| --- | --- | --- |
| AC1 | Concurrent requests through supported launchers/scenes produce at most one game-server child. Controller loss at each launch boundary, stale state, PID reuse and unowned processes cannot authorize another start. | R1, R5, R9 |
| AC2 | Invalid profile/runtime/hash/Java/save/settings/path/entry contract fails before interrupting the current instance, with no hidden installation or config application. | R2, R4, R7 |
| AC3 | A successful switch records ordered stop/exit/snapshot/start/readiness, preserves entry-sidecar PIDs and public addresses, and permits Java/Bedrock reconnection. | R3, R4, R6 |
| AC4 | Stop timeout, snapshot failure, target crash/timeout, controller loss and failed recovery produce documented safe states; reserved target inputs and captured original provenance prevent recovery from silently using changed configuration. No restart loop or automatic file rollback. | R4, R5 |
| AC5 | Two instances with the same save name keep independent inventories, statistics, advancements, plugin databases, pack projections and snapshots. No in-place save downgrade is implied by selection. | R2, R7, R8 |
| AC6 | Retention cannot prune another instance/deployment. Switch snapshots bypass interval skipping and contain generation-specific settings/runtime/config provenance in a collision-free envelope; all source/target containment checks remain effective. | R4, R8 |
| AC7 | Legacy launch/backup/scene regressions pass on Windows and Linux, including native first boot and foreground console shutdown; catalog mode uses one context, requires prepared saves and never silently falls back to root settings. | R3, R8, R9 |
| AC8 | Baseline Paper works end-to-end; every additional exact 26.3/1.21.x build is admitted only after separate Java/plugin/auth/Bedrock/save/pack checks. A version label or matching hash alone never claims compatibility. | R2, R6, R7 |
| AC9 | Future Velocity migration retains data directories, instance IDs, snapshots and lifecycle commands, while explicitly changing forwarding/auth configuration and repeating identity/network validation. | R10 |

## Out of scope

- Velocity installation, performance research/benchmarking, Limbo, seamless
  sessions, concurrent servers, shared player databases or universal protocol
  compatibility promises.
- Fabric/Forge/ASP adapters, arbitrary executable profiles, Docker/systemd
  frameworks, web administration and public control APIs.
- Automatic imports/upgrades/downgrades, directory moves, credential/identity
  migration or adoption of externally launched running servers.

## Design delivery acceptance

- Requirements map to concrete design contracts and ordered implementation
  steps with validation, rollout and rollback boundaries.
- Independent findings and corrections are recorded; final review has no
  unresolved blocking design findings.
- Real spec/research context manifests validate.
- Design approval was received on 2026-11-28; task is now `in_progress`.
  Live specs are updated only for verified implementation behavior.
