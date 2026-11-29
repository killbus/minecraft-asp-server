# Deployment backup policy and history

## 1. Scope / Trigger

Applies to catalog decoding, lifecycle backup effects, manual entrypoints, raw
writers, current snapshot inventory and the standalone historical verifier.
`instance-lifecycle.md` defines process ownership. `single-world-start.md`
defines native save/pack selection. This replaces per-settings backup policy
and implicit no-catalog operation. Windows/runtime admission remains pending.

## 2. Signatures

```text
python -B scripts/serverctl.py backup INSTANCE
scripts/backup.sh [SERVER_DIR] [--instance ID]
scripts/backup.cmd [SERVER_DIR] [--instance ID]
python -B scripts/legacy_backup.py SNAPSHOT [--json]
    [--deployment-id UUID] [--instance-id ID]

decode_backup_policy(document) -> frozen BackupPolicy
policy_document(policy) -> dict
policy_fingerprint(policy, bases) -> str
snapshot_options(policy, operation) -> dict
validate_recorded_bases(values, policy) -> tuple[str, ...]
load_control_reference(root, catalog_path=None) -> ControlReference
validate_policy_binding(previous, current)
validate_snapshot_layout(context)
dispatch_backup(context) -> dict
perform_offline_backup(context, root_lease, deployment_lease, *, owned=None)
snapshot_request(context, provenance, *, operation="manual", source_check=None)
create_snapshot(request, *, required=None, min_interval=None, keep=None, require_all=None)
verify_snapshot(snapshot, *, deployment_id=None, instance_id=None, require_complete=True)
```

Raw directory and instance ID are mutually exclusive. Internal manual copying
requires both actually held canonical Lease objects; environment flags confer
no ownership. Legacy CLI exits 0 for verified history, 1 for verification refusal
and 2 for bad arguments. It uses only the standard library and never imports core.

## 3. Contracts

Catalog2 requires the complete top-level backup member shown here:

```json
{
  "backup": {
    "targets": ["backups"],
    "keep": 5,
    "require_all": false,
    "cold_start": {"enabled": true, "min_interval_minutes": 60}
  }
}
```

All fields and exact nested keys are mandatory. Keep is integer >=1, interval
integer >=0; booleans are not integers. Targets are nonempty ordered literal
paths without controls, environment/template references or duplicate aliases.
Resolve relative targets from repository root once, check lexical ancestors
before normalization, and reject overlap/nesting with all instance, profile,
settings, generated/control and protected source paths. Shared path/tree safety
lives in `safe_paths.py`. Links, junctions, hardlinks and special files cannot
become snapshot payloads. Do not probe archived paths on the current host.

One frozen policy belongs to the deployment and is shared by selected contexts.
Each base derives `<base>/<instance_id>`; OWNER.json binds UUID and instance ID
without policy/schema migration. First base is primary. Mirrors are independently
attempted: failed primary fails the operation; optional mirror failures warn;
require_all=true makes any mirror failure fatal. Cold start observes enabled/
interval and keeps copy-failure warning/continue. Unsafe policy/path errors fail
preflight. Switch/manual use interval zero; switch requires a new successful
outgoing snapshot. Stop does not back up.

Nonempty KEEP, BACKUP_REQUIRE_ALL, BACKUP_MIN_INTERVAL, ASP_SKIP_BACKUP,
ALLOW_ONLINE, SETTINGS_DIR, BACKUP_ROOT and BACKUP_TARGETS refuse mutations at
client and owner boundaries, including `0`. Instance settings permit schema1,
values and optional resource_packs only; any backup member refuses.

Owner policy/bases are fixed until stop/edit/start. New switch/manual preflight,
same-selection, revalidation and recovery compare against that binding. After
safe policy-only edits, an outgoing captured generation may still snapshot using
its old policy and bytes. catalog_layout freezes the entire non-backup catalog,
so other-instance/control/profile changes cannot redirect protection. Copy,
publication, prune and own-partial cleanup recheck current topology and captured
base safety. Unsafe/uncertain cleanup leaves the partial intact.

All manual gateways use one dispatcher. A live owner gets authenticated IPC
before any target root lease; contradictory/incomplete evidence or failed IPC
refuses without offline fallback. Offline dispatch holds deployment then root
leases through copy/prune, excluding a racing start. Under these leases manual
backup selects one fresh context, checks declaration/registration/policy binding,
captures current sources, and rechecks bytes before publication. Generation
snapshots instead preserve launch-captured bytes.

Core creates/verifies layout3 only, under `<base>/<instance_id>/<timestamp>`:
snapshot.json, data/, provenance/, manifest.sha256 and completion-last COMPLETE.
Hashed selected catalog provenance is schema2 with identity, declaration, entry,
actual policy and resolved bases. Request options/operation/policy/provenance
must agree. Verification enforces exact envelope, hashes, safe native payload,
identities, timestamp binding and empty COMPLETE. Archived Windows/POSIX paths
are validated as pure syntax independent of current OS/catalog/mounted media.
Source settings keep unresolved secrets; native rendered data may be sensitive.
Entry-generation migration does not change layout3. Old valid layout3 containing
retired entry settings verifies as captured evidence; never pass archived settings
through the current settings decoder. New capture/startup still enforce current
source/admission rules. Template/lock upgrades invalidate admission, so stop and
back up with prior valid sources before upgrading; apply does not renew admission.
Private permissions must succeed before publication.

Operational profiles are ignored deployment-local inputs. Provenance captures
their exact descriptor/admission/locks/templates and selected settings bytes
without requiring Git tracking. Admission evidence reports are referenced only;
their bytes are not captured, and current admission validation does not bind
report content hashes. The selected catalog mapping also omits deployment
control/default/timeouts and other instances; implementation metadata is a
revision, not a checkout copy. Operators separately retain those reports, the
complete catalog, implementation and environment secret sources for recovery.
Runtime JARs are reinstallable exclusions. Before admission, current backup
refuses; a verified external offline copy is required for preparation rollback.

Inventory counts/freshness/prunes only verified owned complete layout3. Flat,
layout2, unknown and foreign histories stay untouched, grant no freshness credit,
and may make total history exceed keep. Corrupt owned current evidence refuses;
core imports no historical parser. Removed targets are never cleaned. Only a
partial created by the current operation is eligible for safe cleanup.

The standalone legacy tool verifies one explicit historical flat MANIFEST.txt
or layout2 snapshot using historical envelope/hash/identity rules. It rejects
layout3, links/junctions/hardlinks/special files and unsafe paths. It never writes,
creates locks, restores, migrates, prunes or scans target lists. Historical metadata
need not satisfy new policy/admission rules.

load_control_reference accepts only duplicate-free valid catalog2 JSON and valid
UUID/control/timeouts. It intentionally ignores broken policy/settings/media and
retired env for status/stop. Missing/v1 is unsupported: stop/backup using the prior
release before upgrading. Migration preserves data and identities/namespaces,
reconciles policy, removes old settings backup/env and uses bounded offline
adoption for exact implicit-root identity. It creates no admission. Rollback after
adoption must account for identity; never delete markers to regain implicit startup.

Candidate/source both require v2 before scratch effects. Candidate uses shared
policy decoding/freezing/mirror results but separate evidence, always fresh copies
(even cold disabled), and no pruning. Label keep/cold as declared but unapplied.
Captured old destinations must remain isolated from current source/candidate
topology. Candidate catalog provenance includes entry, alongside its policy and
selected instance. Candidate status/stop keeps its private immutable binding.

## 4. Validation & Error Matrix

| Input/event | Result |
| --- | --- |
| Missing/v1 catalog | Migration refusal before operational effects |
| Missing/unknown/duplicate policy keys or wrong native types | Refuse |
| Settings backup or retired nonempty env | Migration refusal |
| Safe policy edit under live owner | New mutations refuse until restart; outgoing copy retains captured policy |
| Topology/protected path drift during copy/cleanup | Refuse effect; retain uncertain partial |
| Manual B backup while A runs | Owner coordinates stopped B under deployment lease |
| Failed IPC, live orphan or conflicting evidence | Refuse, no direct-copy fallback |
| Offline copy racing start | Deployment lease excludes start through prune |
| Broken policy/settings with valid v2 control fields | Authenticated status/stop remain usable |
| Old/unknown/foreign snapshot | Preserve, no keep/freshness credit |
| Corrupt owned current snapshot | Refuse current inventory/pruning |
| Unavailable archived destination disk | Pure evidence verification still works |
| Legacy tool receives layout3 | Refuse unsupported format |

## 5. Good / Base / Bad Cases

- Base: one declared legacy root, one base, five verified current copies.
- Good: mutually exclusive instances share bases with separate namespaces.
- Good: historical flat/layout2 remain alongside five retained layout3 copies.
- Bad: settings backup overrides catalog, or KEEP=0 bypasses policy.
- Bad: failed IPC triggers uncoordinated raw copying.
- Bad: metadata records edited settings but provenance uses stale bytes.
- Bad: valid policy edit permits old backup paths inside a newly declared instance.

## 6. Tests Required

- test_deployment_backup_policy: strict schema/env, frozen sharing, real Services
  drift/same-selection, narrow CLI control, live/offline dispatch, lease order,
  coherent source capture and exact adoption.
- test_instance_backup: layout3 envelope/options/provenance, cross-host paths,
  corruption, mirrors, mixed inventory/freshness/retention and safe cleanup.
- Context/guard/apply/install/pack: required v2, exact raw declaration, preparation
  before admission, no unmarked/nested escape.
- test_legacy_backup: valid flat/layout2, exact coverage, corruption/unsafe trees,
  no writes/locks and no core dependency.
- Lifecycle/switch/background: helper ownership/IPC, recovery/frozen policy;
  candidate: fresh/no-prune, mirrors, isolation and truthful labels.
- Disposable Linux checks only while Windows tests remain paused. Helpers do not
  establish native Java/Bedrock gameplay or admission.

## 7. Wrong vs Correct

Wrong: catch failed live IPC and copy the server directly.
Correct: refuse uncertainty; offline dispatch needs both canonical leases and
live dispatch needs authenticated owner/generation/deployment.

Wrong: delete all but keep directories in a base.
Correct: prune only verified owned layout3 under the instance namespace; preserve
historical/unknown/foreign evidence and removed targets.

Wrong: import legacy verification into core as a format fallback.
Correct: operator invokes the standalone read-only script on an explicit path.
