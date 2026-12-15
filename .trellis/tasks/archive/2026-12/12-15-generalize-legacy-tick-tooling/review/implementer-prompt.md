# Implementer Run — Generalized Legacy Tick Tooling

You are running on Windows in `D:\Repositories\minecraft-asp-server`.
- `TASK_PATH` = `.trellis/tasks/12-15-generalize-legacy-tick-tooling`
- `BASE_COMMIT` = `0bae9a19c6644d23603513148114347cdd5074c8`

## Role

You are the Implementer for the design → implement → review loop. Implement
only the code and tests required by the locked design. Do not act as design
owner, reviewer, or release approver.

## Read-only inputs

- `.trellis/tasks/12-15-generalize-legacy-tick-tooling/prd.md`
- `.trellis/tasks/12-15-generalize-legacy-tick-tooling/design.md`
- `.trellis/tasks/12-15-generalize-legacy-tick-tooling/implement.md`
- `.trellis/tasks/12-15-generalize-legacy-tick-tooling/approval.md`
- `.trellis/tasks/12-15-trials-migration-asset-boundaries/design.md`
- `.trellis/spec/backend/index.md`
- `.trellis/spec/backend/single-world-start.md`
- `.trellis/spec/backend/python-entry-environment.md`
- `.trellis/tasks/12-15-generalize-legacy-tick-tooling/review/findings.json`
  when it exists.

The read-only task artifacts, `.trellis/spec/`, `instances/`, `artifacts/`,
`.tmp/`, and unrelated dirty files must not be modified.

## Implementation scope

You may modify only:

- `scripts/migrate_legacy_block_ticks.py`
- `tests/test_migrate_legacy_block_ticks.py`
- files under `.trellis/tasks/12-15-generalize-legacy-tick-tooling/review/`

Implement `design.md` sections §3–§5.2:

1. Remove Trials-specific source archive, source hash, and `trials_arrival`
   defaults/destinations.
2. Require explicit `--source-sha256` and `--datapack-name`.
3. Validate the datapack name as one safe path segment before source reading
   or output staging.
4. Thread the explicit datapack name through the transform and report.
5. Preserve all existing migration semantics and safety behavior.
6. Update tests to neutral fixtures and add explicit-input/invalid-name tests.

Do not perform the Phase 3 spec, SOP, or historical verification record
updates; the main agent owns those after code review.

## Mechanical checks

Run:

```text
python -m unittest tests.test_migrate_legacy_block_ticks -v
ruff check scripts/migrate_legacy_block_ticks.py tests/test_migrate_legacy_block_ticks.py
```

If a check finds a real issue in your scope, fix it and rerun. Do not modify
unrelated tests or production state to make checks pass.

## Findings loop

If `review/findings.json` exists, inspect every blocking finding and record one
of `ACCEPTED`, `REBUTTED`, or `SPEC_CONFLICT` in
`review/responses.json`. A rebuttal must provide reachable code evidence or a
specific `design.md` clause; test passage alone is not a rebuttal. If a fix
would require changing a read-only artifact, write `review/spec-gap.md` and
stop that part.

Write `review/responses.json` with:

```json
{
  "round": 1,
  "scope_summary": "",
  "changes": [{"file": "", "intent": "", "spec_clause": "design.md §x"}],
  "test_notes": "",
  "finding_responses": []
}
```

Do not commit, push, merge, move artifacts, copy the datapack, or touch
`instances/trials`. Final reply should be a short progress summary only.
