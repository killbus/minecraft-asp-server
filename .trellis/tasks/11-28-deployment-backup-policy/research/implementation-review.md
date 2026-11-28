# Independent implementation review

Scope: approved deployment-backup-policy PRD/design/implementation matrix;
actual changed production paths, standalone historical verifier, candidate
harness, tests and executable/operator documentation. This review follows the
core implementer's handoff. No Windows runtime tests, native Minecraft,
production configuration/data/history changes or Git mutations were performed.

## Fixed findings

### I1 — Historical layout2 accepted unexpected empty envelope directories

`scripts/legacy_backup.py` checked exact manifest file coverage but its tree
inventory allowed an arbitrary empty directory beside data/provenance. The
previous layout2 `_payload_files()` rejected that envelope path even when it
contained no payload files. Restored the historical all-entry envelope check
using the existing read-only inventory; archived content remains independent
of current deployment schemas and destination disks.

Regression: `test_layout2_refuses_unexpected_empty_envelope_directory` in
`tests/test_legacy_backup.py`. Kept historical COMPLETE contents and opaque
catalog provenance semantics: direct comparison with the baseline established
that old verification did not require empty COMPLETE or decode catalog identity.
Initial suggestions to tighten those two behaviors were explicitly withdrawn.

### I2 — Narrow status could report STOPPED despite contradictory live evidence

`scripts/serverctl.py::_status()` previously returned STOPPED when state.json
was absent after checking only launch.json. A live owner evidenced by ipc.json
could therefore be concealed; similarly, a surviving child in state.json could
be ignored when owner and launch evidence were absent. The v2 narrow-control
contract requires uncertainty to refuse rather than report a safe stopped state.

Reused the existing policy-independent `_live_owner()` evidence gate before the
status decision. It authenticates normal live status through existing IPC and
refuses missing/conflicting live-owner evidence or an orphan child. It reads no
backup/settings/profile/admission input, retaining damaged-policy reachability.

Regressions in `tests/test_deployment_backup_policy.py` execute the actual
status CLI with live IPC/missing state (also broken policy), and dead-owner/live
child state with no launch record. Both require refusal and no STOPPED output.

## Reviewed behavior

- All operational selection requires catalog2. Missing/v1 has no implicit runtime
  context. Settings reject backup; profile/admission versions remain separately 1.
- One immutable policy is shared through deployment/instance selection, paths
  resolve at the context boundary, and owner/new-operation checks compare all
  policy fields and resolved bases. Same-selection checks happen before no-op.
- Manual CLI/wrapper/raw routes share dispatch. Live-owner IPC precedes target
  leasing; failed IPC does not fall back. Offline copy holds deployment then
  canonical root leases through capture/publication/retention. Internal copy
  verifies both held lease capabilities. Fresh manual capture checks binding,
  settings/source bytes and installed runtime without mixing running-generation
  evidence. A stopped B may be coordinated while A runs.
- Switch retains preflight/exit/required-copy/start order. Cold disable and
  interval do not suppress switch/manual. Captured outgoing policy may finish
  after a safe policy-only edit; non-backup catalog/topology and protected-path
  checks precede copy/publication/pruning/owned-partial cleanup. Revalidation
  prevents target/recovery from consuming mixed policy.
- Core emits/verifies/counts/prunes layout3 only. Old/unknown/foreign timestamp
  history is conservatively skipped without historical schema decoding; owned
  invalid current evidence refuses. Pure archived Windows/POSIX path checks do
  not probe recorded disks. Retention remains confined to verified owned current
  snapshots and COMPLETE is published last.
- Standalone historical code imports standard library only; core never imports
  it. Read-only inspection includes aliases, links/junctions, hardlinks, special
  entries, exact file coverage and observed changes. Historical files are not
  migrated, counted or pruned by current core.
- Raw mutations resolve registered originating catalogs or exact unmarked v2
  declarations before canonical root leasing; preparation remains possible
  without runtime/admission. Exact implicit-root rebinding exists only in offline
  adoption. Startup/current backup preserve their admission gates.
- Candidate/source require v2 before scratch mutation and check full source
  protected paths/bases. Candidate snapshots retain separate evidence, shared
  mirror outcomes, always-fresh copies/no prune, and explicit unapplied keep/cold
  labels. Private candidate stop/status binding remains independent of mutable
  sources. Candidate test helpers establish no native admission.
- New policy, dispatch, manual capture, live-owner stopped-B and narrow CLI tests
  close the priority gaps recorded in test-coverage-review.md. Existing process,
  snapshot, raw writer and candidate suites remain part of the Linux gate.

## Documentation review

Reviewed deployment-backup/instance-lifecycle/single-world-start/config-bundle/
scene/runtime specs, instance/single-world SOPs, profile README, settings README
and examples. The values/entry distinction is correctly documented: values are
rendering inputs (only env:NAME explicitly dereferences a variable); entry is
the validated installed endpoint contract and does not inject values.

Reported remaining single-world SOP references to server/packs and custom HAProxy
in server-owning scenes, wrapper exit-code wording, and the stale
capture_provenance docstring field list to the parent. Re-inspection confirms
these are corrected: the owned public-packs example sets MUX_PACKS_DIR, aligns
its derived URL prefix, describes catalog custom-HAProxy refusal, and documents
local wrapper failures separately from propagated owner IPC codes.

## Verification and current disposition

- Static Python syntax: PASS, all 64 scripts/tests Python files parsed without
  importing or executing product code.
- Whitespace check: PASS for the full current tracked diff (`git diff --check`).
- Lint/type-check: no configured linter or type checker found in this repository;
  no fabricated tool pass is claimed. Parent runs repository document/manifest
  and Linux validation gates.
- Linux final gate (executed and recorded by the parent): PASS, 524 tests run,
  520 passed and 4 Windows-only skipped in 164.441s, including I1/I2 regressions.
  All 115 source hashes, 64 Python AST files, 5 Bash files and 5 JSON files pass.
  See verification.md for exact source hashes and environment.
- Windows runtime tests: paused by user. Native Paper/Geyser/client admission:
  separately pending; never replaced by helper evidence.

No unresolved blocking production-code finding remains in this static review.
No unresolved documentation finding remains. The implementation is a reviewed
candidate with the final Linux gate passed. Production/test file ownership
was returned to the parent after I1/I2; the parent appended its final test
results here; the reviewer did not independently execute that run.
