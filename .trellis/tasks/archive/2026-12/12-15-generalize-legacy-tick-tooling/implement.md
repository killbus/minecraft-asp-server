# Execution Plan: Generalized Legacy Tick Migration Tooling

## Preconditions

- The design in `design.md` is locked by `approval.md` with matching
  `design_sha256`.
- The user has approved the final planning summary for this task.
- `task.py start` has marked this task `in_progress`.
- `implement.jsonl` and `check.jsonl` contain real context entries.

## Phase 2: Implementation

Use the Paseo Implementer profile for code and test changes. The implementer
must treat `prd.md`, `design.md`, `implement.md`, `approval.md`, and
`.trellis/spec/` as read-only and must not commit.

1. Generalize `scripts/migrate_legacy_block_ticks.py`.
   - Remove `SOURCE_ARCHIVE`, `SOURCE_SHA256`, and all Trials-specific
     `trials_arrival` default/destination literals.
   - Require `--source-sha256` and `--datapack-name` for both `check` and
     `migrate`.
   - Validate `--datapack-name` as one safe path segment before source reading
     or output staging.
   - Thread the validated name through `process_source`, `report_document`,
     `run`, and the report destination.
   - Keep the existing NBT, mapping, stale-tick, atomic staging, and
     no-overwrite behavior unchanged.
2. Update `tests/test_migrate_legacy_block_ticks.py`.
   - Replace the `trials_arrival` fixture with a neutral explicit name.
   - Pass the explicit datapack name in all commands.
   - Add parser and unsafe-name tests.
   - Keep all existing transformation and path-safety assertions.
## Mechanical Validation

Run from the repository root:

```text
python -m unittest tests.test_migrate_legacy_block_ticks -v
ruff check scripts/migrate_legacy_block_ticks.py tests/test_migrate_legacy_block_ticks.py
python ./.trellis/scripts/task.py validate .trellis/tasks/12-15-generalize-legacy-tick-tooling
```

Then inspect the task-scoped Git status and confirm that no `artifacts/`,
`instances/`, `.tmp/`, world directory, ZIP, datapack, JAR, or full manifest is
staged or added.

## Paseo Code Review Gate

After implementation:

1. Dispatch the Paseo Reviewer profile with the task path and `approval.md`.
2. Reviewer writes `review/findings.json`.
3. If findings exist, dispatch the Implementer to answer/fix only the scoped
   findings; rerun the Reviewer.
4. Require `verdict=PASS`, `done=true`, and no blocking findings before
   finishing.

The Reviewer is read-only and must not modify source, tests, specs, artifacts,
or production state.

## Phase 3 Documentation (Main Agent After Code Review)

After the code Reviewer passes, the main agent performs the documentation
steps that are outside the Implementer's read-only `.trellis/spec/` boundary:

1. Add `.trellis/spec/backend/world-tick-migration.md` and add its active row
   to `.trellis/spec/backend/index.md`.
2. Add the concise migration section to `docs/SINGLE-WORLD-SOP.md`.
3. Correct the historical tool-hash sentence in
   `.trellis/tasks/12-15-trials-v11-legacy-tick-migration/verification.md`.
   Do not modify the existing artifact or its manifest.

## Rollback and Safety

- Revert only the generalized CLI, tests, spec, SOP, and historical-record
  clarification if validation fails.
- Do not delete or rewrite `artifacts/trials-v11-clean-20261215/`.
- Do not touch `instances/trials/`, `.tmp/` evidence, or the source archive.
- Do not perform a production cutover; that remains a separate approved
  operation.
