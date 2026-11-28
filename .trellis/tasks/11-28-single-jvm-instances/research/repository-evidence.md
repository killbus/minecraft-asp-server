# Research: Repository contracts for isolated single-JVM instances

- Query: Which existing launch, configuration, scene, resource-pack, identity and backup contracts must a multi-instance design preserve or explicitly change?
- Scope: internal, read-only source inspection; design delivery only
- Date: 2026-11-28
- Baseline: `feat/single-world-start` at `0911d50`, as supplied by the coordinating session; working root `D:/Repositories/minecraft-asp-server/.tmp/single-world-start`. The outer checkout is not this design's baseline.

## Findings

### 1. Launchers currently select a save, not an isolated server instance

| Files found | Evidence and implication |
| --- | --- |
| `scripts/start.sh` | Lines 24-49 parse `--world`, enter fixed `../server`, and reject missing or linked native-save markers. Lines 74-84 select `$JAVA`/PATH and require Java 25+. Lines 101-103 execute fixed `paper-server.jar` with fixed heap arguments. |
| `scripts/start.cmd` | Lines 50-55 enter fixed `..\server` and validate native-save markers/reparse points. Lines 76-84 default to a machine-specific Java path and check existence, without the shell launcher's version probe. Line 100 starts the fixed JAR. Lines 101-106 preserve Java status and `-pause`. |
| `scripts/select_resource_pack.py` | Lines 152-180 use fixed repository settings and `server/server.properties`; lines 130-145 and 192-194 write the single `.tmp/startup/server.properties` projection. |
| `.gitignore` | Lines 2, 7, 10 and 13 ignore `server/`, `.tmp/`, `backups/`, and immediate `settings/*.json`; a new `instances/` tree and nested local settings need deliberate ignore rules. |

Recommendations:

- Introduce an explicit resolved instance root and pass it through launch, runtime verification, configuration application, pack projection and backup. Do not create a `server` symlink/junction alias to route selection: existing contracts refuse links in controlled paths.
- Retain the native `--world NAME` contract within the selected instance. Omitted selection must use that instance's canonical `level-name`; explicit selection must refer to an existing primary save and not create or convert it.
- Preserve native dimensions and whole primary saves. Separate instances must not share writable save directories, plugin databases, identity state or configuration output.
- Preserve `-pause`, working-directory independence and meaningful exit status through wrappers. Validation must still precede Java/backup side effects.
- Make Java requirements part of each pinned profile and resolve executable paths from host settings. Do not infer an exact Java requirement from a display label such as `1.21` or assume all profiles accept 25+. Distinguish one active game-server JVM from a short Java-version preflight process.
- The lowest-risk adoption path is to register the existing `server/` as an explicit initial instance. Any later physical move must be a separately validated offline operation; do not silently relocate live data.

### 2. Process ownership and lifecycle control do not yet exist in the core

| Files found | Evidence and implication |
| --- | --- |
| `scripts/start.sh` | Lines 93-96 run a pre-start backup, warn on failure, then execute Java. There is no managed process lock or current-server stop operation in this entrypoint. |
| `scripts/start.cmd` | Lines 90-100 have the same warn-and-continue backup behavior and direct Java invocation. |
| `config/server.properties` | Line 16 disables RCON; line 35 disables the management server; lines 55-56 have an empty RCON password and port 25575. Existing remote administrative control cannot be assumed. |
| `scripts/scenes/frpc.sh` | Lines 1098-1119 type `stop` into a tmux pane, wait for `pane_dead`, leave the session running on timeout, and kill the session only after success. This is Linux-scene control, not a Windows or core lifecycle API. |
| `scripts/scenes/frpc.sh` | Lines 1044-1051 report startup after tmux respawn; they do not verify Paper application readiness. |
| `scripts/scenes/frpc-shared-tcp.sh` | Lines 1724-1736 likewise report success after spawning the server window. |
| `scripts/backup.sh` / `scripts/backup.cmd` | Shell lines 103-115 and CMD lines 81-95 detect any matching `-jar ...paper-server.jar` process conservatively. This detection has neither instance identity nor authority to control a process. |

Recommendations:

- Specify one lifecycle owner for both operating systems. Owned stdin plus a local authenticated command channel is compatible with disabled RCON; enabling local RCON would instead be an explicit configuration/security change. A bare PID file or tmux-pane name is insufficient ownership.
- Separate an operation lock from server ownership. The protection must survive an owning client's exit, cover the server's lifetime, and serialize start/stop/switch/backup operations across wrappers and scenes. State should retain instance, selected world, Java PID, process creation identity and startup generation, with atomic publication.
- Account for owner crash while Java remains alive, Java crash, PID reuse, stale state, unreadable process information, a foreign listener, and an unowned manual Java process. Refuse ambiguous actions; never kill/adopt unrelated processes automatically. A lock only protects cooperating launchers, so document that it cannot prevent arbitrary manual `java` execution.
- Stop the owned process gracefully, wait for actual process exit and endpoint release, then snapshot/start. A stop timeout must leave the current state blocked for investigation, with no target launch and no automatic kill.
- Readiness must belong to this launch generation and process. Require fresh application readiness plus the configured Java/Bedrock capabilities; a bound TCP port or historical log text is insufficient. Java checks must account for the required PROXY header. State which checks run offline, locally at runtime, and through a real public client.
- Make a fresh offline snapshot mandatory for switch where promised by the requirements; do not reuse launchers' warning-and-continue policy, interval skip, `ASP_SKIP_BACKUP`, or `ALLOW_ONLINE` to imply the same protection. Preserve or intentionally deprecate those legacy standalone behaviors.
- On target failure, confirm target exit before restarting the old instance with its previous world/profile/projection. Keep target data and failure evidence intact. If ownership or target shutdown is uncertain, stop recovery rather than creating a second JVM. Bound automatic recovery attempts.

### 3. Runtime and configuration utilities are reusable, but not version compatibility guarantees

| Files found | Evidence and implication |
| --- | --- |
| `runtime.lock.json` | Lines 8-16 pin Paper **26.2 build 135**, its artifact URL and SHA-256. Lines 4-5 scope datapacks to `world/datapacks`. Geyser lines 41-45 pin **2.12.1-SNAPSHOT b1302-cbd42b8a0c47cef046b408411508c67f82cd8e3c**; Floodgate lines 31-35 pin **2.2.5-SNAPSHOT b141-81b65cc**. |
| `scripts/verify_runtime.py` | Lines 92-104 validate versions, hashes and optional build/URL metadata. Lines 112-125 require exactly one `paper-server.jar`, plugins directly under `plugins/`, and datapacks under explicitly declared directories. Lines 223-228 report undeclared artifacts. CLI lines 240-241 already accept `--lock` and `--server-dir`. |
| `scripts/install_runtime.py` | Lines 103-104 already accept `--lock` and `--server-dir`; it imports verifier helpers and preserves the single lock/path grammar. |
| `scripts/apply_config.py` | Lines 323-325 accept `--config-dir`, `--lock`, and `--server-dir`. Lines 235 onward plan against an explicit target root; lines 298 onward apply reviewed source files. |

Recommendations:

- Keep Paper-only scope initially and reuse the canonical filename within each root; this does not require generalizing to arbitrary server engines.
- A profile identifies an exact Minecraft version, build, Java policy, runtime lock and matching configuration bundle. `26.3`/`1.21` names in a design are examples until real builds, hashes, plugins and configs are established. Never install an ambiguous `latest` or relabel the existing 26.2 bundle as compatible with an older server.
- Runtime integrity, configuration drift checks and actual version compatibility are different gates. Plugin loading, native options, property persistence, NetherNet, client login and protocol translations need native smoke tests for each supported profile.
- Datapack declaration remains save-relative. Selecting another `--world` must not copy the default world's datapack automatically.
- No installer or configuration application should mutate a running instance. Target preparation and preflight must be distinguishable from switch; preflight failure must keep the old server running.

### 4. Host, profile and instance configuration need explicit ownership

| Files found | Evidence and implication |
| --- | --- |
| `scripts/host_settings.py` | Lines 71-93 require schema 1 and `values`; the only optional root members are `resource_packs` and `backup`, and unknown keys fail. Lines 105-118 validate those sections without resolving credential references. |
| `scripts/apply_config.py` | Lines 165-187 separate settings reading and credential resolution; lines 320 onward expose the explicit settings/rendering CLI. |
| `scripts/select_resource_pack.py` | Lines 155-169 read fixed `settings/minecraft-server.json`; lines 158-163 refuse the retired standalone resource-pack file; lines 185-194 select world/default policy and clear obsolete native pack fields in a projection. |
| `scripts/backup_settings.py` | Lines 73-80 also consume fixed `settings/minecraft-server.json`. `--settings-dir` changes the snapshot source, not this policy owner's location. |

Recommendations:

- Define one owner for host coordinates, local Java executable paths, backup disks and credential references; one for reviewed version/profile templates and locks; one for mutable instance data and world-specific pack policy. Avoid letting duplicate host/profile settings silently compete.
- Any new profile/instance document or schema revision must be explicit because current host decoding rejects extra keys. Preserve old-file behavior through a documented adapter/migration, with no silent in-place overwrite.
- The renderer rejects settings values no selected manifest declares. If a host document serves profiles with different template sets, specify a validated projection/subset of host values rather than blindly passing a superset or weakening typo detection.
- Startup and backup must keep validating credential-reference syntax without resolving unused deployment secrets. Configuration application resolves only the secrets it actually uses.
- Namespace generated properties by instance and startup generation. Always derive from that instance's canonical properties, not another instance's last projection. Paper may persist resolved CLI values to its selected configuration file; do not assert launch is entirely read-only at runtime.

### 5. Existing network ports and authentication are concrete migration constraints

| Endpoint / setting | Evidence |
| --- | --- |
| Paper Java backend | `config/server.properties:64`: 25565; `scripts/scenes/frpc-shared-tcp.sh:158`: `127.0.0.1:25565`. |
| Shared frp/HAProxy TCP mux | `scripts/scenes/frpc-shared-tcp.sh:157`: `127.0.0.1:25566`. |
| HAProxy TLS termination | `scripts/scenes/frpc-shared-tcp.sh:160`: `127.0.0.1:25567`. **25567 is already allocated**, so the earlier conversational backend-port example must not become an executable default. |
| Plain LAN Java frontend | `scripts/scenes/frpc-shared-tcp.sh:161`: `0.0.0.0:25564`. |
| Geyser signaling/media | `config/plugins/Geyser-Spigot/config.yml:22`: 19132; lines 25, 30 and 45 select same-port WebRTC, `nethernet`, and `builtin` signaling. |
| Java authentication | `config/server.properties:48`: `online-mode=false`. |
| Bedrock authentication | `config/plugins/Geyser-Spigot/config.yml:95`: `auth-type: online`. Presence of Floodgate does **not** establish active `floodgate` authentication. |
| Real IP to Paper | `config/config/paper-global.yml:114`: PROXY protocol enabled; `config/plugins/Geyser-Spigot/config.yml:254`: Java HAProxy protocol enabled. |
| Bedrock media real IP | Geyser config lines 302-303 trust UDP PROXY relays at `127.0.0.1`; line 309 leaves signaling-address preference disabled. |
| Velocity | `config/config/paper-global.yml:115-118`: disabled, with empty secret. |
| Floodgate state | `config/plugins/floodgate/config.yml:4,9,26-38`: generated key, username prefix `.`, linking enabled, own linking database disabled. |

Recommendations:

- All mutually exclusive direct instances can reuse the existing backend endpoints. Validate effective binds, TCP/UDP roles and port collision rules as a whole; do not allocate a future proxy port over the TLS endpoint.
- Preserve current authentication settings during initial adoption and record observed UUIDs/permissions/inventories for Java and Bedrock migration validation. Do not infer UUID behavior from `online-mode` alone or change authentication just because a proxy is introduced later.
- Keep generated Floodgate keys, linkage information and plugin player state as instance data. A future proxy migration must specify how required identity state moves and verify it before switching public routing.
- Later Velocity adoption changes the ingress target, Geyser artifact/config location and Paper forwarding mode together. Declare this a future verified migration, not an already tested toggle or a guarantee of cross-version compatibility.

### 6. Scene and pack-service lifecycles must be separated from instance switching

- `scripts/scenes/frpc.sh:1098-1119` stops the server and then kills the whole tmux session. `scripts/scenes/frpc-shared-tcp.sh:1757-1766` calls that teardown and additionally stops the mux and removes its state. Therefore an instance switch must not be implemented as scene `down` followed by scene `up` if network entry is to remain stable.
- `scripts/scenes/frpc-shared-tcp.sh:1510-1523` separately builds an owned resource-pack service command; the existing scene owns it for the scene lifetime. `scripts/serve_packs.py:47-50` already accepts bind, port, directory and prefix; defaults are port 8000, `server/packs` and `/packs/`.
- Keep sidecars and pack serving under host/scene ownership, while the server window invokes the shared lifecycle owner. Existing full-scene teardown must still wait for a confirmed server stop before destroying the owner/control channel.
- A host-level public pack directory is a natural extension of the existing `--directory` contract. Preserve immutable URL/hash-addressed pack files across switches; do not repoint a constant URL at different bytes or serve entire instance directories containing settings and player data.
- Profile/world pack selection and actual public availability are different checks. Retain current null/default/world semantics, URL validation, SHA-1 validation and read-only `--check`.

### 7. Backups must be namespaced before sharing destinations among instances

| Files found | Evidence and implication |
| --- | --- |
| `scripts/backup.sh` | Lines 118-134 skip based on newest complete snapshot in each whole target; line 145 creates `<target>/<timestamp>`. Lines 258-268 prune at that same target scope. One instance could therefore suppress or prune another instance's snapshots. |
| `scripts/backup.cmd` | Lines 156-158 similarly examine all complete children; line 170 writes `<target>\<timestamp>`. |
| `scripts/backup_cleanup.ps1` | Lines 53-67 enumerate timestamp directories under the target and prune complete/partial entries after containment checks. |
| `scripts/backup.sh` | Lines 155-166 copy every top-level native save; 168-229 copy root player/config files, Paper config, plugin directories, and host settings. Lines 234-254 hash copied content and write `COMPLETE` last. |
| `scripts/backup_settings.py` | Lines 77-98 validate source overlaps, nested/duplicate targets and existing timestamp children. Validation currently knows the selected server/settings roots, not an entire future catalog of instance roots. |
| `docs/SINGLE-WORLD-SOP.md` | Lines 431-451 define five complete snapshots per target, excluded JARs/caches/packs, conservative offline checking and manual restore verification. |

Recommendations:

- Use a host-unique instance namespace beneath each configured target, then a unique snapshot identifier. Scope freshness, `KEEP`, partial cleanup and destructive containment to that namespace. Validate backup roots against **all** managed instance/data/config paths so one instance cannot back up inside another.
- Preserve complete-save copying, player files, plugin data, settings provenance, per-file manifests, completion-last, independent mirrors and primary-target failure semantics. Do not turn SQLite/external plugin state into shared cross-version storage accidentally.
- Add snapshot metadata for instance/profile identity, exact locks/template provenance, selected world and relevant host settings. Existing snapshots exclude JARs and do not capture the root runtime/config lock documents, so current directory copying alone cannot establish which pinned runtime must be restored later.
- Keep old unnamespaced snapshots readable and untouched until an explicit migration. Do not let new retention traverse and delete legacy or other-instance directories.
- Define restore as a stopped, verified operation into the matching instance or a fresh clone. Cross-version upgrades clone complete instance state first; rollback returns to the preserved old data and never downgrades an already upgraded save in place.
- Required switch backup should represent the just-stopped instance, not only the about-to-start target. State how backup failure leaves the old instance stopped or restarts it, and report that truthfully.

## Related specs

- `.trellis/spec/backend/single-world-start.md`: native `--world`, launcher compatibility, pack projection, complete offline snapshots and fixed host-settings ownership.
- `.trellis/spec/backend/config-bundle.md`: source/secret/instance classification, explicit rendering, manifest completeness, atomic writes and host-value validation.
- `.trellis/spec/backend/runtime-inventory.md`: pinned artifacts, shared verifier/installer grammar, refusal on drift and forbidden `latest` substitution.
- `.trellis/spec/backend/frpc-scenes.md`: optional composition, PROXY pairing, scene ownership and server-last ordering.
- `.trellis/spec/guides/index.md`: cross-layer data-flow and value reuse review.

The current single-world spec explicitly excludes a profile catalog/hot switch. Multi-instance work must intentionally revise that scope when implemented; research/design artifacts alone must not pretend the existing implementation already supports it.

## External references

- Existing runtime lock records Paper's source at <https://papermc.io/downloads/paper> and exact artifact URLs/hashes, and Geyser/Floodgate/ViaVersion source/build references. These are repository provenance, not new compatibility verification.
- No external network requests were made. No new claims about 26.3/1.21, Geyser-Velocity or a future Java/plugin matrix are established by this research.

## Caveats / Not Found

- No live Java process was started, no server was stopped, no runtime data was migrated, and no network probe or new gameplay test was run. Findings cite committed source behavior, not production observations.
- No cross-platform core start/stop/switch owner, durable mutual-exclusion contract, per-instance configuration resolver, or generation-specific application-ready protocol exists in the inspected current entrypoints.
- Repository fixtures cover many current contracts (`test_single_world_scripts.py`, `test_single_world_scenes.py`, `test_resource_pack_selection.py`, `test_backup_settings.py`, `test_apply_config.py`, `test_verify_runtime.py`, scene tests), but fake Java/process tests cannot prove native Paper/Geyser/UUID compatibility. Future implementation acceptance must separately schedule native Windows/Linux and client-level smoke checks.
- Exact compatibility for the illustrative 26.3/1.21 profiles remains deferred until versions/builds are pinned and tested. Smooth migration means stable data/lifecycle boundaries with a verified later ingress change, not zero-downtime switching or automatic world-version conversion.
