# Independent design review: entry configuration source

- Date: 2026-11-28
- Reviewer: `entry_design_review` (`trellis-check` sub-agent)
- Task: `11-28-entry-config-source`
- Source baseline: `4acafb3`
- Scope: planning artifacts and tracked source only; no implementation, runtime
  tests, actual host settings/data, native acceptance or admission changes.
- Final verdict: **PASS after two planning corrections**. Implementation remains
  subject to the user's subsequent approval of the final planning summary.

## Findings (fixed in planning)

### DR1 — Establish the source baseline before waiting for the writer lease

- Severity: P2; material source-coherency contract gap.
- Original location: `design.md` section 5 steps 2-3 and PRD AC7.
- Issue: the original sequence selected a context, acquired the root lease, and
  only then captured manifest/template fingerprints. AC7 promised to refuse
  changes during selection/planning. A consistent lock/template edit before
  acquisition would instead become the accepted post-lease baseline.
- Evidence: `InstanceContext` in `scripts/instance_context.py:218` stores profile
  descriptor bytes/digest and decoded settings, but not runtime/config-lock or
  template bytes/digests. `validate_sources()` at line 548 compares descriptor,
  settings and catalog-derived state; it does not compare lock/template bytes.
  `offline_writer()` in `scripts/instance_guard.py:144` compares identity and
  selected declaration after acquiring the lease, which cannot detect this
  specific consistent source edit.
- Parent correction: design section 5 now captures both locks, template bytes
  and membership, catalog/settings and optional descriptor before the lease;
  rechecks capture completion; compares the original snapshot with the fresh
  guarded selection; and forbids silently refreshing the baseline. AC7 now
  defines the first-observed boundary rather than claiming knowledge of changes
  before a source was first read. The implementation plan and regression matrix
  require the same pre/post-lease comparison.
- Re-review: resolved. The revised guarantee is testable without claiming an
  atomic transaction with independent source editors.

### DR2 — Define the candidate fixture's generation boundary explicitly

- Severity: P2; implementation boundary clarification needed before handoff.
- Original location: `design.md` section 6 and `implement.md` section 3.
- Issue: “explicit shared generation” did not identify how a prepared candidate
  fixture would invoke rendering without using the production CLI's repository
  selector or introducing a new production guard escape.
- Evidence: `scripts/apply_config.py:321` derives its repository from the script
  location. `tests/test_native_instance_acceptance.py:30` prepares scratch
  profiles/catalogs/data without a copied script checkout; lines 59-65 currently
  patch installed native bytes and repeat the advertised settings value.
  `load_candidate()` in `tests/native_instance_acceptance.py:198` owns explicit
  authorization and source/scratch isolation. Its `CandidateDeployment.select`
  at line 170 can return the validated declaration with `for_start=False`,
  before installed semantic/runtime/admission gates.
- Parent correction: design section 6 now specifies an internal no-write builder
  accepting validated context, captured sources and environment. Fixture setup
  first validates authorized candidate isolation and selection, then invokes the
  builder and a separate scratch-only fixture writer. This adds no operator
  command, repository override or production guard bypass. Candidate runtime
  check/prepare/start remains read-only with respect to configuration generation.
  Shared capture revalidation uses the candidate's declared context/catalog.
- Re-review: resolved. The existing candidate authorization, independence and
  installed runtime checks remain separate from fixture generation.

The parent owns and made these design/PRD/plan corrections. This reviewer changed
only this review record.

## Findings (not fixed)

None. No remaining material correctness issue or blocking product decision was
found in the reviewed planning contract. No optional scope expansion is required.

## Verified design boundaries

- The four generated fields match `paper_profile.py`'s native contract. Java and
  Geyser bind compatibility remains profile-owned; media generation is explicit
  while installed zero-shorthand equivalence remains supported. No endpoint
  parser or fixture result is represented as new native/version support.
- Exact token declarations, occurrence and effective-slot checks cover comment
  tokens, misplaced/defaulted inputs and Properties shadowing. Complete rendered
  semantic evaluation precedes publication. Parser extraction preserves existing
  Properties semantics and strict YAML protections without weakening installed
  admission/runtime checks.
- Shared settings rejection and render-only CLI/environment rejection establish
  one owner before secret resolution. Ordinary inputs and pack policy retain
  their behavior; narrow status/stop remains usable during migration.
- Selected and raw modes share declaration-bound rendering. Original-checkout
  binding, root leases, stopped-B preparation and no implicit application at
  startup remain explicit. Artifact mode is deliberate catalog-independent,
  read-only byte comparison with no reserved inputs or operational claim, not a
  fallback or a claim that the target is outside every declared root.
- Preview, source-capture and publication guarantees distinguish no native
  replacement from lease/control-file creation. Per-file replacement and later
  failures are described as potentially partial, with explicit reapplication;
  the design does not promise bundle rollback or a source-editor transaction.
- Config-lock changes invalidate admission through
  `scripts/instance_context.py:514`; current backup capture also validates
  admission at `scripts/instance_backup.py:212`. The prior-release stop/backup
  order and matched-set rollback therefore match actual gates.
- Current layout3 already captures entry (`instance_backup.py:232` onward) and
  verifies archived provenance by envelope/hashes without the current settings
  decoder (`verify_snapshot()`'s provenance checks). Preserving old settings as
  captured evidence needs no core legacy fallback or layout bump. Candidate
  `_capture()` currently omits entry (`tests/native_instance_acceptance.py:251`);
  the planned addition retains its separate evidence label and no-admission
  boundary.
- AC1-AC10 and the implementation matrix cover the meaningful changed behavior,
  migration, source races, candidate isolation and existing regression boundaries.
  Executable specs are scheduled to update with approved implementation, rather
  than claiming the proposal is already active behavior.

## Verification

- Task context validation: **PASS**; `task.py validate` accepted 8 implement
  entries and 9 check entries.
- Planning document whitespace and referenced-context existence: **PASS**.
- Lint: **not applicable to product code in this planning-only review**; no
  product files changed and no configured project lint command was found.
- TypeCheck: **not applicable**; no implementation or typed interface changed.
- Tests: **not run**, as explicitly scoped. Windows runtime tests remain paused;
  Linux implementation tests and separate native acceptance are future gates.
- No product code, live executable spec, real configuration, source/candidate
  control state, backup history or admission was modified by this review.
