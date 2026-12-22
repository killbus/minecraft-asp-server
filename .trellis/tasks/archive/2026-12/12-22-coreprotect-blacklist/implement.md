# Implement — trimmed CoreProtect blacklist

## Paseo Agent Profiles loop

This task runs through the Paseo Agent Profiles loop in workspace
`wks_7278e58d3223afc3` (local checkout, branch `main`, base commit
`5340fb0b27e9f17e73db8d77c69809f768d09c32`).

- Gate 1 (Design): Paseo `Design Reviewer` reads `prd.md`, `design.md`,
  `research/`, and the backend specs, then writes
  `review/design-findings.json`. If blocking findings exist, `Design Reviser`
  makes the minimal `design.md` correction and the same reviewer reruns until
  `verdict=PASS, done=true`. The main agent then writes `approval.md` with
  `design_sha256` and `prd_sha256`.
- Gate 2 (Code): after `task.py start`, Paseo `Implementer` implements the
  scoped files and writes `review/responses.json`. The main agent verifies
  `design_sha256` and runs the focused tests, then Paseo `Reviewer` writes
  `review/findings.json`. Findings go back to `Implementer` and the reviewer
  reruns until `verdict=PASS, done=true`.
- Phase 3 (main agent after Gate 2 PASS): update
  `.trellis/spec/backend/plugin-integration.md`, rerun validation, present
  the commit plan, and archive the task.

Review artifacts live under `review/` (`design-findings.json`,
`findings.json`, `responses.json`, prompt records).

## Checklist

1. Build the trimmed `blacklist.txt` from `.tmp/CoreProtect-Blacklist/blacklist.txt`
   (upstream `74f0f65`) using the PRD R2 trim rules; add the `;` provenance
   header and deduplicate.
2. Write it to
   `baselines/paper-26-2-b135/config/plugins/CoreProtect/blacklist.txt`.
3. Add the `plugins/CoreProtect/blacklist.txt` entry to
   `baselines/paper-26-2-b135/config.lock.json` with the exact SHA-256,
   `class: "source"`, and `placeholders: []`.
4. Add `tests/test_coreprotect_blacklist.py` covering manifest integrity and
   the trim-policy invariants.
5. Update `docs/INSTANCE-SOP.md` (operator section).
6. Phase 3 (main agent): update
   `.trellis/spec/backend/plugin-integration.md` (provenance and review
   trigger).
7. Run validation:
   - `python -B -m unittest tests.test_coreprotect_blacklist -v`
   - `python -B -m unittest tests.test_apply_config -v`
8. Review `git diff`; commit as one coherent change.

## Validation notes

- Existing `RepositoryConfigTests` renders the real baseline; it must stay
  green with the new manifest entry.
- Do not run `apply_config.py` against `instances/`; deployment-local profiles
  are out of scope.
- No network access is needed during implementation; the upstream snapshot is
  available under `.tmp/CoreProtect-Blacklist/` (gitignored).
- Implementer scope: `baselines/paper-26-2-b135/config/**`,
  `baselines/paper-26-2-b135/config.lock.json`,
  `tests/test_coreprotect_blacklist.py`, and `docs/INSTANCE-SOP.md`. Task
  artifacts and `.trellis/spec/**` are read-only during Gate 2.

## Rollback points

- Single commit; revert it to restore the previous baseline.
