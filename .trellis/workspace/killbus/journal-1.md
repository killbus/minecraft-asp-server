# Journal - killbus (Part 1)

> AI development session journal
> Started: 2026-10-16

---



## Session 1: Optional frpc tmux helper
<!-- trellis-session: v=2 fp=1640712d42f8ba23 -->

**Date**: 2026-11-13
**Task**: Optional frpc tmux helper
**Branch**: `main`

### Summary

Added optional scripts/scenes/frpc.sh for server + N frpc windows in tmux; documented it as non-core; fixed exec bits on shell entry points.

### Git Commits

| Hash | Message |
|------|---------|
| `ff9f677` | feat(scripts): add optional frpc tmux session helper |
| `5af0a8f` | chore(scripts): mark shell entry points executable |

### Status

[OK] **Completed**


## Session 2: NetherNet/Terracotta root cause and SOP 4.2
<!-- trellis-session: v=2 fp=ff4398e5bb2516f3 -->

**Date**: 2026-11-14
**Task**: NetherNet/Terracotta root cause and SOP 4.2
**Branch**: `main`

### Summary

Bedrock Terracotta traced to NetherNet signalling, not frp/ports: the advertised address must be a numeric public IP, and a stale plugins/Geyser-Spigot/nethernet identity makes registration fail with a non-retryable Warden 500. Corrected the SOP acceptance gate and documented both failure modes.

### Main Changes

- docs/ASP-SOP.md: new 4.2 entry-point/troubleshooting section, rewritten section 5 Bedrock acceptance items, Geyser rows in 4/9 and a section 7 pointer
- local reproduction: advertise-addresses as <udp-node-host>:<udp-port> gave 'Advertised address 198.18.103.7 is special purpose, no player can reach it'; the same entry as <udp-node-ip>:<udp-port> registered and printed https://<assigned>.wdn.gg
- live Warden NXS probes: anonymous register, recovery register, PoW complete and a java.net.http client all returned 201, so the reported 500 was persisted-state related rather than an outage

### Git Commits

| Hash | Message |
|------|---------|
| `fda2c49` | docs(sop): correct Bedrock/NetherNet acceptance and add 4.2 |

### Testing

- [OK] python -B scripts/verify_runtime.py: all artifacts OK
- [OK] python -B -m unittest discover -s tests -v: 37 passed
- [OK] ASP boot with the numeric advertised address: NetherNet registered with Warden, clean stop

### Status

[OK] **Completed**

### Next Steps

- Linux deployment: keep advertise-addresses numeric, keep nethernet/ persistent, hand players the wdn.gg:443 address
- On a repeat 500: stop, mv nethernet nethernet.bak.<ts>, restart, confirm the registration line


## Session 3: Opt-in PROXY protocol v2 on the frpc shared-port mux
<!-- trellis-session: v=2 fp=d5770001bc42edcc -->

**Date**: 2026-11-16
**Task**: Opt-in PROXY protocol v2 on the frpc shared-port mux
**Branch**: `rewrite/main-20261115`

### Summary

Shipped the opt-in PROXY-protocol chain for the shared-port mux: --proxy-protocol on scripts/scenes/frpc-shared-tcp.sh (accept-proxy on the shared bind, send-proxy-v2 to Paper, default output byte-identical), probe and smoke test speak the header, SOP 10.1.1 records the four switches and the rollback. Verified on the host (smoke test plain + PROXY, live login line with the real public IP) and locally (139 tests, 10 pre-existing skips). Also silenced the smoke harness client-reset tracebacks and rescoped LoginTo's disabled sessions to the mux mode. Bedrock real IP stays a non-goal: a same-LAN client showed the WebRTC ICE address 10.1.1.120:0, which the UDP tunnel PROXY switch would not change.

### Git Commits

| Hash | Message |
|------|---------|
| `f2f2530` | docs(sop): document LoginTo's offline Java accounts |
| `f38b748` | feat(scripts): let the shared-port mux speak PROXY protocol |
| `1121dd1` | fix(tests): stop the smoke harness printing client resets |
| `245ca88` | docs(sop): scope LoginTo's disabled sessions to the mux mode |

### Status

[OK] **Completed**


## Session 4: Bedrock media relay: SOP subsection 10.1.2
<!-- trellis-session: v=2 fp=cea156e8fd9f6ba3 -->

**Date**: 2026-11-16
**Task**: Bedrock media relay: SOP subsection 10.1.2
**Branch**: `rewrite/main-20261115`

### Summary

Closed the Bedrock-real-IP task: research proved the reported address is the selected ICE media path (port 0 is Geyser's own literal), and the operator-side relay chain is now documented in the SOP instead of left in chat.

### Main Changes

- docs/ASP-SOP.md: new subsection 10.1.2 forcing Bedrock media through the frpc UDP relay (proxy_protocol_version = v2, advertise-addresses, webrtc-proxy-protocol-relays, webrtc-port: 0), plus cross-refs in 4.2 and the 10.1 frpc example comment.
- docs/ASP-SOP.md: 10.1.1 and 10.1.2 moved to the end of 10.1 so the section tail (dry-run, smoke test, probe, auto_https, plain_website_check) reads as 10.1 body again; pure move, line multiset unchanged.
- Deployment specifics genericized in the new text: no concrete player name, LAN address or provider host name.

### Git Commits

| Hash | Message |
|------|---------|
| `30d56d4` | docs(bedrock): research the NetherNet player address and its switches |
| `acfdb66` | docs(sop): document the Bedrock media relay chain |
| `e1b1179` | chore(task): archive 11-16-bedrock-real-ip |

### Testing

- [OK] python .trellis/scripts/task.py validate .trellis/tasks/11-16-bedrock-real-ip (4 implement + 3 check entries; only the pre-existing SOP size warning)
- [OK] trellis-check sub-agent on the docs diff: heading order, byte-identical relocation of 10.1.1, claim-by-claim traceability to the research files, ASCII/trailing whitespace/newline, scope - no blocking findings
- [OK] git diff --check -- docs/ASP-SOP.md clean

### Status

[OK] **Completed**

### Next Steps

- Host acceptance not yet run: set proxy_protocol_version = v2 on the UDP tunnel, point advertise-addresses at the frp node's numeric public IP and list it in webrtc-proxy-protocol-relays, then confirm the Bedrock login line shows the public address.
- Open question from the task: Geyser config.yml auth-type (online vs offline + Floodgate).


## Session 5: SOP: advertise-addresses may be a host name
<!-- trellis-session: v=2 fp=93884d6a19eda89a -->

**Date**: 2026-11-16
**Task**: SOP: advertise-addresses may be a host name
**Branch**: `rewrite/main-20261115`

### Summary

Recorded the operator decision to write bedrock.signaling.advertise-addresses as a host name, and replaced the earlier 'numeric only' rule with what the code actually does: the name is resolved here at signalling start and every resolved address must pass the usable-address check.

### Main Changes

- docs/ASP-SOP.md: 4.2 now states the rule (numeric or host name; this deployment uses the name), the fake-IP refusal, and the Advertised address ... resolves to ... log line as the value actually advertised.
- docs/ASP-SOP.md: section 5 acceptance item, the section 7 pointer, the 10.1 mapping example, the 10.1.2 settings table and its closing note no longer say numeric only.
- docs/ASP-SOP.md: 10.1.2 notes that webrtc-proxy-protocol-relays resolves names the same way (TrustedProxies.parse -> IpRangeSet.parse -> InetAddress.getAllByName), so both fields depend on this machine's resolver.

### Git Commits

| Hash | Message |
|------|---------|
| `9c8c3ba` | docs(sop): record the host-name advertise-address policy |

### Testing

- [OK] AdvertisedAddresses / TrustedProxies / IpRangeSet disassembled from server/plugins/Geyser-Spigot.jar to confirm the resolve-then-validate path and name handling
- [OK] docs/ASP-SOP.md ASCII, no trailing whitespace, no CR, body lines within the file's wrap

### Status

[OK] **Completed**

### Next Steps

- server/plugins/Geyser-Spigot/config.yml:54-56 still carries the local never-a-host-name NOTE and is not in the repo; decide whether to rewrite it here or on the host.
- Host acceptance of the relay chain is still outstanding (UDP tunnel proxy_protocol_version = v2, webrtc-proxy-protocol-relays, then check the Bedrock login line).


## Session 6: Declarative mixed frpc scenes
<!-- trellis-session: v=2 fp=89da2236fc90968a -->

**Date**: 2026-11-17
**Task**: Declarative mixed frpc scenes
**Branch**: `rewrite/main-20261115`

### Summary

Added per-process frpc scene manifests, official-frpc UDP PROXY v2 support, shared-TCP composition, examples, diagnostics, and SOP contracts.

### Main Changes

- frpc.sh --scene: one binary/config per section and a server-less lifecycle
- frpc-shared-tcp.sh --scene: sidecars, then HAProxy, then the server
- Documented the real-address chain and the LAN 25565 implication

### Git Commits

| Hash | Message |
|------|---------|
| `757c451` | feat(scenes): add declarative mixed frpc manifests |

### Testing

- [OK] python -B -m unittest tests.test_frpc_scene_manifest tests.test_frpc_shared_tcp_scene tests.test_probe_public_udp -v (73 passed)

### Status

[OK] **Completed**

### Next Steps

- Use the operator-owned scene for two TCP entries plus the official frpc UDP tunnel


## Session 7: LAN Java entry under shared-TCP PROXY mode
<!-- trellis-session: v=2 fp=f8125a2f3a3fcb36 -->

**Date**: 2026-11-17
**Task**: LAN Java entry under shared-TCP PROXY mode
**Branch**: `rewrite/main-20261115`

### Summary

Added an automatic plain Java frontend on 0.0.0.0:25564 when frpc-shared-tcp runs with --proxy-protocol; HAProxy injects PROXY v2 so Paper sees the LAN client address. Covered endpoint validation, hand-written-config ownership, and 32 scene tests. Disabled Geyser debug-mode in the local runtime config.

### Git Commits

| Hash | Message |
|------|---------|
| `d499458` | feat(scenes): add LAN Java frontend in PROXY mode |

### Status

[OK] **Completed**


## Session 8: Certificate expiry observability for shared TCP
<!-- trellis-session: v=2 fp=354ce9b115240914 -->

**Date**: 2026-11-17
**Task**: Certificate expiry observability for shared TCP
**Branch**: `rewrite/main-20261115`

### Summary

frpc-shared-tcp now reports each --tls-cert subject, SANs, notAfter, remaining days, and warnings for expired/not-yet-valid or expiring certificates; MUX_CERT_WARN_DAYS defaults to 7 to match the natfrp renewal window. up writes a MUX_CERT_STATE inventory after the mux is listening, status reports it, and down removes it. Renewal/download remain outside the scene. Added tests for warning/non-blocking behavior, status inventory, up/down lifecycle, and invalid threshold input; 79 tests passed with 10 platform skips.

### Git Commits

| Hash | Message |
|------|---------|
| `7512374` | feat(scenes): report certificate expiry from shared TCP |

### Status

[OK] **Completed**


## Session 10: Port deployment tooling to native single-world startup
<!-- trellis-session: v=2 fp=4cdbf1453eca5a29 -->

**Date**: 2026-11-20
**Task**: Port deployment tooling to native single-world startup
**Branch**: `feat/single-world-start`

### Summary

Adapt later deployment commits on feat/single-world-start. Native packs, protected saves, complete snapshots and world forwarding retain main transport behavior. Main and frozen integration remain unchanged.

### Git Commits

| Hash | Message |
|------|---------|
| `36046e9` | feat(scripts): restore commit subject boundary checks |
| `7307c99` | feat(server): restore deployment tooling for native world selection |

### Testing

- [OK] 307 runnable tests pass across full discovery and affected-module rerun; 10 platform checks skipped. No real server deployment.

### Status

[OK] **Completed**

### Next Steps

- Operator tests the published branch on a stopped deployment using SINGLE-WORLD-SOP.


## Session 11: Select native resource packs by startup save
<!-- trellis-session: v=2 fp=77a259d1dab08ff3 -->

**Date**: 2026-11-20
**Task**: Select native resource packs by startup save
**Branch**: `feat/single-world-start`

### Summary

Add optional host pack policy with global fallback, per-save overrides and SHA-1 caching; document full original save deployment.

### Main Changes

- Keep canonical properties unchanged through generated native config when pack policy is enabled.
- Record fresh-map provenance and bounded Nether tick conversion caveat.

### Git Commits

| Hash | Message |
|------|---------|
| `8894cce` | feat(server): select native resource packs by startup save |
| `432ec36` | docs(sop): document a fresh Trials save deployment |

### Testing

- [OK] 93 scoped tests passed; 3005 Java Properties differential cases matched.
- [OK] Native Paper config selection and Java 26.2/26.3 cache transfer probes passed.

### Status

[OK] **Completed**

### Next Steps

- Pull feat/single-world-start on the host, configure resource_packs in ignored minecraft-server.json and prepare the complete save before restart.


## Session 12: Unify host resource-pack settings
<!-- trellis-session: v=2 fp=40651d6cc5e14302 -->

**Date**: 2026-11-20
**Task**: Unify host resource-pack settings
**Branch**: `feat/single-world-start`

### Summary

Consolidate startup resource-pack policy into minecraft-server.json with shared schema decoding and isolated renderer/startup consumers; fold the correction into the published feature by explicit user-authorized fixup/rebase.

### Main Changes

- Retain native fallback without inspecting properties when no pack policy exists; refuse leftover standalone policies with migration guidance.

### Git Commits

| Hash | Message |
|------|---------|
| `8894cce` | feat(server): select native resource packs by startup save |

### Testing

- [OK] 109 scoped tests pass with no skips; Bash, AST, schema and whitespace checks pass. No production/live-client test in this correction.

### Status

[OK] **Completed**

### Next Steps

- Reconcile the rewritten test branch on the deployment host; merge any former standalone pack policy into resource_packs before startup.


## Session 13: Configure backup targets and fix TLS template generation
<!-- trellis-session: v=2 fp=7c9705e59027d36b -->

**Date**: 2026-11-20
**Task**: Configure backup targets and fix TLS template generation
**Branch**: `feat/single-world-start`

### Summary

Move backup destinations into host settings; fix unintended command substitution in multi-certificate HAProxy comments. Fresh Trials save extracted locally for whole-folder upload.

### Git Commits

| Hash | Message |
|------|---------|
| `ffc21b7` | feat(server): configure backup targets in host settings |
| `ae52b69` | fix(scripts): prevent command substitution in TLS config comments |

### Testing

- [OK] 129 backup, launcher, renderer and selector tests passed; 57 scene tests passed; no skips. Shell, PowerShell, Python syntax and whitespace checks passed.

### Status

[OK] **Completed**

### Next Steps

- Pull feat/single-world-start on the server; configure backup.targets and start with --world trials.


## Session 14: Review isolated single-JVM instance design
<!-- trellis-session: v=2 fp=fe81f62b39f616a5 -->

**Date**: 2026-11-28
**Task**: Review isolated single-JVM instance design
**Branch**: `feat/single-world-start`

### Summary

Delivered planning for isolated Paper instances and mutually exclusive switching on the single-world branch. Velocity deferred for additional performance cost; no performance research or product implementation. Independent review findings corrected and re-review approved for user design approval; task remains planning.

### Main Changes

- Added PRD, design, implementation plan, repository evidence and review dispositions for single-jvm-instances.

### Git Commits

(No commits - planning session)

### Testing

- [OK] Trellis manifests and document JSON/fence/status checks passed; native runtime tests are future implementation gates.

### Status

[OK] **Design delivery completed; implementation remains planning**

### Next Steps

- Obtain subsequent approval of reviewed design before task start and implementation.


## Session 15: Deliver isolated instance lifecycle candidate
<!-- trellis-session: v=2 fp=1820c765ebc4c5e2 -->

**Date**: 2026-11-28
**Task**: Deliver isolated instance lifecycle candidate
**Branch**: `feat/single-world-start`

### Summary

Implemented and independently reviewed mutually exclusive Paper instances with Geyser in Paper. Velocity deferred for performance cost. Code candidate delivered; Windows final testing paused by user and native admission/rollout pending. Task remains in_progress.

### Main Changes

- Added ownership leases, serialized lifecycle and recovery, private snapshots, offline writer guards, scene/pack integration and operator SOP.
- Added reviewed isolated candidate acceptance harness without a production admission bypass.

### Git Commits

| Hash | Message |
|------|---------|
| `fa9a14f` | feat(server): add isolated instance lifecycle control |

### Testing

- [PARTIAL] Linux final discovery: 516 run, 488 passed, 27 skipped, one unchanged website-helper error reproduced on baseline 0d58023.
- [OK] Linux harness and semantic tests: 24 passed; final core group: 47 passed and one Windows-only skip. Source hashes and Python/Bash/JSON syntax checks passed.
- [PAUSED/PENDING] Windows testing remains paused; no real Paper/Geyser runtime, production deployment or save migration occurred.

### Status

[OK] **Implementation candidate delivered; task remains in_progress pending Windows and native acceptance**

### Next Steps

- Resume Windows regression only after user authorization; native HAProxy smoke requires the missing dependency.
- Collect native client/save/identity/pack/real-IP/reconnect evidence in an authorized scratch deployment, then review admission. Do not archive task before acceptance.


## Session 16: Review deployment backup policy and explicit migration
<!-- trellis-session: v=2 fp=56c2f31ddb02799b -->

**Date**: 2026-11-28
**Task**: Review deployment backup policy and explicit migration
**Branch**: `main`

### Summary

Delivered independently reviewed design: catalog-v2-only deployment policy and migration; snapshot-layout3-only core; standalone flat/layout2 history verifier. User corrections incorporated and D1-D3 resolved. Planning remains awaiting implementation approval.

### Main Changes

- Centralized policy, immutable owner lifetime, shared authenticated backup dispatch, coherent manual capture and strict declared raw writers.
- Removed proposed no-catalog compatibility; specified prior-release stop/backup, explicit root adoption, history isolation and pending admission boundary.

### Git Commits

(No commits - planning session)

### Testing

- [OK] PASS independent design re-review; task JSONL and document/schema/whitespace checks passed.
- [OK] No runtime tests or product changes; Windows execution remains paused and native admission pending.

### Status

[OK] **Reviewed design delivered; implementation remains planning**

### Next Steps

- Obtain user approval of final planning summary before task.py start and implementation; keep actual settings/saves/backups unchanged.


## Session 17: Deliver deployment backup policy Linux candidate
<!-- trellis-session: v=2 fp=7f4fc6bb3e5862b9 -->

**Date**: 2026-11-28
**Task**: Deliver deployment backup policy Linux candidate
**Branch**: `main`

### Summary

Implemented approved catalog2 shared backup policy and explicit migration; current layout3 core and standalone historical verification independently reviewed and Linux verified. Windows/native acceptance remains open.

### Main Changes

- Required catalog2 for all operational roots; frozen deployment policy, shared backup IPC/lease dispatch, coherent manual capture and layout3-only retention.
- Standalone legacy verifier and migration/operator docs/specs delivered; clarified values versus entry rendering contracts.

### Git Commits

| Hash | Message |
|------|---------|
| `3cf815d` | feat(server): centralize deployment backup policy |

### Testing

- [OK] Disposable Debian Python 3.11.2/PyYAML 6.0.3: full 524 tests, 520 passed, 4 Windows-only skipped; 64 Python AST, 5 Bash syntax, 5 JSON and 115 source hashes passed.
- [OK] Independent review fixed legacy empty-envelope gap and uncertain status STOPPED report; staged whitespace and context manifests passed.

### Status

[OK] **Linux implementation candidate delivered; Windows/native acceptance pending**

### Next Steps

- Keep task in_progress; Windows runtime tests paused by user and native Paper/Geyser admission pending. No host migration or rollout performed.


## Session 18: Deliver catalog-owned entry rendering design
<!-- trellis-session: v=2 fp=0b117979959d9c04 -->

**Date**: 2026-11-28
**Task**: Deliver catalog-owned entry rendering design
**Branch**: `main`

### Summary

Designed four entry-owned native parameters, selected offline apply and strict duplicate migration; independent review passed after source-baseline and candidate-generation corrections. Implementation approval pending.

### Main Changes

- Converged PRD/design/implementation plan, two source-backed research reports and curated context manifests; no product code or live specs changed.
- Defined selected/raw/artifact boundaries, source capture before lease, semantic checks before writes, stale-admission migration and historical evidence preservation.

### Git Commits

(No commits - planning session)

### Testing

- [OK] PASS independent design review after two corrections; task context and planning document checks passed.
- [OK] No runtime tests or native acceptance; Windows runtime testing remains paused by user.

### Status

[OK] **Reviewed design delivered; implementation remains planning**

### Next Steps

- Obtain subsequent approval of the final planning summary before task.py start and implementation. Preserve existing worktree/stash and unrelated extensions.


## Session 19: Deliver catalog-owned entry rendering Linux candidate
<!-- trellis-session: v=2 fp=7c0cc37e27ed0501 -->

**Date**: 2026-11-29
**Task**: Deliver catalog-owned entry rendering Linux candidate
**Branch**: `main`

### Summary

Implemented approved catalog-owned entry generation and explicit offline selected apply; independent review and final Linux gate passed. Windows/native acceptance remains open.

### Main Changes

- Entry owns three native ports and the advertised endpoint; reserved settings/CLI/environment inputs refuse, while shared native semantics and coherent source capture guard publication.
- Updated templates, operator migration/SOPs and backend specs; candidate provenance and old layout3 captured evidence remain explicit and compatible.

### Git Commits

| Hash | Message |
|------|---------|
| `e81eb76` | feat(server): generate entry configuration from catalog |

### Testing

- [OK] Disposable Debian Python 3.11.2/PyYAML 6.0.3: 535 tests, 531 passed, 4 Windows-only skipped; 66 Python AST, 5 JSON, 26 template hashes, 5 Bash syntax and 116 source hashes passed.
- [OK] Independent whole-scope review PASS after descriptor read, manifest error and test coverage corrections; all staged implementation bytes match the tested source. Context, documentation JSON and whitespace checks passed.

### Status

[OK] **Linux implementation candidate delivered; Windows/native acceptance pending**

### Next Steps

- Keep task in_progress: Windows runtime tests paused by user; real Paper/Geyser native acceptance, renewed admission and host rollout remain pending. No actual settings/saves/history/control changed.


## Session 20: Complete instance backup recovery
<!-- trellis-session: v=2 fp=dfd0cecc258d67cd -->

**Date**: 2026-11-29
**Task**: Complete instance backup recovery
**Branch**: `feat/backup-recovery-completeness`

### Summary

Delivered layout4 recovery inputs, admission2 report capture, tooling lifetime identity, standalone history, reviewed manual migration and source-loss reconstruction. Independent review passed. Linux full582 plus final deltas; Windows affected suites passed with honest first-run attribution. Production unchanged and unadmitted; unrelated main WIP preserved.

### Main Changes

- Added complete catalog/report/tooling/recovery provenance and read-only verification.

### Git Commits

| Hash | Message |
|------|---------|
| `e28649a` | feat(server): preserve complete instance recovery inputs |

### Testing

- [OK] Linux582 full pass plus30 legacy and1 frozen test; Windows169 scenes/snapshot,37 candidate/tooling,54 recovery/migration/history plus final deltas;41 existing renderer fixture union pass.

### Status

[OK] **Completed**

### Next Steps

- Production upgrade remains an offline operation requiring real reviewed admission; do not fabricate current missing evidence.


## Session 21: Deliver operation boundaries with Linux validation
<!-- trellis-session: v=2 fp=e40554b1ca1a6396 -->

**Date**: 2026-11-29
**Task**: Deliver operation boundaries with Linux validation
**Branch**: `feat/deployment-operation-boundaries`

### Summary

Completed and independently reviewed stopped-instance protection, deployment-owned packs, explicit admission preparation/publication, and stable Python entry environments. Linux covers 45 modules and 678 unique tests: 666 executed passes, 12 Windows-only skips, all 27 required Linux sentinels. Fixed nested private directory modes and portable-Python venv fixtures; affected Windows regressions and ACL proof pass. Archived the parent and three children. No production deployment or Minecraft startup performed.

### Main Changes

- Keep admission affirmative while allowing safely stopped unadmitted instances to be protected; publish packs under deployment public/packs.
- Prepare private admission bundles and require explicit reviewed publication; preserve one lexical Python interpreter across wrappers, tmux and detached owners.

### Git Commits

| Hash | Message |
|------|---------|
| `fc28822` | feat(server): separate protection and admission operations |

### Testing

- [OK] Linux: 666 executed passes / 678 unique methods; 12 Windows-only skips; all 27 Linux sentinels; combined final report retains initial failures and focused corrections.
- [OK] Independent final review PASS; affected Windows permission/venv regression checks PASS; tested source digests and residual-helper audit verified.

### Status

[OK] **Completed**

### Next Steps

- Fast-forward main and push origin/main under existing authorization; preserve unrelated main-workspace changes.


## Session 22: Complete verified offline production migration
<!-- trellis-session: v=2 fp=cd6be0744e51490d -->

**Date**: 2026-11-29
**Task**: Complete verified offline production migration
**Branch**: `main`

### Summary

Deployed the reviewed release to stopped production; selected persistent Python, published exact pack bytes, verified both configured layout5 backups, retained private rollback/evidence, and completed independent review.

### Main Changes

- Production remains stopped with admission absent; native configuration, instance identity and effective pack policy preserved.
- Operational task archived; no product code or unrelated local work changed.

### Git Commits

| Hash | Message |
|------|---------|
| `d733fa4` | ops: record verified production migration |

### Testing

- [OK] PASS: 26 native configuration checks, 9 runtime artifacts, 1491 current native files and 29 private profile files preserved.
- [OK] PASS: actual serving wrapper GET/HEAD and five rejection paths; two layout5 snapshots independently verified; historical backup membership and metadata preserved.
- [OK] PASS: independent final evidence review and durable private evidence manifest verification; no full restore, gameplay or public endpoint claim.

### Status

[OK] **Completed**

### Next Steps

- Runtime admission requires separate real native acceptance; production was not started by this migration.


## Session 23: Optional admission startup delivered
<!-- trellis-session: v=2 fp=6f7c9d5127c3418b -->

**Date**: 2026-11-29
**Task**: Optional admission startup delivered
**Branch**: `main`

### Summary

Decoupled manual admission from startup while retaining automatic validation and truthful backup observation. Independent review PASS; Linux309 passed/1 Windows-CMD skip after42-test fixture rerun, Windows39 passed. Integrated/pushed main and fast-forwarded stopped production to0b7a5d5 under both leases. Actual serverctl --check and shared-TCP scene dry-run passed with absent evidence; protected inputs unchanged and no game startup. Production evidence independently reviewed; task archived.

### Git Commits

| Hash | Message |
|------|---------|
| `0b7a5d5` | fix: make admission evidence optional at startup |
| `43ab5ce` | ops: record optional admission production delivery |

### Status

[OK] **Completed**


## Session 24: Remove admission from normal operation
<!-- trellis-session: v=2 fp=6c06fe1cf5f394ba -->

**Date**: 2026-11-29
**Task**: Remove admission from normal operation
**Branch**: `main`

### Summary

Removed live admission and manual report workflow. Layout6/recovery3 snapshots retain automatic integrity; standalone verifier preserves layout5. Windows/Linux regressions and independent review passed. Main pushed; stopped production source updated, preflight/scene dry-run and existing layout5 verification passed, protected inputs unchanged.

### Main Changes

- Deleted admission CLI, runtime dependencies and report requirements; synchronized operational docs and specs.
- Kept automatic preflight/readiness and backup protections; archived historical layout5 logic in standalone verifier.

### Git Commits

| Hash | Message |
|------|---------|
| `77b9a26` | refactor: remove admission from normal instance operation |
| `cc6b716` | ops: record admission removal production delivery |

### Testing

- [OK] Windows core 141 distinct cases:137 passed/4 skipped; history initial47 and final9 passed with one initial platform skip.
- [OK] Linux affected400:398 passed/2 skipped; final history48:47 passed/1 skipped. Source hashes unchanged.
- [OK] Production read-only preflight and shared TCP scene dry-run passed; STOPPED; existing layout5 backup1192 files verified.

### Status

[OK] **Completed**


## Session 25: Replace resident Python lifecycle owner with direct JVM launcher
<!-- trellis-session: v=2 fp=199bc619c80ea366 -->

**Date**: 2026-11-30
**Task**: Replace resident Python lifecycle owner with direct JVM launcher
**Branch**: `main`

### Summary

Removed resident Python Owner, loopback IPC, instance_readiness.py, instance_inspect.py, and Windows JobObject process wrapper (-4216 net lines); switched to stateless serverctl preflight + OS Lease locks with Linux os.execv / Windows foreground console handoff and Python-free frpc.sh down tmux send-keys stop via Paseo design and review loops; synced backend specs.

### Git Commits

| Hash | Message |
|------|---------|
| `60bcf10` | refactor: replace resident lifecycle owner with direct JVM launcher |
| `9f6a384` | docs: sync backend lifecycle and scene teardown specs |

### Status

[OK] **Completed**


## Session 26: Remove paper_profile, adopt ceremony, and heavy backup layers
<!-- trellis-session: v=2 fp=7eea826d7d6b6753 -->

**Date**: 2026-11-30
**Task**: Remove paper_profile, adopt ceremony, and heavy backup layers
**Branch**: `main`

### Summary

Completed Child 2 and Parent simplification via Paseo design and review loops: deleted legacy_backup.py, backup_recovery.py, paper_profile.py, and tooling_provenance.py (-6973 net lines); eliminated PyYAML dependency and enabled system Python 3.11+ PATH fallback; removed adopt/identity.json ceremony; replaced layout6 provenance with thin native offline snapshots (data/, manifest.sha256, COMPLETE) and stdlib verify_backup.py; synced backend specs.

### Git Commits

| Hash | Message |
|------|---------|
| `77fb1f9` | refactor: drop paper_profile, adopt ceremony, and legacy backup layers |
| `bc2027a` | docs: sync backend specs for stdlib launcher and thin offline backup |

### Status

[OK] **Completed**


## Session 27: Complete GriefPrevention review and runtime validation
<!-- trellis-session: v=2 fp=91e2f6f3d6d2b018 -->

**Date**: 2026-12-06
**Task**: Complete GriefPrevention review and runtime validation
**Branch**: `feat/griefprevention-plugin`

### Summary

Closed the GriefPrevention follow-up review. Original task remains completed at .trellis/tasks/archive/2026-12/12-05-griefprevention-plugin (archived by f0b10c9); follow-up fixes and validation are in 9e9219e and docs/GRIEFPREVENTION-VALIDATION.md. No new task was created.

### Main Changes

- Protect case aliases of generated plugin state and allow the selected namespaced GP player commands.
- Update plugin/config specs and INSTANCE-SOP with bounded integration research, executable gameplay checks and recorded recovery evidence.

### Git Commits

| Hash | Message |
|------|---------|
| `6b3c643` | feat(plugins): integrate GriefPrevention claims plugin |
| `9e9219e` | fix(plugins): protect GP state and allow namespaced player commands |

### Testing

- [OK] 112 unit tests passed; staged whitespace check passed.
- [OK] Real generated Paper world and non-op protocol clients passed claim, trust/revocation, chest, PvP, TNT and separate operator checks with Grim enabled.
- [OK] Two config applies preserved 81 state files; Duplicacy revision smoke@1 restored 417 files with exact hashes, and restarted gameplay retained owner, trust and chest contents. Both test JVMs stopped gracefully.

### Status

[OK] **Completed**

### Next Steps

- Bedrock entry, chest item transfers and sustained combat remain outside the executed validation scope; exact local evidence and replay limits are documented in docs/GRIEFPREVENTION-VALIDATION.md.


## Session 28: Per-world per-instance enforcement, backup fixes, and offline restore
<!-- trellis-session: v=2 fp=6759cda854ef170c -->

**Date**: 2026-12-07
**Task**: Per-world per-instance enforcement, backup fixes, and offline restore
**Branch**: `feat/griefprevention-plugin`

### Summary

Completed external backup/restore review decision (per-world per-instance) and executed full Paseo Agent Profiles loop (Design Reviewer R1 PASS -> Implementer R1/R2 -> Code Reviewer R2 PASS). Retired --world CLI option, enforced single-world-per-instance in code, fixed 4 Duplicacy backup pipeline defects, added safe offline instance restore (serverctl.py restore with dual leases, staging hash/level.dat verification, and Windows/Linux state-only stash-and-swap), replaced stale layout6 restore SOP, synced 4 backend specs, and migrated local instances/main/trials to independent catalog v2 instance instances/trials with live backup/verify/restore drills passing.

### Git Commits

| Hash | Message |
|------|---------|
| `ae9e332` | feat(backup): enforce single-world instances and add offline restore |
| `c3a0227` | chore: satisfy ruff lint baseline across scripts and tests |
| `25a9f4d` | docs(backup): update restore SOP and sync backend specs |

### Status

[OK] **Completed**


## Session 29: Java 26.4 login: Grim PacketEvents state desync
<!-- trellis-session: v=2 fp=1038ea5ded31119d -->

**Date**: 2026-12-14
**Task**: Java 26.4 login: Grim PacketEvents state desync
**Branch**: `feat/griefprevention-plugin`

### Summary

Reproduced 26.3 login failures against original Grim (PE 2.14.1), passed no-Grim control and candidate b87e1eb (PE 2.15.1); confirmed with real 26.4 client; shipped Grim b87e1eb to production main/trials/mc263 and synced 26.2 baseline lock.

### Git Commits

| Hash | Message |
|------|---------|
| `480f677` | chore(runtime): pin Grim 2.3.75-b87e1eb for 26.2 and 26.3 |
| `0fa2ed8` | docs(task): record Java 26.4 login Grim/Via investigation |

### Status

[OK] **Completed**


## Session 30: Generalize legacy tick migration tooling
<!-- trellis-session: v=2 fp=702dd4c45f6be2e8 -->

**Date**: 2026-12-16
**Task**: Generalize legacy tick migration tooling
**Branch**: `feat/legacy-tick-tooling`

### Summary

Generalized the legacy block-tick migration CLI with explicit source/datapack inputs, added neutral safety tests, documented the Paper missing-priority failure mode and asset ownership boundary, and preserved external artifacts/production state.

### Main Changes

- Made migrate_legacy_block_ticks.py generic over explicit source ZIP, SHA-256, datapack path/name, output, and report.
- Added durable world-tick migration spec, operator SOP guidance, and historical verification clarification.
- Archived the completed implementation task after Paseo design/code review passed.

### Git Commits

| Hash | Message |
|------|---------|
| `97c3863` | feat(scripts): generalize legacy tick tooling |

### Testing

- [OK] python -m unittest tests.test_migrate_legacy_block_ticks -v (17 passed)
- [OK] ruff check scripts/migrate_legacy_block_ticks.py tests/test_migrate_legacy_block_ticks.py
- [OK] python ./.trellis/scripts/task.py validate .trellis/tasks/12-15-generalize-legacy-tick-tooling

### Status

[OK] **Completed**

### Next Steps

- Push feat/legacy-tick-tooling for review; production cutover remains separate.


## Session 31: Adopt trimmed CoreProtect blacklist
<!-- trellis-session: v=2 fp=cc039c117a548e57 -->

**Date**: 2026-12-22
**Task**: Adopt trimmed CoreProtect blacklist
**Branch**: `main`

### Summary

Vendored the trimmed CoreProtect blacklist into the Paper 26.2 baseline, pinned its manifest hash, added trim-policy regression coverage, documented operator application and upgrade review, and completed the Paseo design/implement/review loop.

### Main Changes

- Added trimmed blacklist with provenance and exact manifest SHA-256
- Added blacklist policy tests and operator runbook
- Recorded durable vendoring rules in plugin integration spec

### Git Commits

| Hash | Message |
|------|---------|
| `bb18463e9a43e6624be619a88337e41672b03898` | feat(plugins): vendor trimmed CoreProtect blacklist |

### Testing

- [OK] python -B -m unittest tests.test_coreprotect_blacklist tests.test_apply_config -v (54 tests OK)
- [OK] python -B .trellis/scripts/task.py validate .trellis/tasks/archive/2026-12/12-22-coreprotect-blacklist

### Status

[OK] **Completed**


## Session 32: Reconcile stale mirror preferences and uninitialized storage errors
<!-- trellis-session: v=2 fp=c1500868af545287 -->

**Date**: 2027-01-02
**Task**: Reconcile stale mirror preferences and uninitialized storage errors
**Branch**: `main`

### Summary

Added stale mirror_<i> preference reconciliation and explicit uninitialized-storage errors to Duplicacy backup; updated spec/SOP and added unit plus live tests.

### Git Commits

| Hash | Message |
|------|---------|
| `a2876e6` | fix(backup): reconcile stale mirrors and report uninitialized storage |

### Status

[OK] **Completed**
