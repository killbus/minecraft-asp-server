# Orchestrator Notes

## Reviewer R1

- Verdict: `PASS`
- Blocking findings: none
- Follow-ups recorded by the reviewer:
  - pre-existing `tests/test_instance_backup.py:86` `backup.timezone.utc`
    failure, unrelated to this task;
  - stale ignored `profiles/paper-26-2-b135/` copy (26 config entries, 9 runtime
    artifacts) versus the baseline (30 config entries, 12 runtime artifacts).

## Post-review documentation corrections (orchestrator, docs-only)

Independent verification after the PASS found two defects in the new
GriefPrevention section of `docs/INSTANCE-SOP.md`. Both were fixed in place and
re-verified:

1. The verify command used `verify_runtime.py --instance trials`, but the script
   accepts only `--lock` and `--server-dir`. Changed to
   `python -B scripts/verify_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/trials`.
2. The policy table listed `GriefPrevention.Claims.BlocksAccruedPerHour` and
   `GriefPrevention.Claims.MaxAccruedBlocks` as template keys. The template uses
   the YAML keys `Claim Blocks Accrued Per Hour.Default` and
   `Max Accrued Claim Blocks.Default`; the table now matches the template.

## Re-verification after the corrections

- `python -B scripts/verify_runtime.py --help` shows only `--lock` and
  `--server-dir`.
- `python -B -m unittest tests.test_apply_config -q`: 42 tests, OK.
- `python -B -m unittest discover -s tests -p test_verify_runtime.py -q`:
  38 tests, OK.
- `python -B -m unittest discover -s tests -p test_install_runtime.py -q`:
  12 tests, OK.
- `config.lock.json`: 30 entries, zero SHA-256 mismatches; the pinned
  GriefPrevention artifact is 16.18.7 at
  `plugins/GriefPrevention-16.18.7.jar`.
- `docs/ASP-SOP.md`: unchanged.
- `git diff --check` reports CRLF trailing whitespace on modified lines in
  `config.lock.json`; `git ls-files --eol` reports `i/crlf w/crlf` for that
  file, so this is the file's existing line-ending condition, not a new
  whitespace defect. The file was not converted to avoid a whole-file diff.

## Phase 3.3

Added the path-depth gotcha to
`.trellis/spec/backend/plugin-integration.md`: `plugins/<plugin>/<file>` is
three components and classifies as source; generated paths must be added
explicitly to `INSTANCE_PLUGIN_PATHS` rather than widening the rule by file
extension or plugin name.

## Commit status

Not committed. Phase 3.4 waits for explicit user approval.
