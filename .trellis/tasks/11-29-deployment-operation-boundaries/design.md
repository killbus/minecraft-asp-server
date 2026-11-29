# Deployment operation boundaries: integrated design

Status: independent design review PASS; user approved implementation on 2026-11-29.
Implementation proceeds through the three child tasks.
This document is the authoritative cross-child contract. Research describes
current behavior and alternatives; decisions below take precedence where they
narrow those alternatives.

## 1. Boundaries and task ownership

The deployment owns its catalog, private instance settings/profiles, public pack
artifacts, control state and backup policy. A tunnel owns transport configuration.
An admission record authorizes a tested profile/platform; it is not a prerequisite
for preserving safely stopped data. Backup verification proves captured integrity,
not authorization to start on the restore host.

| Child | Responsibility | Dependency |
| --- | --- | --- |
| `11-29-offline-protection-packs` | Admission observation, pack policy/publication/serving, layout5/recovery2, historical layout4 verification and source-loss recovery | First; admission and packs share one archive-version transition |
| `11-29-admission-publication` | Reviewed evidence bundle, explicit candidate publication and native acceptance SOP | Uses first child's source/report observation helpers and finalized pack policy |
| `11-29-python-entry-environment` | Interpreter selection, wrapper/tmux propagation, actual detached-owner identity | Independently testable; integrate after scene edits in first child |

The parent owns requirements, reviewed contracts and final cross-child acceptance.
It is not a product implementation target. The reviewed planning summary was
approved before child activation. No production JVM start is in this task.

## 2. Operational capability matrix

| Operation | Required admission | Other prerequisites |
| --- | --- | --- |
| Preparation / install / apply | None | Existing offline ownership and source safety |
| Status / stop | None | Narrow control reference and authenticated ownership |
| Manual backup of stopped instance | Observation only | Valid declared source bundle, installed runtime byte integrity, registration, deployment/root leases and exited child |
| Cold-start backup | Already admitted by startup | Existing startup and backup-policy rules |
| Outgoing generation snapshot | Frozen valid launch admission | Proven child exit, frozen source/asset inventory, existing policy/topology checks |
| Production run / start / switch target | Valid exact admission for actual platform | All existing Java, runtime, entry, save, pack, ownership and readiness gates |
| Archive verification / reconstruction | No new admission | Versioned integrity contract; reconstructed records retain their original meaning |

Only the admission prerequisite of offline backup changes. Missing descriptor,
settings, locks/templates or mismatched installed runtime remain refusal. This
does not introduce an arbitrary damaged-tree salvage command. No offline backup
requires Java execution, client login or secret environment resolution.

## 3. Admission observation without granting admission

Keep runtime `Admission`, its schema2 and affirmative validator unchanged. Add a
separate immutable observation used by archival capture and pure verification.
Every layout5 archive contains `provenance/admission-observation.json`; exact
`provenance/admission.json` exists only if a record was actually present.

Observation schema1 exact fields:

```text
schema_version: 1
platform: linux | windows
presence: present | absent
evidence_mode: schema2 | raw-only | none
status: valid | absent | invalid | stale | platform-unadmitted
reasons: sorted unique stable reason codes
reports: sorted unique rows {path, presence, payload, sha256, size}
```

Report presence is `present|missing`. Missing rows have null payload/hash/size.
Present payload names are `evidence/<actual-sha256>.<lowercase-report-suffix>`;
size may be zero. Expected report hashes remain in the raw admission, never
silently replaced by current hashes. Deduplicate exact paths and actual payloads.
Archive membership and all derived fields are recomputed from captured bytes;
the verifier must reject forged status/reasons or omitted/extra report rows.

| Condition | Status / reason |
| --- | --- |
| Confirmed absent record | absent / record-absent |
| Ambiguous JSON, duplicate keys, non-UTF8, empty raw record | invalid / invalid-json; raw-only |
| Unsupported schema | invalid / unsupported-schema; raw-only |
| Unambiguous schema2 with incorrect structure | invalid / invalid-schema |
| Referenced safe report missing / empty | invalid / report-missing or report-empty |
| Source or actual report digest differs | stale / source-digest-mismatch or report-digest-mismatch |
| Otherwise valid, capture platform not listed | platform-unadmitted / platform-not-admitted |
| Everything matches | valid / no reasons |

Precedence: absent, invalid, stale, platform-unadmitted, valid. Collect all
applicable reasons where unambiguous interpretation permits. For a schema2
object, enumerate every evidence object with a string `path`, including extra
categories, even if another field is invalid. Do not discover references with
regex in ambiguous/unsupported raw bytes. Such raw-only archives explicitly lack
interpreted supporting evidence and never claim its completeness.

Safe opaque bytes can be retained; unsafe reads cannot be called invalid admission
and skipped. Refuse recognized traversal/protected-source references, aliases,
conflicting same-path digest declarations, links/junctions/hardlinks, special or
unreadable files, or bounded-read failures. Missing is only a confirmed absent
path after safe ancestor inspection. Raw admission limit: 1 MiB. Report limits
remain 8 MiB each and 64 MiB per unique payload set, without truncation.

Fresh capture rechecks exact bytes, membership and negative observations before
publication: absent becoming present or a missing report appearing is drift.
Generation capture must be `valid` for its recorded platform, and keeps frozen
admission/report bytes for outgoing snapshots. Manual stopped-B through live A
retains A's tooling identity checks. Verification uses the recorded platform and
never probes archived source paths; missing-state authenticity cannot be proved
by hashes alone and is not claimed.

## 4. Deployment-owned public packs

The owned HTTP root is `<repository>/public/packs/`, ignored by Git, independent of
any instance. Its public prefix is always `/packs/`, independent of its basename.
It must not overlap any data/profile/settings/control/backup tree; add it to
catalog protected paths so new declarations cannot place private inputs there.
Store validation excludes only its own exact reserved-root sentinel when iterating
that shared protected set; every other overlap remains an error. Never remove the
store from backup-target/source-declaration protection to avoid self-overlap.
`--serve-packs` selects this root. Retire `MUX_PACKS_DIR` as a redirection source:
nonempty differing values produce a migration diagnostic; canonical-equal values
are accepted only as equality assertions. `--packs HOST:PORT` retains the foreign
backend contract and
does not imply local ownership. An owned prefix override must equal `/packs/`.

Settings schema1 extends each enabled pack descriptor from `{url, sha1}` to
`{url, sha1, asset?}`. Null and world/default selection semantics remain unchanged.
`asset` is one ASCII portable filename relative to `public/packs`, matching
`[A-Za-z0-9][A-Za-z0-9._-]*\.zip`, at most 128 bytes, with no `..` substring,
Windows device stem, separators, placeholder or case collision. Nested asset
paths are outside this delivery. One catalog and one settings policy remain
the authorities; no parallel environment registry or inferred URL basename map.

For local descriptors, URL path must exactly equal `/packs/<asset>` under a
canonical unescaped portable asset spelling. No URL credentials, query or
fragment for local mappings. Existing HTTPS or loopback-HTTP URL checks remain.
The host may be the configured public hostname; the mapping binds its intended
path and bytes, not network reachability. Descriptors without `asset` remain
external references, even when the URL looks local. `values.PACK_URL` behavior
remains supported but is explicitly external when no managed policy supplies it.
Backup never downloads or guesses remote content.

Add a small pack publication command, with no pack builder or catalog edits:

```text
publish_pack.py SOURCE.zip [--name PORTABLE.zip]
```

Default name is `<sha256>.zip`. An explicit immutable name supports existing URL
migration. Stream and hash one safe regular source; refuse linked/hardlinked,
special or drifting inputs. Publish by a durable no-clobber operation after a
complete temporary copy outside the served root, with cross-platform handling and
cleanup of only its own safe temporary. Hold the existing deployment lease and
prove lifecycle owner/child exit; this is an offline maintenance command, not a
second lock domain. A safe external import may be copied but never executed or
extracted. Identical existing bytes are idempotent; differing bytes at the same
name refuse. Emit asset/SHA1/SHA256 and a descriptor template requiring the
operator's public URL, without editing settings. There is no
overwrite, deletion or garbage collection operation in this task.

Pack serving must defend every GET/HEAD, not only startup: block traversal,
directory listings and linked/hardlinked/special files added after preflight;
serve only checked published ZIPs under the public root. Temporary publications
must not be routable. Preserve HTTP/1.0 connection behavior required by the mux.
No runtime process or service restart occurs merely to switch instances.

## 5. Pack coverage and immutable generation inventory

Capture all selected-instance policy slots: default plus every named world, not
only the active world. Derive a sorted slot index from exact settings bytes and
record local/external/disabled status. Local entries bind asset, URL/SHA1 from
settings, actual SHA256 and size. Identical assets referenced by multiple slots
share payload storage. Other instances' assets and unreferenced public files are
not implicitly backed up.

Store small metadata as `provenance/packs.json` schema1, with exact fields:
`schema_version`, `slots`, `assets`. Each slot has exact keys
`kind, name, mode, asset, url, sha1`. Kind is `default|world|native`; name is null
except for world names; mode is `disabled|local|external`. Disabled slots use null
asset/URL/SHA1; external slots use null asset. Managed policy slots derive from
exact saved settings. With no managed policy, one native slot derives from the
captured canonical `data/server.properties` URL/hash, preserving existing fallback
semantics without resolving environment values. Use the existing Java Properties
parser (UTF-8 with ISO-8859-1 fallback, escapes/continuations, last duplicate value
wins). For native slots, retain decoded URL and SHA1 strings exactly, including
empty/missing SHA1 (missing becomes empty). Empty URL means disabled even with a
residual hash. These native strings do not pass managed-descriptor HTTPS/40-hex
validation; they are historical external coordinates, not local ownership claims.
The disabled-slot null rule above applies to managed slots only; native disabled
slots retain their exact parsed strings. No local asset is inferred.

Include the parsed native URL/hash pair in generation preparation and reject only
a changed pack pair at snapshot time, not Paper's unrelated properties rewrites.
The archive verifier receives captured native properties as well as provenance
when validating this relationship. Asset rows are sorted
by relative asset and have exact fields
`asset, payload, sha1, sha256, size`. Payloads live at
`assets/packs/<sha256>.zip`; every asset row has one corresponding payload and
there are no extra payloads. Disabled slots have no asset; external slots cannot
claim a local payload. The verifier derives slot references and validates the
one-to-many mapping, hashes, names and sizes against saved settings.

Never store pack ZIPs in in-memory `CapturedProvenance.files`. Stream payloads
separately through snapshot copying and verification with the existing private
publication/mirror/completion rules. Preflight/capture freezes only the selected
inventory, hashes and immutable source paths. Outgoing backup must copy those
exact bytes: changed or missing pinned pack files refuse complete publication;
it must not silently capture a replacement or omit coverage. Future starts may
select new names, while previously published names remain for pending generation
snapshots. There is no pack GC in this change.

Local assets must exist and match declared SHA1 even for offline backup; a missing
required local pack prevents complete protected recovery. Remote references are
allowed but explicitly remain external prerequisites. Enforce checks before
scene sidecars for the selected instance and before switch target interruption.

## 6. One archive transition and recovery meaning

Core writes, verifies, inventories and prunes **layout5 only**. Envelope adds
`assets/` alongside data/provenance and retains exact manifest coverage, immutable
ownership, private permissions and completion-last `COMPLETE`. Catalog2,
admission2 and deployment backup policy remain unchanged. Recovery metadata
becomes schema2. Exact top-level keys are `schema_version, scope, binding, inputs,
external_assets, admission, packs`; scope remains `selected-instance`. Binding
keeps exactly the old ten fields (`path_flavor, repository, catalog, profile_dir,
profile_descriptor, admission, settings, data_dir, control_dir, root_adapter`)
and adds `pack_root`, required to equal repository/public/packs using the recorded
path flavor. Inputs keep existing exact schema and secret-free derivation.
`admission` is exactly `{"reference":"admission-observation.json"}` and `packs`
is exactly `{"reference":"packs.json"}`; references are provenance-relative.
External assets keep fixed implementation/Python/Java/runtime/entry-service
records from recovery1. Replace its resource-packs member with exact fields
`status, reference, slots`: reference is `packs.json`, slots contains exactly
the sorted external slot identities `{kind,name}`, status is `external` when the
list is nonempty and `none` otherwise. Captured local coverage derives exclusively
from packs.json assets; there is no duplicated adjustable summary. Manifest
hashes cover both referenced files, and verifier recomputes every relation.

Move layout4 to standalone stdlib `legacy_backup.py`, preserving its frozen
historical semantic checks, including source/admission2/report/template coverage,
full catalog, tooling and recovery binding. Pin historical fixtures before changing
core; importing today's core decoder or only accepting version `4` is forbidden.
The historical tool remains read-only and rejects layout5 with current-verifier
guidance. Flat/layout2/layout3 behavior remains fixed. All historical copies stay
untouched and grant no layout5 retention/freshness credit. No history conversion.

Source-loss exercises must remove original selected sources and referenced local
packs inside a disposable root, verify without those paths, then reconstruct their
exact bytes and a separate selected-only working catalog. Preserve full original
catalog as evidence. Restore neither PID/lease/IPC state nor automatic identity
rebinding. Raw invalid admission remains invalid; absence remains absence.
Tooling checkout, Python dependencies, Java/runtime binaries, secret sources and
frpc/HAProxy/TLS remain explicit external requirements. Archive verification
returns sanitized integrity, admission status and coverage counts; it never emits
private values, URLs, argv or report contents or claims permission to start.

## 7. Native evidence to explicit admission publication

Use existing isolated native acceptance harness with distinct identity, ports,
advertised endpoint and copied saves. It does not generate production admission.
The reviewer supplies actual evidence for the ten existing categories and for
every claimed platform. Harness observations keep pending manual checks visible.

Add a maintenance CLI with two deliberately separate operations:

```text
admission.py prepare INSTANCE --review-input FILE --output NEW_BUNDLE
admission.py publish INSTANCE --bundle BUNDLE --reviewed-sha256 DIGEST
```

`review-input` schema1 includes target instance/platform claims, per-platform
native observation references, the ten-category report mapping and a reviewer
statement explaining native-to-target settings/entry differences. Compare native
descriptor/runtime/config-lock digests with exact target bytes. Do not infer that
newly hashed target bytes were tested. Copy report bytes only when their hashes
match reviewed native inputs. Multi-platform claims need per-platform binding;
admission2 may use combined reviewed reports covering those platforms.

Extend harness candidate/observation output with integer `schema_version: 1` and
actual `platform: linux|windows` populated by the running process. Existing kind,
production_admission=false, failed/pending flags, source digests and lifecycle
observations remain. New preparation rejects unversioned or platform-less native
observations instead of inferring platform from a user-supplied label. It checks
each claimed platform against the actual recorded platform and candidate source
digests; observation_failed or missing final candidate refuses. Pending manual
checks are expected and never automatically converted to passed status.

Review-input exact keys: `schema_version, instance_id, evidence, platforms,
reviewer_statement`. Evidence has exactly the ten categories, each with target
repository-relative `{path,sha256}` under the existing safe report contract.
Platforms is a nonempty unique sorted array of exact objects
`{platform, observation, reports}`. Observation is `{path,sha256}` pointing to the
reviewed harness output; reports is exactly the ten-category map of reviewed
original report `{path,sha256}` references. Input observation/original paths are
literal absolute local file paths, read with regular-file/ancestor/limit checks;
they are explicit imports, never traversed automatically. Observation limits are
8 MiB each; all retained imports/reports share a deduplicated 64 MiB bundle budget.
All hashes are lowercase SHA256 and every claimed platform has matching actual
observation platform and target descriptor/lock digests. Each category's reviewed
original bytes must equal its target evidence copy. A combined report can serve
multiple platforms/categories, but must explicitly cover their claims according
to human review. Reviewer_statement is nonblank and bounded to 16 KiB; it names
reviewed gameplay coverage and explains test/target settings/entry differences.
The software does not independently authenticate those human assertions.

Before prepare, the operator copies reviewed reports into the target profile's
ignored evidence directory using unique names, then supplies those exact hashes
and the reviewed originals in review-input. Preparation verifies copy equality.
Publish installs **only admission.json**; it neither copies reports into target
nor repairs missing inputs. Thus reports already exist at the candidate's target
references, and a failed admission transaction cannot leave a half-installed
report set. This staging step is explicit in the SOP and exercised in tests.

Prepare writes a new private bundle, outside active sources/control/backup/public
trees, with candidate.json, exact selected source/report bytes and a manifest.
It captures the full target catalog/settings/profile/locks/templates, original
admission bytes or absence, tested-platform observations, and reviewed report
digests. The digest supplied to publish covers the complete manifest and its
candidate/source/report membership, not just a freshly calculated candidate.
Candidate output is never the active admission path. Refuse overwrite, linked
inputs and unsafe evidence. Default inspection output is sanitized digest/category
coverage and correspondence; review of report contents is an operator action.

Bundle manifest schema1 exact keys: `schema_version, deployment_id, instance_id,
binding, original_admission, candidate, review_input, sources, reports, imports,
files`. Binding fixes `path_flavor, repository, catalog, profile_dir, settings,
data_dir, control_dir, admission` using canonical lexical deployment paths.
Original_admission is `{presence,payload}` with payload null for absent or a
manifested original byte file. Candidate/review_input are manifested relative file
names. Sources maps logical target source names to `{path,payload}` covering exact
catalog/settings/descriptor/locks/template membership; the root-adapter synthesized
descriptor uses null path with its canonical captured bytes. Reports maps target
report paths to payload names. Imports maps reviewed absolute paths to payload
names and includes every platform observation/original report. Files is the exact
sorted map of all relative payload names to `{sha256,size}`; safe aliases and
unmanifested members refuse. Hash the exact UTF-8 manifest bytes (no rewriting
during publish); outer reviewed SHA256 plus per-file hashes protects all content.
Prepare emits that digest. Immutable reviewed import copies in the bundle are the
authority at publish, so no later native host/scratch availability is required.
Live target sources/reports/original admission still must exactly match.

The complete private bundle, including the prior admission bytes/absence, is the
pre-write checkpoint. Publication creates no new unmanifested archive member.
Prepare/publication validate the current platform is among tested platforms;
publishing from an untested host platform is not an override of runtime policy.

Publish takes deployment then selected-root leases, proves owner/child exit and
registration, rechecks every captured source/report and original-admission
presence/bytes against the reviewed bundle, and preserves a private checkpoint.
Atomically install only the exact candidate admission, validate for the actual
platform, and recheck sources. Any failure restores exact original bytes or
confirmed prior absence, with compare-before-rollback so unrelated concurrent
content is not deleted. Durable replacement and parent fsync follow the existing
tested migration recipe. Preserve failed bundles/checkpoints for inspection.

No success inference from report prose, no reviewer authentication/signature
system, no automatic report approval or native-client automation. Publication
requires an operator's explicit reviewed-manifest digest; it does not launch Java.
Existing admission1 migration remains an explicit historical manual procedure.
Production `--check` afterward still checks actual host prerequisites. Missing
real client evidence leaves production stopped; helper tests cannot close it.

## 8. Interpreter environment

Resolve one executable at the outer entry and pass its absolute lexical path to
every Python invocation and tmux pane. A venv executable must not be canonicalized
through its executable symlink, replaced with `_base_executable`, or evaluated as
a shell command. Selection failure and missing required dependencies fail before
sidecars, with no automatic installation. Explicit invocation of a `.py` script
continues to use the caller's interpreter and propagates `sys.executable`.

Detached startup generates a fresh owner UUID in the parent and passes it through
the internal `_owner` action before Owner initialization/publication. Reuse the
existing owner_generation field. Accept readiness only when deployment and this
generation match, the published actual owner PID/creation identity is live, and
authenticated status agrees. Do not equate Windows venv launcher PID with actual
owner PID. Foreground ownership still generates its own UUID. Failure/timeout
never kills an uncertain process or bypasses launch-evidence/lease recovery.
Bound the status connection/read by the remaining overall readiness deadline;
the current generic request timeout must not extend startup by hours. This is an
internal timeout parameter, not a new public control API or relaxed identity check.

Selection precedence is present `ASP_PYTHON` > existing ignored
`settings/python.path` > deployment `.venv/bin/python` (Linux) or
`.venv/Scripts/python.exe` (Windows). The pointer contains exactly one absolute
UTF-8 path without BOM, with optional final LF/CRLF and no other controls/lines;
read it as data, never source it. An empty/invalid explicit override, bad pointer
or broken default refuses with setup guidance; there is no ambient PATH fallback.
Document explicit standard `venv`/`pip -r requirements.txt` preparation; a new
package installer helper is unnecessary. The current external production venv
can be reused by writing the pointer once, without duplication or daily prefixes.

Use shared Bash/CMD resolvers and a stdlib checker. Runtime checks require Python
>=3.11 and pinned PyYAML from requirements.txt; control checks require Python only.
Status/stop retain narrow input validation and work without YAML. Genuine
serverless scene operations, attach/status/reload/help remain Python independent.
Live-owner stop with an unavailable interpreter refuses before sidecar teardown.
No new operational language file escapes the recorded tooling inventory.

Embed the literal quoted executable as ASP_PYTHON in each tmux server/pack pane
command, and export it to synchronous nested scenes. Updating the tmux environment
alone is insufficient. Keep CMD delayed expansion disabled and avoid second
expansion through `call` of a dynamic executable. Spaces/Unicode/punctuation must
remain literal or receive an explicit pre-effect unsupported-path diagnostic.

Native Windows disposable probe
already confirms venv redirector PID differs from actual Python PID, selected
prefix/executable survive, and generation filtering rejects stale state. This is
a helper proof; integrated lifecycle/IPC tests remain required.

## 9. Controlled rollout and rollback

Implementation and fixture checks occur in an isolated worktree. Keep the main
checkout on main and preserve unrelated dirty files. Do not install dependencies,
modify private production inputs or launch native acceptance as a side effect of
development. A later deployment rollout uses a reviewed concrete diff and actual
host state; existing production authorization is interpreted within its scope.

The current host is stopped with no admission, an existing verified recovery
checkpoint and limited free space. Do not create another full checkpoint or prune
history blindly. Inventory first; reuse the verified checkpoint only after checking
its continued applicability, or design a small incremental protected change set.

Migration stages: select persistent Python; publish/copy the existing instance pack
to the deployment root with an immutable name; add local asset references while
preserving the intended URL path; validate exact bytes/config projection; take a
new layout5 offline snapshot only when capacity permits. Retain the old pack until
HTTP/client behavior is checked. Do not assume old excluded pack bytes exist in
historical snapshots. No startup occurs without later reviewed native evidence.

If settings/native pack projection changes, run selected `apply_config.py` under
its normal offline checks and inspect the result. A source-only release or asset
field with unchanged URL/SHA1 does not itself justify rewriting all config.

Rollback preserves new layout5 snapshots as independent evidence; old code uses
its old sources/settings and historical layout4 tooling. Never rewrite snapshots,
erase identity markers, downgrade saves, or remove old public URLs to roll back.

## 10. Validation and deferred items

Required checks cover absent/stale/malformed/platform admission, safe versus unsafe
reports and negative-state races; pack reference membership/streaming/tampering,
request-time path safety and source-loss reconstruction; frozen generations;
historical layout4 semantics; candidate/publish drift/failure rollback; wrapper,
tmux and actual venv owner identity on Linux and Windows.

No new runtime dependencies, Velocity, general backup salvage, pack builder/GC,
network pack fetching, automatic recovery/rebind or gameplay certification.
Pack coverage increases snapshot size; immutable asset retention is deliberate.
Preserving frozen layout4 semantics duplicates some validation in the standalone
tool, justified by the existing no-history-in-core contract.
