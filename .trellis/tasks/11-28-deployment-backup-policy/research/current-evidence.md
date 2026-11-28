# Current implementation context — migration and shared backup policy

Baseline: main `6581d90`; static inspection only. This concise injection document
summarizes repository-evidence.md without its superseded design alternatives.
Read design.md/implement.md and review-resolutions.md for intended contracts.

## User decisions and supersession

- All deployments, including one server, migrate to catalog v2. No no-catalog
  operating branch or old environment-driven backup behavior is retained.
- Historical flat/layout2 verification belongs only in standalone legacy script.
  Core emits/verifies/retains layout3; it does not parse old contracts or delete
  old history. Same namespaces/OWNER identity can be reused.
- Windows tests remain paused. No production migration, native runtime launch,
  admission creation, save moves or Velocity work is authorized.
- Current live specs describe the baseline. Final task design supersedes only
  the identified runtime/configuration/snapshot contracts; synchronize specs
  after implementation, not by claiming unimplemented behavior now.

## Context and schema anchors

- `scripts/instance_context.py:355`: _legacy synthesizes context/settings/UUID/
  default Java; `:384` falls back there. Remove this operational fallback.
- `:379`: catalog loader currently schema1; shared _version at `:110` is also
  profile/admission validator. Do not globally widen it when introducing catalog2.
- `:421`, `:471`: settings currently supply every instance's backup targets.
  Replace with one top-level policy and immutable shared context projection.
- `:435`, `:451`: full protected paths/layout and source/settings separation.
  Preserve safety, canonical paths, aliases and no links/junctions.
- `:551`: validate_sources compares catalog/settings/bases. Include all policy
  fields, not merely targets, or retention/mirror/trigger drift can slip through.
- `scripts/host_settings.py:71`, `:86`, `:107`: optional backup accepted by shared
  decoder. Remove from current schema with migration diagnostics; pure render
  does not inspect backup disks or unrelated secrets.
- `scripts/instance_context.py:332`: explicit ID legacy/profile ./directory
  server root adapter can remain as a declared managed instance. Admission
  and profile versions do not change; root runtime stays pinned.

## Lifecycle and dispatch

- `scripts/instance_lifecycle.py:43`: options read environment; `:388` cold skip,
  `:208` cold interval; replace with captured policy and operation projection.
- `:141`, `:148`: prepare/revalidate reloads; compare owner policy/bases and
  existing context/provenance, including same-selection path before no-op.
- `:395`: preflight before switch; `:413` confirms exit; `:416` required snapshot;
  `:430` one original-generation recovery. Preserve these gates.
- `:230`: outgoing validate uses captured source bytes, not latest settings.
  Preserve them but recheck current catalog topology/protected paths before
  captured-path copy/prune; only safe policy-only drift can continue snapshot.
- `:451`: manual backup currently picks cached selection then captures fresh
  files. Use a fresh checked operation context under leases, binding comparison
  and source drift checks; do not mix stale mapping/profile with new settings.
- `scripts/serverctl.py:242`: owner IPC else direct copy; backup_instance.py:48
  wrappers always direct, `:19` root lease only. One dispatcher must route all
  owner-active calls to authenticated IPC before root lease. Uncertain evidence
  or failed live IPC refuses. Offline holds deployment then root lease through
  snapshot/prune; internal direct entry requires that capability.
- `scripts/instance_guard.py:115`: owned_deployment_child verifies process
  evidence only, not owner policy. It cannot substitute for dispatch/leases.
- `serverctl.py:216` loads full deployment before stop/status. Add narrow v2
  control reference only (schema, UUID, control_dir, timeouts), no backup/settings
  load. No old control compatibility: stop with prior release before upgrade.

## Raw writers and migration bootstrap

- `scripts/instance_guard.py:131`: offline_writer checks registered_context but
  allows unmarked roots with context=None. apply_config.py:334 and
  install_runtime.py:129 use this without loading catalog, so merely removing
  _legacy does not close the bypass. Resolve unmarked roots to exactly one v2
  declaration; reject unknown/nested. Registered paths use original catalog.
- for_start=False loads declaration without installed runtime/admission, enabling
  offline prepare/adopt/install/apply. Read-only artifact check/dry-run remains
  generic and must not create implicit runtime or write locks/files.
- `instance_guard.py:85`, `:92`, `:100`: adopt uses both leases/proven exit and
  exact implicit-root marker rebind. Retain only this bounded migration, not
  old runtime context. After adopting, rollback to prior no-catalog execution
  cannot blindly restore/delete markers: use prior explicit v1 root adapter or
  separately reviewed identity migration.
- Startup requires admission, and `instance_backup.py:193` needs admission bytes
  for current snapshot capture. Migration does not supply those. Take backup
  with previous release before cutover; pending native acceptance stays pending.

## Snapshot and standalone history

- `scripts/instance_backup.py:134`, `:188`, `:221`: provenance projection/capture/
  request. New selected catalog bytes record explicit policy/resolved bases,
  from immutable context; options match by operation (cold vs forced-zero).
- `:417`, `:425`, `:451`, `:469`: current verifier requires exact layout2 envelope,
  manifest/coverage/source allowlist. Core moves to layout3 only. Historical
  verifier logic moves into the standalone standard-library script, not imports.
- `:536`, `:554`: retention inventories verified timestamp children. Inspect
  version conservatively; leave previous/unknown untouched without old shape/
  hash decoding, count/prune only verified3. No old freshness credit. Never
  prune a forged/invalid3 child; retain COMPLETE-last and ownership locks.
- `:231`, `:236`, `:241`, `:527`: OWNER namespace/locks/cleanup safety persists.
  Old namespaces may contain both formats; total count can exceed keep.
- Flat copier `scripts/instance_legacy_backup.py:52`: MANIFEST.txt header
  `# Paper backup <UTC timestamp> (files excluding MANIFEST.txt/COMPLETE)` followed
  by SHA256 plus two spaces plus `./<relative path>`. Existing documented restore
  recipe: `docs/ASP-SOP.md:140`. Old flat format has no deployment identity.
- `scripts/backup_settings.py:19`, `:42`: common path/tree helpers still used by
  current core; move to neutral module. Old targets function `:67`, destination
  CLI `:104`, flat snapshot helper and backup_cleanup.ps1 mutation interface
  retire. Historical parser lives only in legacy_backup.py.
- Both current and historical verification must use pure archived evidence;
  no current catalog/disks/credentials needed. For path representation accept
  supported absolute Windows/POSIX syntax independent of verifying host; reject
  traversal, unsafe filesystem entries and forged manifests.

## Remaining consumers and harness

- apply/install, select_resource_pack.py:227, serve_packs.py:31, check_scene.py:42
  and wrappers/scenes must all follow current declared context. Scene stop must
  retain authenticated failure semantics and sidecar behavior.
- tests/native_instance_acceptance.py:209 uses full source load, so source AND
  candidate now need v2 before scratch writes; no old inventory helper.
  Preserve all source backup bases in isolation inventory (`:90`).
- Candidate capture `:254`, prepare `:277`, snapshot validate `:310`, per-target
  reload `:333`: share immutable policy while separating actual safety checks
  from adopting fresh policy into outgoing copy. Topology/isolation drift refuses.
- Candidate snapshot `:325` currently has no retention/freshness and aborts first
  destination failure. Add mirror success contract only; always fresh/no prune.
  Label keep/cold settings as unapplied; production fixtures validate them.
  Preserve candidate envelope/control binding, held leases and no admission.

## Test and documentation impact

Shared catalog fixture: tests/test_instance_context.py:37. Migrate operational
fixtures to v2/instance settings; keep historical fixtures in standalone tests
and core non-deletion boundaries. Main suites: instance context/backup/switch/
lifecycle/guard/entrypoints/background/native acceptance; host settings; raw
apply/install/resource pack; shell/CMD/debug and scene suites.

Examples/docs: instances.example.json, minecraft-server.example.json,
settings/README.md, profiles/README.md, docs/INSTANCE-SOP.md and
docs/SINGLE-WORLD-SOP.md. ASP-SOP is historical; label rather than rewrite as
new operating contract. No new Python dependency is needed (3.11+).
