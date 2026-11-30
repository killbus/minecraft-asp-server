# Design Revision Log

- Round: 1
- Findings source: `.trellis/tasks/11-30-native-direct-jvm-launcher/review/design-findings.json`
- Verdict before revision: FAIL — D8 gap (`G1`)

## Resolution

- **G1 — D8 test inventory**: Added `tests/test_removed_admission.py`, `tests/test_apply_config.py`, and `tests/fixtures/instance_process_helper.py` to `design.md` §8.
  - Sourced from PRD R7 / AC8 and baseline `e99f184f328aaaf19af14174181cee99e51487a5` references in the named tests and fixture.
  - `test_removed_admission.py`: replaces `Services().revalidate`, removes retired `start` / `switch` CLI cases, and aligns imports with the stateless contracts.
  - `test_apply_config.py`: replaces deleted foreign-process/child-evidence assertions with lease-only behavior and removes the obsolete incomplete-`launch.json` refusal expectation.
  - `instance_process_helper.py`: deletes obsolete `owner` / `lifecycle_owner` harness modes; any retained disposable-child mode must not depend on deleted owner/process primitives.
- No `open-questions.md` is needed: the PRD and baseline provide enough evidence for the minimal revision.

## Verification Scope

- Read-only checks confirmed the finding's baseline symbol references and the final §8 additions.
- No source, PRD, or `.trellis/spec/` files were modified.
