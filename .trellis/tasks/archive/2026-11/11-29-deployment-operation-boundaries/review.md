# Independent design review

Status: PASS after fix review. No blocking design findings remain.
Reviewer: `operation_boundaries_design_review`.
Date: 2026-11-29.
Scope: parent PRD/design/implementation plan, all three child artifacts and
curated context, research reports, and the relevant current source/spec contracts.
This is design review only. No product code, native acceptance or production
operation was performed, and no implementation task was activated.

## Findings

### R1 — P1: Claimed platforms lack an observation-side platform binding

Anchor: parent `design.md:237`; current
`tests/native_instance_acceptance.py:187` and `:434`.

The proposed review input claims a platform for each native observation, but the
current harness candidate record and native-observations document do not record
the actual collecting platform. Merely grouping an observation under a `windows`
input key cannot distinguish a Windows run from reuse of the same Linux evidence.
The requirement to validate every claimed platform therefore has no executable
source of truth yet.

Required fix: define a versioned native observation contract containing the actual
collecting platform and exact candidate source/generation correspondence, update
the harness output within this child's ownership, and require a matching
observation for each claimed platform. Keep manually reviewed gameplay evidence
distinct from harness readiness/pending observations. Add a negative test that
reuses a Linux observation for a Windows claim.

Resolution: CLOSED. Parent design section 7 now requires versioned actual-platform
harness output, refuses unversioned/platform-less or failed observations, and
binds every platform claim to the matching recorded platform and candidate source
digests. Pending human checks remain explicit. The child owns corresponding
harness-output changes and missing/multi-platform evidence regression tests.

### R2 — P2: Review bundle grammar and target report staging are not executable yet

Anchor: parent `design.md:237-262`; admission child `design.md:8-29`.

The plan requires strict review-input and bundle schemas but lists their fields
only conceptually. It also copies reports into a candidate bundle and then
publishes only `admission.json`, without making explicit when the reports become
available at their final repository-relative paths. If the supplied mapping
points only to native scratch reports or bundle members, production admission
validation cannot succeed after publication. Implementers would need to choose
an unreviewed schema or silently expand publication into a multi-file transaction.

Required fix: specify exact review-input/bundle/manifest membership, the reviewed
digest bytes/canonicalization, per-platform category correspondence, and bounded
member reads. State that exact reviewed reports are safely staged at immutable
target evidence paths before prepare; prepare verifies their hashes and captures
them, while publish mutates only the active admission. Define missing/changed
target reports as refusal, with no implicit installation or refreshing of hashes.

Resolution: CLOSED. Parent section 7 defines exact review-input and bundle
manifest keys, report and observation mappings, literal imported source paths,
bounded report/import reads, exact-file membership and reviewed digest of the
manifest bytes. Reports must be staged with unique target names before prepare;
prepare proves byte equality to reviewed originals. Publish changes only active
admission and rechecks live target copies. Retained imported bytes are authoritative
at publication, so loss of the original native scratch host does not break the
reviewed bundle. The complete bundle is the pre-write checkpoint and is not
mutated by publication.

### R3 — P2: Native fallback and recovery2 need exact archive semantics

Anchor: parent `design.md:163-179` and `:197-203`; current
`scripts/select_resource_pack.py:95` and `:182-203`.

Managed descriptors require a valid URL and 40-hex SHA1, but existing native
fallback preserves native properties without that managed-policy validation.
A native pack URL may have an empty/omitted SHA1, and an empty URL may coexist
with a residual hash. The proposed common slot shape does not define these cases
or whether generation matching concerns the two pack fields or the entire mutable
properties file. Applying managed validation or exact whole-file equality would
introduce an unintended refusal for an otherwise supported native fallback.

Recovery schema2 is also named without exact top-level references, binding fields
and external-asset values. Because the design promises independent semantic
verification, those values need one fixed meaning before two implementations
write and verify them.

Required fix: use the existing captured-byte native Properties parser and its
last-key-wins behavior; explicitly define missing/empty/raw URL/hash treatment,
disabled normalization, and pack-field-only frozen comparison. Define exact
recovery2 fields and the relationship between captured local assets and external
slots. Include native empty-hash/residual-hash and hash-consistent metadata-tamper
tests.

Resolution: CLOSED. Parent section 5 specifies the existing Java Properties
parser, exact native URL/hash retention, missing hash as an empty string, disabled
classification by empty URL, preservation of residual native hashes, no managed
URL/hash validation for native coordinates, and pack-pair-only frozen comparison.
Section 6 defines exact recovery2 keys, recorded pack-root equality, fixed
provenance references and a derived external-slot list with `external|none` status.
Local coverage has one authority in packs.json rather than duplicated summaries.

## Nonblocking implementation notes

- Parent-selected owner generation plus actual process identity and authenticated
  status is a sound Windows venv correlation boundary. Existing
  `instance_lifecycle.request()` uses an operation-wide socket timeout based on
  stop/ready values; background readiness must explicitly cap its IPC call by the
  remaining overall deadline. A stalled IPC peer test should prove that bound.
- Reserving `public/packs` as a protected catalog path requires owned serving to
  recognize that exact root without rejecting it as an overlap with itself.
  All other protected roots and backup destinations remain exclusions.
- Freeze representative layout4 fixtures before changing shared settings grammar;
  the standalone historical verifier must preserve semantics as well as manifest
  integrity. This is deliberate bounded duplication under the existing
  no-history-in-core requirement.

## Boundaries accepted in this review

The separate affirmative admission and archival observation types are appropriate.
The malformed/raw-only versus recognized-unsafe-reference distinction is explicit,
negative observations are rechecked, and current archive verification remains
independent of original mounted paths. Runtime admission is not weakened.

One layout5 transition for admission observations and exact selected pack coverage
avoids two incompatible intermediate formats. Selected default/all-world slots,
explicit external references, streaming payloads, pinned generation hashes and
source-loss reconstruction form a coherent recovery contract. Immutable public
names and per-request opened-file validation address HTTP lifetime independently
of instance lifetime.

Interpreter precedence is explicit, venv paths retain their environment, tmux pane
commands carry the chosen interpreter, and status/stop keep their narrow control
requirements. Production rollout remains separately bounded by actual stopped
state, the existing recovery checkpoint and available capacity. No automated
fixture result is treated as real Minecraft gameplay admission.

## Fix review and final disposition

Reread the revised parent sections 5-7, all child PRDs/designs/implementation plans
and the curated manifests. Each child delegates to the parent contract, preserves
its file/responsibility boundary and includes the relevant specifications and
research. The three blocking initial findings are closed. The plan keeps source
staging, reviewed publication, archival integrity and actual runtime acceptance
as separate explicit operations.

Final result: PASS for design readiness. This does not assert implementation or
test success, user approval of the latest planning summary, actual native gameplay
acceptance, production admission or deployment. Preserve the nonblocking
implementation checks above in later code review and test evidence.
