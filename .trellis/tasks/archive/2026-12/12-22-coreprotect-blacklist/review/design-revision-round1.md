# Design Revision — Round 1 (G1)

Blocked finding resolved, minimal edits only in `design.md`:

- **G1 (D6)** — `tests/test_apply_config.py` added to §1 in-scope module list
  with the single responsibility of being re-run and staying green with the
  new manifest entry (traced to PRD acceptance criterion 2). An explicit
  acceptance statement was appended to §6: the existing round-trip test
  (`RepositoryConfigTests` against the real baseline) must be re-run and pass
  unchanged after the manifest entry is added; it fails on an unregistered or
  hash-mismatched entry, making the criterion mechanically falsifiable.

No changes to `prd.md`, specs, or source. No new assumptions introduced —
both additions restate the PRD criterion and facts verified against baseline
`5340fb0` (file exists; `RepositoryConfigTests` renders the real baseline).
Findings from `assumptions_for_human_review` left untouched for human review.
