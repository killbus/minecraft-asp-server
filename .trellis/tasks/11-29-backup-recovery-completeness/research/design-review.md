# Design review: backup recovery completeness

- Date: 2026-11-29
- Task: `.trellis/tasks/11-29-backup-recovery-completeness`
- Role: independent Trellis check agent; design review only.
- Reviewed: `prd.md`, `design.md`, `implement.md`, curated `check.jsonl` specs,
  `research/backup-recovery-audit.md`, and the concrete source paths cited below.
- Result: **PASS after design corrections.** No unresolved blocker, major or minor
  finding remains in the reviewed proposal. Implementation still requires the
  user's approval; this review does not authorize runtime admission or deployment.

## Findings resolved during review

### D1 — Major: recovery metadata and path bindings were underspecified

Initial `design.md` section 6 named recovery concepts but did not define nested
fields, path flavor, conditional nulls or a deterministic root-adapter mapping.
An implementer would have had to invent an externally retained format. The root
adapter is especially material: `scripts/instance_context.py:340` synthesizes its
descriptor and places admission at `profiles/legacy-root/admission.json`, while
an ordinary profile uses its own `admission.json`.

Resolved by the parent in `design.md:138` (section 6): exact `binding`, `inputs`
and `external_assets` schemas; required `path_flavor`; descriptor null only for
root adapter; fixed ordinary/root admission locations; fixed selected-instance
scope and duplicate/unknown/type refusals. Original declaration strings remain
in the archived catalog, avoiding a redundant second declaration record.

### D2 — Major: existing report exclusions did not cover the full deployment

Initial section 4 said to retain existing protected-path constraints. Existing
`scripts/instance_context.py:558` excludes the selected data/settings and shared
control/settings/generated paths, but does not exclude another instance's data
or settings. Blindly using `context.protected_paths` would instead reject the
intended profile evidence directory because that tuple contains all `profiles/`.

Resolved in `design.md:61` (section 4): exclude every declared data/settings root,
control/settings/generated paths and every locked config tree; allow the profile
evidence directory. Apply the corresponding lexical checks to archived data
without opening recorded paths. Report hashes bind original bytes; shared paths
and content deduplication are explicit and do not manufacture acceptance.

### D3 — Major: input classification and output disclosure needed exact rules

Initial section 6 allowed optional default availability without specifying a
placeholder repeated across templates with mixed defaults. Existing
`scripts/apply_config.py:187` resolves settings environment references eagerly;
`scripts/apply_config.py:205` applies ordinary precedence and per-occurrence
defaults. A later CLI override therefore does not remove the eager reference
requirement. Raw URLs and source values also need not be safe diagnostic output.

Resolved in `design.md:138` (section 6): one sorted entry per ordinary placeholder;
four fixed kinds; exact environment/null rules; `defaults_complete` means all
occurrences have non-null defaults; exact recomputation from captured bytes;
catalog entry and policy-managed PACK_URL exclusion. External asset records use
fixed archive references instead of duplicating values. `design.md:101` (section
5) restricts both plain and JSON CLI output and refusal diagnostics, including
URLs/query strings, defaults, argv, settings and report content. No environment
secret read or implicit literal-secret conversion is introduced.

### D4 — Major: tooling identity needed deterministic and honest verification

Initial section 7 lacked exact nested environment fields, digest serialization
and Git-state relations. A manifest without embedded checkout bytes cannot
independently prove its own original membership or a remote Git tree's content.
Existing `scripts/instance_lifecycle.py:102` can identify dirty source as HEAD or
fall back to hashing one file, so retaining that behavior would leave R4 open.

Resolved in `design.md:218` (section 7): exact versioned schema, canonical files
map serialization, lowercase hashes, Git-state/null relations, dependency-text
byte binding and declared operational membership. Capture inventory, archive
consistency and verification of externally supplied tooling are separate checks.
Dirty/export source is valid backup evidence with an external recovery requirement;
checksums are not presented as signatures or embedded tool availability.

### D5 — Major: owner tooling freeze had to reach stopped-instance manual backup

A guard applied only to `Services.prepare` would miss `Owner._backup` calling
`perform_offline_backup` directly (`scripts/instance_lifecycle.py:413`,
`scripts/backup_instance.py:37`). That path currently recomputes implementation
identity and could label an old imported process with newly installed disk code.

Resolved in `design.md:263`: freeze once for the owner/process, pass that object
through Owner/Services and manual backup, including stopped B while A runs;
compare current membership/bytes before fresh effects. Outgoing snapshots retain
the original generation identity. Status/stop remain usable after drift, source
updates require stopped owners/children, and generation files do not acquire an
unrequested owner-resurrection feature. `implement.md:57` includes the stopped-B
case in the required matrix.

### D6 — Major: the proposed admission writer added an unnecessary mutation API

Initial section 8 proposed a preview/write/reviewed migration CLI without enough
rules for backup placement, collisions, preview lease effects or publication.
`scripts/instance_process.py:74` shows that acquiring a lease may create paths,
which would conflict with a blanket write-free preview claim. No existing
production admission issuer needs to be replaced in this task.

Resolved in `design.md:278` (section 8) and `implement.md:21`: remove the new
production writer CLI and deliver a documented, tested, reviewed offline recipe
using the existing lease/private-copy/atomic-replacement primitives. Preserve
original source bindings and category paths, verify old evidence first, hold
leases through replacement, and retain originals for rollback. Core has no
schema1 historical decoder or missing-admission synthesis. This is a useful
reduction in scope, not a loss of the required migration path.

### D7 — Minor: canonical binding rules must not reject valid raw declarations

The first revised section 6 rejected traversal without distinguishing canonical
archive bindings from raw catalog declarations. Existing `_path`
(`scripts/instance_context.py:75`) supports relative `../external/...` paths after
checking lexical ancestors. POSIX equality and conservative safety overlap also
have different case rules (`scripts/instance_context.py:90`).

Resolved in `design.md:155`: canonical recorded paths reject traversal/aliases;
raw declarations retain supported relative/absolute syntax and normalize using
the recorded flavor. POSIX binding equality is case-sensitive; safety overlap
retains conservative casefold behavior. Archive normalization never probes the
current host. `implement.md:55` covers external relative declarations and the
root-adapter admission placement.

### D8 — Minor: unsafe tooling traversal cannot silently reduce membership

The first revised tooling inventory described regular files without explicitly
stating the disposition of linked directories and matching nonregular files.
Silently omitting them would undermine its exact-membership claim.

Resolved in `design.md:218` (section 7): fail closed on traversal errors,
symlink/junction directories and linked/hardlinked/special matching files; require
the named operational entrypoints and dependency file. `implement.md:57` adds
these safety cases to the test matrix.

## Findings not fixed

None. The parent made the design corrections; this reviewer changed only this
review record. No product source, operational profile or deployment was changed.

## Scope and acceptance assessment

Layout4/current-only core plus standalone historical layout3 verification matches
the existing historical boundary and the user's request. Old layout3 cannot
satisfy new freshness or be pruned as layout4. Namespace identity, private
permissions, completion-last publication, stopped native copying, independent
mirror outcomes and current topology checks remain required.

One frozen full catalog is sufficient. A separate snapshot-time catalog, generic
external-service registry, automatic restore, encryption subsystem and embedded
checkout are unnecessary. Full catalog preservation does not imply other-instance
backup coverage. The selected-only working catalog procedure addresses the actual
all-declarations load behavior in `scripts/instance_context.py:430` while retaining
the complete original catalog as evidence.

The source-loss fixture is the appropriate implementation acceptance check: it
must reconstruct selected source/report bytes without original paths, verify
external tooling membership, and exercise selected-only catalog use. Synthetic
config/runtime checks do not confer gameplay admission. Current main's missing
admission remains a stated limitation and does not block approval of this design.

The revised design is implementable without inventing material retained schemas,
secret semantics, lifecycle ownership rules or migration authority. Subsequent
code review must verify these contracts on real code paths rather than assuming
the prose or an outer checksum establishes them.

## Verification

- Design/spec/source consistency: PASS after re-reading the corrected artifacts.
- Lint: not applicable; design-only review, no product implementation executed.
- TypeCheck: not applicable; no source changes.
- Tests: not run in this planning review. Implementation tests and applicable
  Linux/Windows evidence are specified in `implement.md`; native acceptance is
  explicitly separate.
- Reviewer ownership: only `research/design-review.md` was written. Existing
  unrelated task/test/Windows/Create changes were preserved.
