# Deployment backup policy and migration design

Status: design re-review PASS and user implementation approval received. The
implementation and executable specs now follow this design; independent code
review and Linux verification pass. Windows/native acceptance remains pending.
See research/design-review.md, research/implementation-review.md and
research/verification.md.

## 1. One deployment model

Every deployment, including one server, declares `settings/instances.json`.
Deployment owns backup destinations/policy, instances own data/settings, and
lifecycle owns snapshot triggers. No implicit no-catalog operation, per-instance
backup override, named policy framework, extra config file/service or new JVM.

This supersedes the initial draft's compatibility proposal. The user explicitly
requested migration instead of no-catalog compatibility, then requested one
standalone legacy script for historical backup support outside core.

## 2. Catalog v2 and instance settings

Require catalog `schema_version: 2`. Retain existing fields and add one required
top-level `backup` object:

```json
{
  "targets": ["backups", "E:/MinecraftBackups"],
  "keep": 5,
  "require_all": false,
  "cold_start": {
    "enabled": true,
    "min_interval_minutes": 60
  }
}
```

This is a policy fragment; host paths are examples, with POSIX paths in Linux
instructions. All five leaf fields are required. Targets are an ordered,
nonempty array of nonblank literal paths: first primary, others mirrors. Keep
is integer >=1; interval integer >=0 (0 disables freshness skipping). Boolean
fields require JSON booleans; booleans are not integers. Reject duplicate/
unknown keys, templates, environment references and control characters.
Profile/admission schema stays independently version 1.

Resolve bases once against the repository with existing canonical-path, Windows
alias and no-link/junction checks. Reject duplicate/nested bases and overlap
with any data/settings/source/control/generated-output path. Namespace remains
`<base>/<instance_id>` with unchanged deployment UUID/instance ID in OWNER.json.
Never automatically move or adopt an occupied foreign namespace.

Current host settings retain schema 1, `values` and optional `resource_packs`.
Remove optional `backup` from that contract everywhere; even equal values refuse
with migration guidance. The catalog-version migration documents this coordinated
change. Archived settings bytes are not loaded by the current settings decoder.

Update `instances.example.json` to v2. Keep `minecraft-server.example.json` as
instance-settings template without backup; no duplicate template is needed.
The catalog explicitly selects each separate settings file; its filename does
not make it a global/default source. Examples never create actual host settings.

## 3. Shared immutable policy and environment

Use one frozen BackupPolicy value with a pure strict decoder and canonical
serialization. Resolve paths in context, project the same immutable policy to
deployment/instances, retain derived backup_bases/namespaces for consumers.
Fingerprint canonical declared policy plus ordered resolved bases; direct
comparison remains authoritative. All core copy options derive from this value.

Reject nonempty KEEP, BACKUP_REQUIRE_ALL, BACKUP_MIN_INTERVAL, ASP_SKIP_BACKUP,
ALLOW_ONLINE, SETTINGS_DIR, BACKUP_ROOT and BACKUP_TARGETS, including `0`, at
mutation clients and owner effect boundaries. Explain replacement fields or
unsupported overrides. Empty variables are inert. Status/stop ignore these
variables. No legacy environment-driven copier remains. List reports declared
policy/bases; status reports the owner's effective fingerprint. Neither resolves
unrelated credentials.

## 4. Owner lifetime and manual dispatch

Freeze policy/bases at owner creation. Prepare, revalidation and manual mutation
compare fresh policy/bases to the captured values. Drift refuses before
announcement, stop, copy or pruning, including same-selection switch. Extend
validate_sources to compare policy alongside identity/settings/protected paths.
Apply policy changes by normal stop, proven owner/child exit, edit, new start.
Removed destinations are untouched; reduced keep applies after a successful
new snapshot. No hot reload.

One dispatcher serves serverctl, Bash/CMD/debug wrappers and raw-root backup.
Resolve registration through the originating catalog, including another checkout;
reject nested/undeclared roots. Dispatch before acquiring the target root lease:

1. A verified live owner receives authenticated IPC and runs backup under its
   serialized mutation handler/frozen policy. Stopped B may be backed up while
   owned A runs. Failed live IPC or inconclusive/inconsistent ownership evidence
   refuses; never silently fall back to a direct copy.
2. Offline backup acquires deployment lease then selected root lease, proves
   previous owner/child exit, checks registration and reloads context. Hold both
   through copy/prune, preventing an owner-start race. Busy deployment lease
   without usable owner IPC refuses. Preserve deployment-before-root ordering.
3. Internal direct copy requires the held offline capability; it is not an
   unrestricted alternate entrypoint.

Manual copy selects one fresh operation context under the leases. Check its
deployment/control/instance/root/declaration binding against the reserved
selection and owner, plus the frozen policy. Refuse declaration/binding drift
with restart guidance. Consistent settings edits for stopped B may be observed:
validate bundle/settings, capture from that selection, recheck source identity/
content around capture before snapshot publication. Do not mix cached profile/
declaration with fresh settings. This differs from running-generation capture.

## 5. Triggers and failure behavior

| Operation | Contract |
| --- | --- |
| Initial start | Validate policy/paths even with cold backup disabled. If enabled, try offline snapshot with cold interval. Existing copy/I/O warning-and-continue remains; schema/drift/unsafe-path preflight errors refuse. |
| Switch A to B | Preflight B and A snapshot before interrupting A. Confirm A exit, then required A snapshot with interval 0. Primary/required-mirror failure leaves BACKUP_FAILED and never starts B. |
| Manual backup | Selected instance stopped; always interval 0 via shared dispatch/coherent fresh capture. |
| Stop | Graceful save/exit, no snapshot or backup-policy validation. |

Primary failure fails. Optional mirror copy failure warns if require_all=false;
true requires all. Successful destinations apply keep in their own namespaces.
Cold disable/interval never suppresses switch/manual. Project options by
operation kind: cold uses enabled/interval; switch/manual force interval 0;
keep/mirror requirements always equal captured policy. No strategy framework.

A policy-only edit after preflight does not change outgoing A's captured paths,
policy or source bytes. Before copy/pruning, recheck actual path/namespace safety
and current catalog identity/topology/protected paths against captured layout;
other catalog/layout drift or an unreadable/invalid current declaration refuses.
In particular, an old backup base cannot become a newly declared data/settings/
control path and still be copied into or pruned. A safe policy-only edit may
finish the captured outgoing copy, then revalidation before B or one permitted
recovery detects drift and refuses mixed inputs. No automatic file rollback,
repeated recovery, force kill or new timer.

## 6. Stop/status and missing catalog

Core load_deployment requires v2. Absent/v1/invalid catalog gives migration error,
never implicit defaults. Start/list/switch/backup/adopt/scenes/serving all use v2.

For v2 status/stop, a narrow read-only control-reference loader validates schema,
deployment UUID, control_dir and timeouts from duplicate-free valid JSON. Do
not load backup/settings/profile/admission or inspect backup disks. Preserve
existing authenticated loopback IPC and creation-identity checks; no permissive
mutation context, control search or bypass flag.

This handles invalid policy, old per-settings backup and backup-path errors with
intact control coordinates. Malformed JSON or corrupt/moved control coordinates
remain outside the guarantee; use existing foreground signals/process recovery.
Never turn invalid evidence into STOPPED. New stop/status also refuse missing/v1
catalogs: stop with the previous release BEFORE replacing code/configuration.
Never upgrade under a live owner. No old control loader remains in core.

## 7. Current snapshots and standalone history tool

Emit layout_version=3 with the current envelope structure, private permissions,
data scope, namespace locks, manifest and COMPLETE-last. Hashed selected
provenance/catalog.json contains catalog schema 2, existing selected identity/
declaration/entry, canonical backup and ordered canonical absolute
backup_resolved_targets base paths. Capture from immutable context. Assert
request/options correspondence before writes, accounting for operation-specific
interval above. Evidence records the policy; it does not claim cold settings
were applied to a mandatory snapshot. Do not copy full catalogs, other-instance
settings or control tokens. Recorded paths never authorize restore/deletion.
Verify archived policy and resolved-path representations with pure checks that
understand supported Windows/POSIX absolute syntax regardless of the verifying
host. Never reload the current catalog, resolve archived destinations on this
host or require recorded disks to exist merely to verify layout3 evidence.

Core verifier/freshness/retention support only layout 3. Conservatively identify
current-version candidates, fully verify them, then count/prune only those.
Old flat/layout-2, unknown and foreign histories are not adopted, counted for
freshness/keep or deleted. Do not decode old contracts merely to skip them.
Unidentifiable metadata is untouched; recognized invalid layout3 fails
verification instead of becoming a deletion candidate. Unsafe/unreadable path
inspection fails closed. Creation-owned partial-output cleanup keeps its narrow
safety checks. Total history can exceed keep because older formats are excluded.
OWNER.json identity is unchanged, allowing valid existing namespaces to be reused.

Deliver self-contained standard-library `scripts/legacy_backup.py`: read-only
verification/reporting of old flat MANIFEST.txt and prior layout-2 snapshots.
Accept explicit snapshot path; recognize only these two formats. Nonzero for
unsupported/corrupt/incomplete evidence. Layout2 retains exact file-set/manifest,
hash/completion/identity checks. Flat verifies its documented manifest/data/
settings format and reports absent deployment identity/retention provenance.
Refuse traversal, links/junctions, hardlinks and special files. Do not inspect
archived destination paths or resolve archived credentials. No writes, locks,
copying, pruning or automatic restore. Manual restore docs remain separate;
restored servers require v2 before operation.

Core never calls/imports this script. Remove runtime legacy copier and obsolete
destination/cleanup entrypoints. Move shared current path/tree primitives to a
neutral module; do not leave a legacy-named hidden core dependency. Historical
parsing stays in the standalone script with separate fixtures.

## 8. Explicit offline migration

No automatic host writes or history conversion. SOP covers two source cases:

1. With previous release, stop/prove exit, take its normal offline backup and
   save code/configuration references. Do this before replacement. Already
   stopped servers need no new launch. Historical verifier can check the result;
   do not promise current backup without admission.
2. No-catalog source: declare v2 selecting existing root adapter (ID `legacy`,
   profile `.`, directory `server`) and settings path. This ID is explicit, not
   fallback. Supply stable UUID, Java/entry/timeouts and backup. Catalog-v1 source:
   retain UUID, IDs, paths and control directory, replace policy/config schema.
3. Reconcile old targets and effective environment across every instance. Choose
   one ordered list/keep/mirror/cold policy; remove settings backup sections and
   retired shell/service variables.
4. Adopt explicit root offline if needed. Preserve the existing tightly checked
   exact old implicit-root marker rebind under both leases with proven exit;
   foreign/mismatched identities refuse. This is registration migration only.
5. Reuse data/native saves/profile pins/valid owned namespaces. Flat snapshots
   stay `<base>/<timestamp>`; new snapshots use `<base>/<instance_id>/<timestamp>`.
   Never move/rewrite/prune history. Ownership conflicts need explicit repair.
6. List/config checks and offline preparation/adoption do not require admission.
   Actual startup/current backup keep existing admission/source requirements.
   Pending native acceptance remains a blocker; migration grants no admission
   and creates no fallback launch.

Unmarked new/migrated roots may be prepared by selecting exactly one v2
declaration with for_start=False; context does not require installed runtime.
Raw install/apply/pack mutation must resolve that context, check supplied paths
and use the canonical root lease. Registered roots use their originating
catalog. Undeclared/nested roots refuse; no context=None writer. Pure artifact
check/dry-run may stay catalog-independent and must write nothing.

Rollback: stop, then restore saved code/configuration together. Existing
catalog-v1 markers exclude schema/policy and may remain. If a formerly implicit
root has already been adopted, never blindly restore/delete control tree or
marker to resume implicit execution. Use the prior release's explicit v1 root
adapter with adopted identity/admission, or separately review an offline identity
migration. No automatic marker rollback/save downgrade. Old core cannot verify/
prune layout3, and new history remains preserved.

## 9. Consumers and candidate harness

Trace lifecycle/gateway/registration/writers, scenes and pack selection/serving.
Wrappers retain selection syntax but require v2; update help/errors. Settings
decoder checks syntax without probing backup disks or unrelated credentials.

Candidate source AND candidate deployments require v2 before scratch writes;
otherwise give migration guidance. Full source inventory includes all backup
bases. No v1/implicit inventory adapter. Share policy decoder/frozen bases/drift
comparison; retain candidate envelope/CANDIDATE-OWNER and held root/namespace
leases, never admission or production evidence.

Keep candidate copies always fresh, with no new pruning. Enforce primary/
optional/required mirror outcomes. Explicitly label keep and cold enable/interval
as declared production policy NOT applied by this harness: it always performs
fresh test copies including its cold observation. Production fixtures validate
those semantics. Separate scratch/source/path/namespace safety rechecks from
fresh candidate-policy loading: captured outgoing copy never adopts new paths
or fails solely because a valid candidate policy changed. Current source and
candidate topology/protected paths must remain compatible with captured layout;
unsafe paths, layout drift or source isolation violations refuse before copy/
pruning. Keep existing immutable candidate control binding for stop/status.

## 10. Risks and deferred validation

Intentional config/format migration, raw-writer tightening and history retention
need focused tests and clear errors. This checkout has no real catalog/settings;
implementation must not fabricate them. Root profile native admission remains
pending: configuration migration alone does not make it launchable.

Linux checks use disposable helpers. Windows tests remain paused. Native client/
HAProxy/admission and Velocity remain deferred. Design review is not runtime
acceptance or authorization to change actual settings/data/history.
