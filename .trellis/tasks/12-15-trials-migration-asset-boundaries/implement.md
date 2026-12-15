# Execution Plan: Trials Migration Asset Boundaries

## Task Shape

This task is design-only. Its deliverable is a locked ownership boundary for
the Trials v1.1 migration assets. Source-code changes, artifact moves,
commits, and production cutover are explicitly out of scope.

## Phase 1: Design Convergence

1. Keep `prd.md` focused on requirements, confirmed facts, and testable
   acceptance criteria.
2. Maintain the asset inventory evidence and keep `design.md` traceable to the
   PRD and repository evidence.
3. Run the Paseo Design Reviewer profile on `prd.md` and `design.md`.
   - Reviewer writes `review/design-findings.json`.
   - Only `verdict=PASS` with `done=true` closes the design gate.
4. If the reviewer reports blocking findings, run the Paseo Design Reviser
   profile to make the minimal design correction, then re-run the same
   reviewer for the next round.
5. After the design gate passes, present the final planning summary to the
   user. Do not write `approval.md` or run `task.py start` until the user
   explicitly approves that summary.

## Ownership Gate

Before the design is considered locked, verify:

- migration mechanics and tests are the only code assets proposed for Git;
- the migration CLI contract has no Trials-specific defaults;
- the durable spec has the stable home
  `.trellis/spec/backend/world-tick-migration.md` and an index entry;
- `docs/SINGLE-WORLD-SOP.md` is the operator-facing home, not a duplicate of
  the normative spec;
- `trials_arrival` remains operator content and is passed by explicit path;
- world directories, ZIPs, full manifests, checksums, raw reports, validator
  JARs, and scratch worlds remain external;
- the repository release record contains references and hashes only.

## Validation for This Design Task

- Read `prd.md` and `design.md` top to bottom; confirm every PRD acceptance
  criterion maps to a design section.
- Confirm no source, test, artifact, datapack, or production path was changed by
  this task.
- Confirm the design has no unresolved blocking open questions.
- Confirm the Paseo design findings file exists and ends with
  `verdict=PASS, done=true`.
- Present the final planning summary and wait for explicit user approval.

## Follow-Up Implementation Checklist (Not This Task)

If the user later approves implementation in a separate task:

1. Generalize `scripts/migrate_legacy_block_ticks.py`:
   - remove `SOURCE_ARCHIVE`, Trials-specific `SOURCE_SHA256`, and fixed
     `trials_arrival` destination/defaults;
   - require explicit `--source-zip`, `--source-sha256`, `--datapack`,
     `--datapack-name`, and output/report arguments as defined in
     `design.md §5.1`;
   - keep the existing strict NBT, mapping, stale-tick, path, and atomic
     staging behavior;
   - reject overlap, unsafe names, mismatches, and existing outputs.
2. Update `tests/test_migrate_legacy_block_ticks.py` to use neutral fixture
   names and add coverage for the explicit CLI policy and unsafe inputs.
3. Create `.trellis/spec/backend/world-tick-migration.md` from the durable
   contract in `design.md §6.1` and add it to
   `.trellis/spec/backend/index.md`.
4. Add the concise operator-facing section to
   `docs/SINGLE-WORLD-SOP.md` under the save-preparation guidance; do not
   duplicate the full NBT specification.
5. Create or update only the small release/verification record described in
   `design.md §6.3`; do not add world files, ZIPs, full manifests, raw logs,
   datapacks, or JARs.
6. Run the focused migration tests and the repository test suite according to
   the implementation task's review gate.
7. Roll back only the code/tests/spec change if validation fails; do not touch
   the source archive, operator content, or production instance.

## Risk and Rollback Points

- Highest-risk change is changing the migration CLI from implicit Trials
  defaults to explicit arguments. The risk is operational invocation error,
  not data loss: the tool must fail closed before writing output.
- Second risk is accidentally committing generated evidence. The `.gitignore`
  policy deliberately excludes `artifacts/`, `.tmp/`, `instances/`, and
  `*.jar`; the implementation review must verify that boundary remains intact.
- Rollback is limited to reverting the future code/test/spec change. The
  existing `artifacts/trials-v11-clean-20261215/` bundle and the untouched source
  archive remain independent.
