# Independent implementation review

Date: 2026-11-29. Reviewer: dispatched `trellis-check` agent. Scope: every changed
or new implementation, test, guide and executable spec in the isolated
`feat/backup-recovery-completeness` worktree, against the approved PRD/design and
execution plan. Review did not access production, start Java, stage or commit.

## Findings fixed

1. **Archived report exclusions differed from live admission.**
   `backup_recovery.validate_catalog` originally excluded data/settings/config
   trees but omitted the selected descriptor, admission and lock files. A
   hash-consistent archive using `profiles/paper/profile.json` as every report
   passed, although live admission rejects that source. Added the selected
   source exclusions for ordinary/root profiles and regression coverage for
   descriptor, runtime lock, config lock and admission aliases.
2. **Valid uppercase config digests were refused by layout4.**
   Live profile validation accepts uppercase SHA-256 in config locks using
   lowercase comparison. The new archive validator required lowercase, preventing
   backup of an otherwise valid admitted bundle. Normalize only the comparison;
   preserve exact archived lock/admission bytes. A regression updates admission's
   lock binding and verifies the valid uppercase lock.
3. **Windows historical executable-extension payloads were falsely refused.**
   A valid historical layout3 with `data/world/script.cmd` failed because Windows
   path stat infers execute bits from the filename, whereas descriptor stat does
   not. The standalone verifier now bridges those bits only between APIs and
   retains complete before/after mode comparison within each API, alongside
   identity/link-count/size/mtime and the existing birthtime/ctime checks. Added
   a real `.cmd` payload regression. Historical verification remains stdlib-only.
4. **Frozen generation coverage did not exercise new reports/tooling.**
   Extended the existing real snapshot test to edit report and tooling bytes
   after capture, then change only the live backup policy. It checks that the
   outgoing snapshot retains original full catalog, admission, reports, tooling
   and implementation identity while fresh revalidation refuses.

The main session separately resolved stale single-world format documentation and
the credential-guidance wording. The admission/tooling implementer resolved the
equivalent Windows `.cmd` stat mismatch in `read_regular_bytes`, with a same-API
mode-change regression; this reviewer checked that fix and its retained guards.

## Scope checks

- Followed source bytes through admission capture, bounded deduplicated reports,
  full catalog capture, recovery metadata, immutable provenance, publication and
  current verification. Catalog/path validation is lexical under recorded flavor.
- Checked owner initialization, fresh preparation/manual calls and stopped-B
  dispatch carry frozen tooling; outgoing snapshots preserve their original bytes.
  Source export/modified Git trees remain permitted and identifiable.
- Checked exact tooling membership, Git relevant-tree comparison, requirements
  byte binding, traversal refusal and external-tree comparison. Actual worktree
  inventory includes 42 operational files.
- Checked current-only layout4 inventory/retention, unchanged namespace identity,
  existing lease/mirror/COMPLETE-last behavior, and standalone old layout3 rules.
- Read the migration procedure and its test that executes the exact documented
  code fence. It retains private reviewed sources/candidate, holds both leases,
  refuses drift and restores exact old admission bytes on validation failure.
- Reviewed selected-only source-loss reconstruction, cross-flavor/root-adapter
  cases, conditional packs/environment inventory and sanitized CLI output.
- No schema1 core fallback, production admission writer, secret resolution,
  automatic restore/rebinding or production profile publication was introduced.

## Findings not fixed

No unresolved actionable finding within this task's implementation scope.
Whole-suite final evidence remains the main session's gate; the reviewer did not
duplicate production/runtime admission or reinterpret synthetic fixtures as native
acceptance. Existing unrelated apply-config Windows fixture changes remain outside
this task and must be identified separately if they affect the complete suite.

## Verification

Windows Python 3.14, pinned PyYAML 6.0.3 supplied through the existing disposable
dependency directory, `python -B`:

- `python -B -m unittest tests.test_backup_recovery tests.test_admission_migration_recipe tests.test_legacy_backup -q`:
  54 tests, PASS, one platform skip, 97.832 seconds. Includes the first two fixes.
- `python -B -m unittest tests.test_legacy_backup -q` after the Windows historical
  `.cmd` fix: 30 tests, PASS, one platform skip, 18.248 seconds.
- `python -B -m unittest tests.test_deployment_backup_policy.DeploymentPolicyTests.test_real_snapshot_after_safe_policy_edit_uses_capture_then_revalidation_refuses -q`:
  extended frozen-generation regression PASS, 27.316 seconds.
- Final AST parse of all 19 changed/new Python files: PASS.
- Final `git diff --check`: PASS.
- Lint/type-check: no configured linter or type checker exists in this repository;
  AST parsing and diff validation are the available static checks, not a claim of
  a separate type-analysis pass.

The main session reported immutable-package Linux full-suite 582 tests PASS
(five skips) before the standalone legacy delta, and scheduled the complete final
package plus the frozen-generation test delta. Its final Windows/Linux evidence
belongs in the verification record rather than being inferred from these focused
reviewer checks. Native Java/Bedrock gameplay and host admission remain separate.
