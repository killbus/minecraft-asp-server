# Implementation plan (not activated)

Start only after subsequent explicit approval of the final reviewed design.
Baseline is `feat/single-world-start`; preserve live data and the frozen outer
checkout. This is one integrated deliverable, executed in ordered increments.

## 1. Prove ownership before building switching

- [ ] Use disposable non-Java helpers to prove owned stdin, process identity,
  concurrent owners, BOTH POSIX inherited leases and Windows atomic Job
  association. Inject failure at intent/create/publish/resume boundaries and
  asynchronous termination, not just healthy-child steady state.
- [ ] Prove a controller exit cannot permit a new managed game child while
  the old child exists. Record OS versions and observations.
- [ ] Return to design review if the primitives cannot meet the contract;
  do not weaken it to pidfile checks or start live servers for this spike.

## 2. Resolve one instance context

- [ ] Add strict catalog/profile decoding and immutable resolved context.
  Reuse JSON duplicate detection, host-settings and path safety primitives.
- [ ] Support implicit legacy and explicit catalog modes, clear defaults,
  non-overlap, no links/junctions, no invalid-document fallback.
- [ ] Add examples and ignored runtime/control roots. Ship only verified
  baseline pins; additional versions need separate exact compatibility checks.
- [ ] Implement the exact root-profile/adoption marker and legacy/catalog/save
  matrix. Admission records require native evidence and descriptor/lock digests.
- [ ] Refuse automatic switch without explicit catalog adoption, before side
  effects; retain implicit legacy manual stop/select/start and flat snapshots.
- [ ] Pin the safe YAML dependency; one semantic reader rejects duplicate keys,
  aliases, custom tags, bad types and unsupported Geyser capabilities.
- [ ] Parameterize packs and backup settings; preserve existing parsing,
  resource policy and secret resolution boundaries.
- [ ] Add offline leases to install/apply for registered roots, including raw
  path aliases. Never install/render implicitly during startup/switching.

## 3. Lifecycle, snapshots and recovery

- [ ] Add `serverctl.py` and minimal ownership/state modules, local authenticated
  IPC, mutation serialization and atomic observed state.
- [ ] Implement list/status/run/start/stop, then the switch state machine.
- [ ] Implement fresh outgoing snapshots, independent namespaces/retention
  and selected settings/runtime/template provenance.
- [ ] Reserve A+B before interruption, freeze generation source inputs before
  launch, and verify them for recovery. Add snapshot envelope v2, namespace
  ownership, historical-layout preservation and raw-path lease enforcement.
- [ ] Implement admitted Paper/Geyser local readiness; no stale log or
  port-open shortcut. Test stop/snapshot/start failures before recovery.
- [ ] Implement one recovery attempt only after confirmed target exit.

## 4. Entry adapters and documentation

- [ ] Make shell/CMD launchers delegate to run, retaining world selection,
  child exit behavior and Windows pause; add explicit instance selection.
- [ ] Preserve console bridging; serialize/refuse input during transitions and
  route normal terminal shutdown through graceful stop.
- [ ] Update both scenes' preflight/forwarding/teardown. Preserve sidecars
  during switch, server-less operation, quoting and deferred composition.
- [ ] Update backup/debug wrappers with selected context and safe namespace
  cleanup; remove no existing host data or historical snapshot automatically.
- [ ] Cover every entrypoint in design section 7: pack wrappers, raw-path
  writers/backups, registered-root markers, managed override refusal and shared
  asset directory separation.
- [ ] Document legacy adoption, preparing an instance, datapacks/packs,
  cold-start vs switch backup gates, failure recovery and offline restore.

## 5. Verification

Proposed test modules (not implemented in the design delivery):

| Suite | Required proof | Acceptance |
| --- | --- | --- |
| `test_instance_context` | schemas, duplicates, unknown keys, paths/aliases, argv, legacy/default selection, per-profile settings and unrelated secrets | AC2, AC7 |
| `test_instance_lifecycle` | real helper processes, concurrency, lifetime leases, controller crash, PID reuse, foreign processes, IPC/retry/status | AC1, AC4 |
| `test_instance_switch` | ordered transitions, same-selection no-op, same-instance save switch, failed stop/backup/target/recovery, no overlap | AC3, AC4 |
| `test_instance_backup` | same save name in isolated roots, freshness despite skip vars, namespace pruning, provenance and protected roots, mirrors | AC5, AC6 |
| `test_instance_entrypoints` | actual shell/CMD args and exit codes, scene ownership/down, stable sidecars, isolated pack output/no stale projection | AC3, AC5, AC7 |

Run process tests on Windows and Linux. Mocked PIDs cannot prove crash/handle
semantics. Use scratch helpers/listeners, not the user's runtime. Regression:

```text
python -B -m unittest discover -s tests -p "test_*.py"
python -B tests/smoke_frpc_shared_tcp_tls.py
git diff --check
```

HAProxy smoke requires native dependencies; report skips honestly. Iterate with
focused suites, then run the full relevant gate once. Native acceptance uses
prepared complete-save copies and exact runtime pins. Verify Paper/Geyser
readiness, actual Java/Bedrock login, UUID/inventory/statistics, pack, real IP,
disconnect/reconnect, return to the old instance and sidecar lifetime.
Baseline first; each exact 26.3/1.21.x build needs separate admission evidence.
No performance research or Velocity runtime acceptance in this task.

## 6. Risk, rollout and rollback

Risk owners: launchers (process/exit behavior), scenes (pane ownership and
shutdown), backup utilities (pruning/containment), host settings and pack
selector (wrong instance input), and install/apply (offline write exclusion).
Keep shared decoders/context authoritative; avoid independent selection logic.

Before rollout, stop the externally managed old server and verify exit, take
a verified offline snapshot, then explicitly register its existing directory.
Catalog adoption does not migrate data or apply configuration. Keep historical
snapshots and original pin/template provenance.

For orchestration rollback, stop managed processes and prove exit, then use
the prior revision with its original compatible instance. Do not run old
engines on saves upgraded by newer ones. Updating a profile never implies
data downgrade or automatic snapshot restore.

Update live backend specs only after implementation verification: supersede
the no-catalog clause, describe lifecycle/backup/scene changes and retain other
guarantees. Dispatch `trellis-check` with curated context before commit. Use
finish-work only after implementation acceptance; do not archive this planning
task as though runtime tests had passed.
