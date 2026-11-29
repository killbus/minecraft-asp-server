# Deployment backup policy and history

## 1. Scope / Trigger

Applies to catalog decoding, lifecycle backup effects, manual entrypoints, raw
writers, current snapshot inventory and the standalone historical verifier.
`instance-lifecycle.md` defines process ownership. `single-world-start.md`
defines native save/pack selection. This replaces per-settings backup policy
and implicit no-catalog operation. Windows helper tests are authorized; native
gameplay acceptance remains separate from automatic startup checks.

## 2. Signatures

```text
python -B scripts/serverctl.py backup INSTANCE
scripts/backup.sh [SERVER_DIR] [--instance ID]
scripts/backup.cmd [SERVER_DIR] [--instance ID]
python -B scripts/legacy_backup.py SNAPSHOT [--json]
    [--deployment-id UUID] [--instance-id ID]
python -B scripts/verify_backup.py SNAPSHOT [--json]

decode_backup_policy(document) -> frozen BackupPolicy
policy_document(policy) -> dict
policy_fingerprint(policy, bases) -> str
snapshot_options(policy, operation) -> dict
validate_recorded_bases(values, policy) -> tuple[str, ...]
load_control_reference(root, catalog_path=None) -> ControlReference
validate_policy_binding(previous, current)
validate_snapshot_layout(context)
dispatch_backup(context) -> dict
perform_offline_backup(context, root_lease, deployment_lease, *, owned=None, tooling=None)
capture_context_provenance(context, *, generation, argv, implementation_revision=None, tooling=None)
capture_tooling(repository) -> Tooling
inventory_tooling(repository) -> (files, requirements_bytes)
validate_tooling(document) -> Tooling
validate_tooling_current(repository, tooling) -> Tooling
validate_provenance(files, implementation_revision) -> sanitized summary
snapshot_request(context, provenance, *, operation="manual", source_check=None)
create_snapshot(request, *, required=None, min_interval=None, keep=None, require_all=None)
verify_snapshot(snapshot, *, deployment_id=None, instance_id=None, require_complete=True)
```

Raw directory and instance ID are mutually exclusive. Internal manual copying
requires both actually held canonical Lease objects; environment flags confer
no ownership. Both verification CLIs exit 0 for verified evidence, 1 for refusal
and 2 for bad arguments. Legacy uses only the standard library and never imports
core. Current verification is read-only and reports selected-instance integrity,
not external dependency availability or permission to start a recovered instance.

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

Core creates/verifies layout5 only, under `<base>/<instance_id>/<timestamp>`:
snapshot.json, data/, assets/, provenance/, manifest.sha256 and completion-last COMPLETE.
Hashed selected catalog provenance is schema2 with identity, declaration, entry,
actual policy and resolved bases. Request options/operation/policy/provenance
must agree. Verification enforces exact envelope, hashes, safe native payload,
identities, timestamp binding and empty COMPLETE. Archived Windows/POSIX paths
are validated as pure syntax independent of current OS/catalog/mounted media.
Source settings keep unresolved secrets; native rendered data may be sensitive.
Never pass archived settings through the current operational settings decoder;
layout5 semantics stay fixed. New capture enforces source integrity and records
admission observations; startup does not require affirmative admission. Template/lock upgrades invalidate admission, so stop and back up with prior
valid sources before upgrading; apply does not renew admission. Private permissions
must succeed before publication.

Operational profiles are ignored deployment-local inputs. Provenance captures
their exact descriptor/locks/templates and selected settings bytes, plus the
original admission when present and an explicit admission observation
without requiring Git tracking. Admission2 binds each evidence category to exactly
`{path, sha256}`. Capture safe exact admission/report bytes once, recheck presence and bytes before
fresh publication, and freeze truthful launch observations for a generation. See
[admission-observation.md](admission-observation.md) for absent/invalid/stale
observations; none of these states is a manual startup permission gate. Deduplicate report paths and
store payloads as `evidence/<actual-sha256>.<lowercase suffix>` (8 MiB each, 64 MiB unique
payload total). Reject links/hardlinks/aliases and reports inside any declared
data/settings, control/generated path or locked config tree. Reports may live in
ignored `profiles/<id>/evidence/`. Verification cross-checks descriptor/lock hashes,
template coverage, exact report coverage and all provenance names.

`provenance/deployment.json` holds the exact full catalog from the same observation;
`catalog.json` remains the resolved selected mapping. Other declarations do not
imply additional backed-up instances. `recovery.json` has exact schema2 keys
`schema_version, scope, binding, inputs, external_assets, admission, packs`, scope
`selected-instance`. Admission references admission-observation.json; packs
references packs.json, both provenance-relative.
Its binding records path flavor and canonical repository/catalog/profile/descriptor/
admission/settings/data/control paths, root-adapter flag and pack_root. pack_root
must equal repository/public/packs under the recorded path flavor. Root adapter descriptor
is null; its admission maps to `profiles/legacy-root/admission.json`. Decode archived
paths lexically with recorded Windows/POSIX flavor, including supported external
`../` declarations; never probe those paths. POSIX binding equality is case-sensitive;
safety overlap is conservative casefold. Windows roots are drive-letter paths.

Inputs are sorted exact `{name, kind, environment, defaults_complete}` objects.
Kinds: literal, environment-reference, ambient-required, ambient-with-default.
Defaults are complete only if every occurrence has a non-null default. Exclude
catalog-owned entry and policy-managed PACK_URL. Eager explicit env references
remain listed even if a later CLI override could mask them. Do not read environment
values or record values/defaults/secret hashes. Fixed external references identify
implementation/Python (tooling.json), Java (profile.json), runtime (runtime.lock.json),
external pack slots (packs.json), and uncaptured entry services. Resource-packs
has exact status/reference/slots fields: status is external iff slots is nonempty,
reference is packs.json, and slots is the sorted external {kind,name} list. Local
coverage derives from the exact pack inventory, never from URL guesses. Exact native and
settings bytes may contain literals and remain private.

`tooling.json` schema1 records sorted exact `scripts/**/*.{py,sh,cmd}` plus
requirements.txt, manifest SHA256, Git revision/match, exact requirements_text and
Python/PyYAML observations. Require serverctl, instance_backup, instance_context,
instance_lifecycle and requirements. Traverse fail-closed; reject linked directories
and matching hardlinked/special files. Skip bytecode/temp trees. Hash sorted compact
ensure_ascii JSON of the map with no newline. Git equality compares the relevant
complete tree, not whole-worktree dirtiness; a nested export must not borrow a
parent Git repository's HEAD. Modified/export trees remain valid captures with an
explicit external-source requirement. Archive validation proves internal consistency;
recovery must compare exact external inventory membership and every hash.

Tooling freezes at owner initialization. Fresh prepare/manual operations compare
current bytes against that observation, including stopped-B backup through live A.
Outgoing generation snapshots preserve frozen identity after source changes; status/
stop stay usable. No checkout, environment secret source, runtime JAR or host
frpc/HAProxy/TLS asset is embedded. Explicitly referenced local packs are streamed
into assets/packs and hash-bound by provenance/packs.json; see
[resource-pack-assets.md](resource-pack-assets.md). Offline backup permits absent
or invalid admission but still requires valid selected sources, installed runtime
byte integrity and proven ownership/exit. It is not damaged-source salvage.

Admission1 migration is an offline reviewed manual recipe in INSTANCE-SOP, not a
core compatibility decoder or writer CLI. Validate/review originals under old tools,
hold deployment/root leases, preserve private old/candidate bytes, recheck drift,
atomically install, validate admission2, and restore original on failure. Today's
report hash cannot prove historical unchanged evidence or create missing admission.
Recovery preserves deployment.json as evidence; when other instances are unavailable,
derive a separate selected-only working catalog. Never restore PID/lease/IPC state
or automatically rebind a lost/moved root identity.

Inventory counts/freshness/prunes only verified owned complete layout5. Flat,
layout2/layout3/layout4, unknown and foreign histories stay untouched, grant no freshness credit,
and may make total history exceed keep. Corrupt owned current evidence refuses;
core imports no historical parser. Removed targets are never cleaned. Only a
partial created by the current operation is eligible for safe cleanup.

The standalone legacy tool verifies one explicit historical flat MANIFEST.txt
or layout2/layout3/layout4 snapshot using frozen historical rules. Layout4 retains
its exact source/admission2/report/template/catalog/tooling/recovery semantics,
including the old URL/SHA1-only settings grammar. It rejects layout5, links,
junctions, hardlinks, special files and unsafe paths. It never writes,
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
| Legacy tool receives layout5 | Refuse; use current verifier |
| Missing/stale admission or report digest mismatch | Safe observation allowed for offline backup and launch generations |
| Unsafe/unreadable admission report or changed absence | Refuse snapshot publication |
| Missing/corrupt required local pack | Refuse complete snapshot |
| Hash-consistent incomplete full catalog/reports/recovery metadata | Refuse semantic verification |
| Tooling changed after owner initialization | Fresh operations refuse; frozen outgoing snapshot and stop remain available |
| CLI verifies sensitive archive | Output identities/counts/digests/input names only; no paths/URLs/settings/argv/report contents |

## 5. Good / Base / Bad Cases

- Base: one declared legacy root, one base, five verified current copies.
- Good: mutually exclusive instances share bases with separate namespaces.
- Good: historical flat/layout2/layout3/layout4 remain alongside five retained layout5 copies.
- Bad: settings backup overrides catalog, or KEEP=0 bypasses policy.
- Bad: failed IPC triggers uncoordinated raw copying.
- Bad: metadata records edited settings but provenance uses stale bytes.
- Bad: valid policy edit permits old backup paths inside a newly declared instance.

## 6. Tests Required

- test_deployment_backup_policy: strict schema/env, frozen sharing, real Services
  drift/same-selection, narrow CLI control, live/offline dispatch, lease order,
  coherent source capture and exact adoption.
- test_instance_backup: layout5 envelope/options/provenance, cross-host paths,
  corruption, mirrors, mixed inventory/freshness/retention and safe cleanup.
- Context/guard/apply/install/pack: required v2, exact raw declaration, preparation
  before admission, no unmarked/nested escape.
- test_legacy_backup: valid flat/layout2/layout3/layout4, frozen semantic checks and exact coverage, corruption/unsafe trees,
  no writes/locks and no core dependency.
- Lifecycle/switch/background: helper ownership/IPC, recovery/frozen policy;
  candidate: fresh/no-prune, mirrors, isolation and truthful labels.
- test_backup_recovery: source-loss reconstruction, selected-only catalog, external
  tooling membership, Windows/POSIX bindings, secret-safe CLI and semantic tampering.
- Admission/tooling/migration suites: report races/limits/deduplication, exact Git
  inventory and owner drift, execute the documented recipe with rollback failures.
- Windows and disposable Linux checks are authorized. Helpers do not establish
  native Java/Bedrock gameplay or admission. File identity checks on Windows use
  real Path.lstat identity and birthtime when comparing with fstat (CPython 3.14
  DirEntry metadata and ctime are not equivalent). Windows filename-based stat
  infers executable bits for .cmd while fstat cannot: compare full modes within
  each API, mask only inferred execute bits across APIs, and retain identity,
  attributes, type, hardlink count, size and timestamp checks. POSIX retains ctime
  and full-mode checks.

## 7. Wrong vs Correct

Wrong: catch failed live IPC and copy the server directly.
Correct: refuse uncertainty; offline dispatch needs both canonical leases and
live dispatch needs authenticated owner/generation/deployment.

Wrong: delete all but keep directories in a base.
Correct: prune only verified owned layout5 under the instance namespace; preserve
historical/unknown/foreign evidence and removed targets.

Wrong: import legacy verification into core as a format fallback.
Correct: operator invokes the standalone read-only script on an explicit path.

Wrong: report integrity success as a self-contained, ready-to-start recovery.
Correct: reconstruct captured selected inputs, verify external tooling/artifacts,
supply secret sources and repeat automated host/runtime preflight before service;
verify gameplay claims separately.
