# Independent implementation review

Date: 2026-11-29. Role: trellis-check. Worktree:
`D:/Repositories/minecraft-asp-server/.tmp/deployment-operation-boundaries`.
Scope: first child only, against approved parent design sections 2-6 and 9-10.
No commits, production operations, native gameplay or admission publication.

## Verdict

Code review and required Linux/Windows helper validation PASS after the local
fixes below. No unresolved first-child design or interface issue was found.
The final Linux run executed actual renameat2, FIFO and filesystem alias cases.
The admission helper contracts are stable for the dependent publication child.

## Completed Linux integration

The disposable Linux run passes group 01 (125 methods, no skips, 77.549s) and
group 02 (51 methods, one Windows-junction skip, 9.805s). Actual no-clobber/racing
pack publication, FIFO-safe reads and HTTP serving, selected pack/source loss
recovery, layout5/recovery2 verification and frozen historical semantics passed.
All 27 task-wide required Linux sentinels executed, including these first-child
paths. Full integration covers 45 modules and 678 unique methods: 666 successful
executions plus 12 Windows-only skips. The example export correction and later
admission-permission/venv fixture fixes are explicitly recorded in the parent
`research/linux-validation.md`; no first-child behavior was bypassed. Original
source/member hashes, historical failures and final logs are retained locally.
Final native helper/tmux residual scan is empty. Linux shell syntax and affected
Python syntax/diff checks pass; no separate linter/type checker is configured.

## Findings fixed

1. `scripts/admission_evidence.py`: the shared reader inspected a path, used a
   blocking ordinary open, then checked descriptor identity only after consuming
   bytes. A substituted FIFO could block; replacement bytes could be consumed
   before rejection. The reader now uses available `O_NOFOLLOW`/`O_NONBLOCK` and
   binary flags, checks the opened descriptor and pathname identity before reading,
   and retains the final drift check and Windows stat/fstat bridge rules. Added
   deterministic replacement-before-read and actual POSIX FIFO substitution tests.
2. `scripts/admission_observation.py` and `scripts/admission_evidence.py`: JSON
   recursion errors escaped the archival invalid-JSON classification and runtime
   refusal interface. Both decoders now catch `RecursionError`; bounded raw bytes
   remain exact raw-only evidence and do not grant runtime admission. Added a deep
   nested raw-input case. CPython 3.14 accepts 2,000 levels, so the final test uses
   100,000 levels, still below the 1 MiB raw limit.
3. `scripts/backup_instance.py`: `_fresh_manual_context` used `declared_context`,
   whose intended preparation fallback admits unmarked declared roots. Manual
   backup therefore did not enforce the approved registration prerequisite.
   It now requires `registered_context` and refuses absence before source capture.
   Preparation writers are unchanged. Added a real dispatcher refusal test and
   explicitly registered the four existing positive fixtures, including stopped B
   coordinated by live A. The parent approved this narrow contract correction.
4. `scripts/instance_backup.py`: removed unused `CapturedProvenance.native_properties`
   storage. The parsed native pair is already frozen by `packs.json`; the capture
   function still accepts native bytes for pure validation. This removes redundant
   retained full-file bytes without changing its validation or public operation.

## Reviewed relationships

- Observation derives status, reasons and exact report rows from raw/source/report
  bytes; recognized unsafe references refuse even if schema2 has other defects.
  Missing versus empty evidence remains distinct. Negative states are rechecked;
  pure verification uses the recorded platform and lexical paths. Non-null
  generation is checked again against the final valid observation, closing the
  earlier-validation-to-capture window.
- Layout5/recovery2 exact membership, pack-root binding, selected catalog identity,
  report coverage and external pack slot declarations are recomputed. Core current
  inventory skips layout4; incomplete or corrupt identified current evidence is
  not silently counted or pruned. Selected source-loss reconstruction is exercised
  with original sources and local assets removed.
- Pack slots derive from all selected default/world policy entries. Native fallback
  keeps exact parsed URL/hash strings, empty hashes and residual hashes; unrelated
  native property rewrites do not alter the frozen pair. Local ZIPs remain streamed
  outside provenance memory, with pinned identity/hash/size and exact deduplicated
  archive membership. Other-instance/unreferenced assets are excluded.
- Publisher holds deployment and root leases, checks exited owner/child evidence,
  stages outside the served root, rechecks source/staging, and uses OS no-replace
  rename. Identical names are idempotent; differing bytes refuse. HTTP GET/HEAD
  validates spelling, ancestors, opened identity, regular type and link count on
  every request. Fixed root/prefix and pre-sidecar pack preflight were traced.
- Standalone legacy imports no live validators. Independent AST comparison against
  pinned `e2c0cca965cb4ac4c3958aa512e264dd29cc15dc` found 64 identical definitions
  after mechanical name substitution and removal of internal imports. Differences
  were only two unused constants and the unused `Tooling.files` accessor. Frozen
  layout4 source, admission, reports, templates, tooling and recovery semantics
  match the original producer contract; earlier formats retain their boundaries.
- Parent-owned observation/resource-pack/backup specs reflect the implemented
  contracts, including safe reads and actual registration. Concurrent Python and
  admission files were left with their assigned implementers.

## Verification

All reviewer runs used the actual Windows CPython 3.14 venv at
`.tmp/validation-venv/Scripts/python.exe` with PyYAML 6.0.3.

- Combined observation/layout5/tooling run: 31 tests, one POSIX-only skip and one
  test expectation failure caused by CPython 3.14 accepting 2,000 JSON levels.
  All layout5/tooling cases passed. Corrected the deep-input fixture; the entire
  observation/reader suite then passed: 10 tests, one POSIX FIFO skip, 14.421 s.
- Registration regression and affected positive manual paths: 5 tests PASS,
  120.286 s, including actual live-A/stopped-B coordination and unchanged stop.
- Independent focused publisher race/idempotence, asset dedup, request-time
  hardlink/symlink rejection, HEAD semantics and pinned cross-host legacy fixture:
  7 tests PASS, 7.096 s.
- AST parse plus in-memory compile: 17 first-child Python files PASS.
- Scoped `git diff --check`: PASS. The concurrent native acceptance harness briefly
  had CRLF whitespace churn; reported to its owner and excluded from this review.
- The repository has no configured linter or static type-check command. Syntax,
  in-memory compile, strict schema tests and diff checks are the applicable
  substitutes, not a claim that a separate type checker was run.

## Integration closure

POSIX FIFO substitution, Linux renameat2 and all integrated child paths have now
executed successfully, as recorded above and in the final parent integration
review. No native client/gameplay claim follows from these helper tests. No
first-child code finding or required helper-platform gate is being left open.
