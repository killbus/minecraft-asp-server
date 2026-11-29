# Backup recovery completeness design

Status: independent review PASS after six major and two minor findings were
resolved. See research/design-review.md. The user approved implementation on
2026-11-29; work proceeds in the isolated feature worktree.

## 1. Outcome and scope

Back up one instance's native state and the complete declared inputs needed to
reconstruct it. Full deployment catalog preservation supplies context, not backup
coverage for other instances. Public Git remains tools/baseline/docs only.

The archive is sufficient to reconstruct captured profile/settings/catalog/report
bytes. Running the reconstructed instance additionally requires verified external
implementation/runtime artifacts, the required secrets and any external entry
services. Describe these prerequisites explicitly; never label integrity success
as proof that all external dependencies are available or that native acceptance
has been repeated on a recovered host.

No automatic restore, environment-secret extraction, source vendoring, new secret
manager, encryption subsystem, online native-data copy or admission bypass.

## 2. Versions and ownership

- New core writes/verifies **layout4** only. Version3 cannot establish the new
  completeness contract and must not silently receive equivalent status.
- New admission is **schema2**, with content-bound evidence. Descriptor, locks,
  settings and catalog schemas stay unchanged.
- Extend standalone `legacy_backup.py` to read historical layout3 in addition to
  its existing flat/layout2 formats. Core imports no historical verifier.
- Preserve old archives, owner namespaces and deployment UUIDs. Only verified
  owned complete layout4 contributes to freshness/keep; layout3 remains untouched.
  Disk use may exceed keep during transition. No in-place archive conversion.
- Existing stopped-instance, deployment/root/namespace leases, COMPLETE-last,
  permission protection, mirror semantics and topology safety remain mandatory.

## 3. Capture once, retain one coherent observation

`CapturedProvenance` continues to freeze bytes before launch for generation
snapshots; offline manual backup captures a fresh coherent observation under its
leases. Add exact catalog bytes, validated evidence bytes, tooling identity and
recovery metadata to that immutable object. A generation snapshot uses its original
bytes even if source files subsequently change. Do not label a snapshot-time reread
as the source of a running generation.

Keep `provenance/catalog.json` as the existing resolved selected mapping. Add
`provenance/deployment.json` as the exact original catalog bytes, including other
instance declarations, default, control path, timeouts and backup policy. Parse
duplicate-free JSON from the same bytes being retained. Cross-check selected
instance declaration, UUID, entry, backup policy, and canonical layout against the
selected context. Re-read and compare all file bytes before finishing fresh capture;
no mixed settings/report/catalog observations are accepted.

After capture, existing `validate_snapshot_layout` continues to check current
destination/topology safety. Its allowed policy-only drift does not rewrite the
frozen catalog or selected policy. No second catalog timeline is needed.

Archive verification decodes schema2 catalog as pure data. It must not call
`load_deployment`, open archived paths, check unavailable disks/Java, or load other
instances' settings. Split pure catalog shape/value checks from operational path
resolution where useful; do not create a general schema framework.

## 4. Admission schema2 and captured reports

Retain existing admission top-level keys, descriptor/runtime/config digests,
platforms and readiness adapter. Each required evidence category changes from a
path string to exactly:

```json
{"path":"profiles/paper-example/evidence/native-linux.md","sha256":"<64 lowercase hex>"}
```

Read admission bytes once; parse and fingerprint those bytes. Read each report as
a safe regular file and bind its SHA-256 to the declared digest. Keep existing
repository-relative path, suffix, nonempty and protected-path constraints; reject
hardlinks, links/junctions, path traversal, Windows aliases and conflicting aliases.
Exclude every declared instance's data/settings, deployment control, repository
settings and generated paths, and every locked config tree (do not exclude whole
profiles/, which contains valid evidence). Archive verification applies the same
lexical exclusions using full catalog and recorded binding, without opening paths.
New reports belong in ignored `profiles/<id>/evidence/`, outside locked config.
Migration may preserve other previously valid repository-relative report paths.

Multiple categories may reference one exact path/digest. Deduplicate reads by
path; reject inconsistent hashes for one path or case aliases. Capture each unique
payload at `provenance/evidence/<sha256>.<lowercase-original-suffix>`. This mapping
is derived from admission objects, so no second path-map file can disagree.
Different report paths with identical content/suffix share one archived payload;
recovery can recreate both original references from those bytes.

Bound reports to 8 MiB each and 64 MiB total unique payload bytes; refuse excessive
input before backup destination mutation. A validated admission result exposes
the original admission bytes and frozen report bytes to provenance capture, not
paths that will be reread without validation. Fresh capture rechecks the source
membership/digests around capture. Generation backup relies on the frozen payload.

Verification requires exact evidence coverage, no unreferenced report payloads,
valid admission2, admission digests matching archived descriptor/locks, and locked
templates matching the archived config lock. No current-platform admission gate
or current host-settings decoder is applied to archived evidence. Schema4 historical
rules stay fixed even if future operational settings rules change.

## 5. Layout4 payload and verification

```text
snapshot.json                     layout_version=4; existing identity/generation fields
data/                             unchanged native-state coverage
provenance/profile.json
provenance/admission.json          schema2
provenance/runtime.lock.json
provenance/config.lock.json
provenance/config/...
provenance/settings.json           exact unresolved settings bytes
provenance/catalog.json            selected resolved mapping (existing meaning)
provenance/deployment.json         complete exact catalog at source capture
provenance/evidence/<hash>.<ext>    all referenced report bytes
provenance/tooling.json            externally recoverable implementation identity
provenance/recovery.json           coverage, bindings and external-input requirements
manifest.sha256
COMPLETE                          empty, published last
```

All provenance files participate in `source_sha256` and the exact whole-payload
manifest. Keep the existing metadata fields; `implementation_revision` is the
matching Git commit when proven, otherwise `sha256:<tooling-manifest-digest>`.
It must agree with tooling.json. Validate exact source names, semantic relations
and identities in addition to hashes. A hash-consistent but incomplete full
catalog/evidence/input manifest still fails.

Add a read-only `scripts/verify_backup.py SNAPSHOT [--json]` for current layout4.
Exit0 means archive integrity/contract verification passed; exit1 refusal; exit2
usage. Output reports selected-instance coverage and external requirements, never
`ready to start`. It does not resolve environment values, mount archived paths,
restore, prune or create locks. Old formats direct to the standalone legacy tool.
Plain and JSON output contain identities, requirement names/kinds, counts and
digests only. Do not print settings/default values, report contents, full catalog,
URLs/query strings, argv, or environment values. Detailed recovery inputs remain in
private archive files. Refusal diagnostics name the field/category, not its value.

## 6. Explicit recovery prerequisites

`recovery.json` has exactly `schema_version: 1`, `scope: "selected-instance"`,
`binding`, `inputs`, and `external_assets`. Other catalog entries are descriptive
only and never cause additional files to be copied. Reject duplicate/unknown keys,
wrong native types and missing fields at every level.

`binding` has exactly `path_flavor` (`posix` or `windows`), `repository`, `catalog`,
`profile_dir`, `profile_descriptor`, `admission`, `settings`, `data_dir`, `control_dir`,
and `root_adapter` (boolean). All paths are canonical absolute strings except
`profile_descriptor`, which is null exactly for root adapter. Ordinary descriptor
is `<profile_dir>/profile.json` and admission `<profile_dir>/admission.json`.
For root adapter profile_dir equals repository, descriptor bytes are synthesized,
and admission is `<repository>/profiles/legacy-root/admission.json`; selected ID
must be legacy, profile '.', directory 'server'. No declaration copy is needed:
full catalog and selected mapping already contain the exact declared paths.

Use PurePosixPath/PureWindowsPath chosen by recorded flavor. Windows absolute paths
have drive-letter roots, no UNC/device paths; compare Windows components casefolded.
POSIX binding equality is case-sensitive; safety overlap/alias checks retain the
existing conservative casefold behavior on both platforms. Reject controls, traversal and path aliases
in canonical recorded bindings,
Windows reserved components/trailing dots/spaces, and noncanonical spelling under
that flavor. Raw catalog declarations retain currently supported syntax, including
relative `../external/settings.json` and absolute paths outside the repository.
Normalize their `.`/`..` components lexically from the recorded repository, not
verifier cwd; compare resulting canonical paths to bindings. This is an archived
syntax/equality check, not evidence that those current filesystem paths are safe.
Fresh capture still checks lexical ancestors for links before resolving, as today.
Verify all recorded bindings, full-catalog control path and selected
mapping resolved backup bases agree after lexical normalization. Archive path names
themselves remain portable POSIX-relative names with case-alias rejection. Paths are
descriptive metadata, not trusted write destinations or live identity records.

`inputs` is sorted by unique placeholder name. Each object has exactly `name`,
`kind`, `environment`, `defaults_complete`; environment is null or a valid variable
name, defaults_complete is boolean. Build one entry per distinct ordinary placeholder
in config lock; exclude catalog-generated entry names and PACK_URL when resource_packs
owns it. `defaults_complete` means every occurrence has a non-null default, regardless
of whether those defaults differ. Kinds and required environment values are:

| Captured settings / occurrence defaults | kind | environment |
| --- | --- | --- |
| Literal settings value | literal | null |
| env:VARIABLE settings value | environment-reference | VARIABLE |
| No settings value; any occurrence lacks default | ambient-required | placeholder name |
| No settings value; all occurrences have defaults | ambient-with-default | placeholder name |

Recompute this exact entry set from captured settings/lock and reject disagreement.
Active explicit env references are always listed, even if a later CLI override would
mask them, because settings resolution is eager. Defaults do not prove no prior
environment/CLI override existed. Record neither resolved values nor secret hashes.

`external_assets` has exactly the following fixed objects; all reference strings
are relative to provenance and must equal the shown literals, avoiding copies of
potentially sensitive URLs/values in metadata:

| Key | Exact object fields/values |
| --- | --- |
| implementation | `status: external`, `reference: tooling.json` |
| python | `status: external`, `reference: tooling.json` |
| java | `status: external`, `reference: profile.json` |
| runtime-artifacts | `status: external`, `reference: runtime.lock.json` |
| resource-packs | `status: conditional-external`, `reference: settings.json` |
| entry-services | `status: not-captured` |

The CLI summarizes these categories rather than declaring dependencies satisfied.
Java major is read from profile. Artifact pins are in runtime.lock; source URLs do
not promise automatic downloads. Disabled pack policy needs no pack; selected/all
declared enabled packs require operator recovery from settings URL/SHA1. Legacy
PACK_URL depends on its input entry and native state. Local packs/ and shared pack
files are not copied. Scene/frpc/HAProxy/TLS inputs remain external host services.

Exact settings and native rendered data can already contain literal secrets;
preserve them under current private permissions. Never read process environment
values for recovery metadata, export them, rotate them, or convert existing literals
to references. Restoring original native bytes and rerendering templates are separate
operations. Unrecorded prior CLI/environment overrides cannot be reconstructed from
unresolved settings; compare any rerender with archived native files before apply.

## 7. Implementation identity without shipping a checkout

`tooling.json` has exactly `schema_version: 1`, `files` (sorted path->SHA256), `manifest_sha256`,
`git_revision` (nullable), `git_match` (`matched`, `modified`, `unavailable`),
`requirements_text`, and `environment` (Python implementation/version and installed
PyYAML version, nullable if unavailable). `environment` has exactly
`python_implementation`, `python_version` (nonempty observed strings), and
`pyyaml_version` (nonempty string or null). `requirements_text` is the exact UTF-8
decoded requirements.txt, retaining line endings and any BOM. Files are exactly all regular files under
`scripts/` ending `.py`, `.sh`, `.cmd`, plus `requirements.txt`. Include scene wrappers;
exclude tests, docs, settings, profiles, .trellis and bytecode. Exact membership and
bytes are authoritative; Git HEAD is only a locator. No checkout is embedded.
Walk with fail-closed traversal errors. Reject symlink/junction directory entries
and linked/hardlinked/special matching files; never silently omit an unsafe entry
and claim exact inventory. Require at least requirements.txt plus
scripts/serverctl.py, scripts/instance_backup.py, scripts/instance_context.py and
scripts/instance_lifecycle.py; no bytecode/temp directory traversal or dynamic
plugin discovery.

Compare recorded file membership/bytes to that commit's corresponding tree, not
the entire worktree status. Unrelated docs/tests/WIP do not make tooling modified;
an additional operational script does. Export or modified tool trees can still
back up, but recovery explicitly requires an independently retained matching copy.
Never present a one-file fallback digest as identity for all implementation files.
Verify UTF-8 re-encoding of requirements_text against its manifest entry. Hash the
files map serialized as UTF-8 JSON sorted keys, compact separators, ensure_ascii=True,
no trailing newline; manifest_sha256 is lowercase64hex. File keys are safe POSIX-relative
names with no case aliases and values lowercase64hex. git_revision is null or a
lowercase40/64hex commit. `matched` requires nonnull revision plus complete tree
membership/byte agreement at capture; `modified` requires nonnull revision and
observed disagreement; `unavailable` requires null when Git/commit comparison cannot
be completed. An archive verifier checks these relations and hashes, not remote Git
availability; the claim of matching is capture evidence. Actual external tooling
can be checked against the map before recovery. A Git-only change with equal files
does not invalidate a frozen tooling identity.

Three checks have different evidence: capture inventories the complete fixed-glob
operational tree; archive verification checks that the recorded manifest's names,
digests, dependency text and relations are internally valid; recovery verifies exact
membership and every hash against the externally supplied tree. The archive alone
cannot prove an omitted source file never existed or that a Git commit's tree matches.
No signature/trust guarantee or source-copy completeness is implied by its checksum.
The recovery recipe uses the same deterministic inventory function on external
tooling, including extra-file rejection, before invoking that tooling.

Freeze tooling identity at owner initialization and compare before each fresh
prepare/manual capture. Fresh standalone operations bind their own process lifetime.
Pass the frozen tooling object through Owner/Services into offline/manual backup
dispatch, including stopped B while A runs; do not let perform_offline_backup recompute
and substitute a new revision. Compare current membership/bytes against that frozen
map before fresh effects. Store tooling.json with generation files, but do not add
owner resurrection from that directory. No loaded-module or installed OS attestation
is promised. Code export/dirty state is a recoverability caveat, not backup refusal;
actual changes after the process freeze are fresh-operation refusal.
Once frozen, outgoing generation snapshots keep that identity. Source updates
require stopped owner/child; status/stop remain usable after drift. Source mutation
during imports is outside a safe update procedure; before/after checks detect observed
changes, not malicious ABA or a filesystem-atomic snapshot. No claim of self-contained
tool recovery without the externally verified bytes.

## 8. Migration and recovery operations

Before upgrading a running deployment, stop and back up using its existing version,
retain the previous implementation, then update tools offline. Core rejects admission1
with migration guidance. No additional production admission-writer CLI is introduced.
Document an explicit manual offline migration procedure:

1. With old tools, validate the original admission/source/platform and review the
   exact reports as the originals supporting it. Missing/stale/uncertain evidence
   requires acceptance review/retesting. Stop owner/child; preserve private verified
   copies of admission1/reports/profile locks and old tools outside active paths.
2. Under deployment/root leases, construct a candidate JSON outside active admission
   with schema_version2. Preserve all other top-level fields and ten category paths;
   replace each string with path plus hash of its exact reviewed report bytes.
   Recheck old admission/locks/reports have not changed. Do not fix stale source hashes.
3. Review the candidate diff, install with same-filesystem atomic replacement, then
   run read-only profile/admission validation with new tools before any process start
   or backup. On validation failure restore the saved admission bytes while still
   offline; leave source/report/native data untouched. Keep old files for rollback.

The operator or authorized maintenance agent performs these bounded steps; the
implementation supplies a documented tested recipe using existing primitives,
not a historical decoder in core. Schema1 has no report hashes, so unchanged report
history is a review judgement, never inferred by hashing today's files. Current main
has no admission and is ineligible; migration cannot create its missing evidence.

For recovery, verify snapshot first, obtain tooling matching its manifest, supply
runtime/artifacts/secrets, then prepare a stopped destination. Preserve archived
deployment.json untouched as evidence. When other declared instances' files are
unavailable, derive a separate selected-only working catalog: retain deployment UUID,
selected ID and shared entry/policy/timeouts, set default to selected ID, remove other
declarations, review destination paths/backup disks. `load_deployment` otherwise
requires the other profiles/settings even if those instances will not be started.

Restore profile/locks/settings/templates and each evidence path from captured bytes;
review catalog path mapping. Restore data only to the intended stopped instance.
Same surviving root retains its identity marker; never overwrite it with archived
control state. Lost or relocated roots require explicit offline adoption/path review;
do not auto-rebind, restore PID/IPC/leases or run simultaneous copies of one identity.
Retained reports prove prior acceptance, not acceptance of a new platform/host.
Perform required config/runtime/readiness/client checks before reopening service.

## 9. Validation and rollback

Test exact byte roundtrip with multiple catalog entries, one shared evidence report,
env references and a selected-only reconstruction while every original source path
is absent. Corrupt/missing/extra/case-aliased report and source bytes, report changes
during fresh capture, settings/catalog drift and tooling changes must be observable
failures without COMPLETE. Frozen generation sources must survive later disk edits.

Verify archives on a different path flavor without opening recorded disks or secrets.
Check conditional external requirements, PACK_URL/entry suppression, literal-secret
non-disclosure in outputs, dependency manifest checks, and no claims of startup success.
Exercise old3 standalone verification and current4 keep/freshness separation.
Windows lease/ACL paths and Linux lease behavior both require applicable verification.
Include root-adapter synthesized descriptor/admission placement, supported external
`..` declarations, unsafe tooling inventory paths and stopped-B manual backup under
an owner whose source tree changed after its tooling identity was frozen.

Rollback stops updated owners before returning to retained old tooling and admission1;
do not downgrade or rewrite layout4 archives. Old tools leave unknown archives alone.
No migration step changes worlds, settings values, catalog identity or runtime pins.
