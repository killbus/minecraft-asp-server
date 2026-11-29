# Implementation verification

The user approved the reviewed design on 2026-11-29. Implementation uses the
isolated `feat/backup-recovery-completeness` worktree; the primary directory stays
on main. Existing Windows/Create task records, extensions and renderer-test WIP
in main are outside this feature's commits.

## Contract exercised

- Core layout4 preserves exact full deployment catalog, selected mapping,
  admission2/report payloads, descriptor/locks/templates/settings, native data,
  tooling identity and recovery prerequisites. Only owned verified layout4 counts
  toward retention/freshness; standalone legacy supports flat/layout2/layout3.
- Source-loss reconstruction deletes the original disposable source tree before
  archive verification. It restores selected source/report bytes, retains the
  exact multi-instance catalog, derives a separate selected-only working catalog,
  and verifies external tooling membership/hashes plus synthetic runtime/config.
- Admission migration tests execute the exact documented manual Python fence:
  reviewed originals, both leases, private copies, drift refusal, atomic install,
  read-only validation and rollback. There is no production migration CLI.
- Tests exercise Windows/POSIX archived path syntax, external relative paths,
  root-adapter placement, eager environment references, repeated defaults,
  exclusion of generated entry/managed pack inputs, and secret-safe CLI output.
- Tooling tests exercise relevant Git tree equality, nested exports, extra/missing
  files, hardlinks/junctions, traversal failure, process-lifetime drift and manual
  stopped-B backup through a live-A owner.

## Windows observations

Python 3.14.0; pinned PyYAML 6.0.3 supplied through the existing local validation
dependency directory. All test data is disposable; no production instance starts.

Focused implementation checks passed: context 18; deployment-policy 25;
recovery/snapshot 38 before final regressions (one POSIX-only skip); legacy/manual
migration 41 before final regressions (one case-sensitive filesystem skip).

The initial actual-checkout candidate run exposed Windows path-stat versus fd-stat
mode differences for `.cmd` files. Path stat infers executable bits; fd stat cannot.
The fix retains complete within-API mode comparisons and masks only inferred execute
bits across APIs. Birthtime also replaces incompatible cross-API ctime on Windows;
POSIX retains ctime/full mode. Real `.cmd`, hardlink, junction and replacement tests
cover these boundaries. Independent review applied the same fix to standalone history.

After correction, the complete admission/tooling plus candidate suites passed:
**37 tests, 2 Linux-only skips, 437.732 seconds**. This includes every previously
failed candidate method and actual operational-tree capture/revalidation. Detailed
evidence is in `admission-tooling-implementation.md`.

## Linux observations

Tests run only in an isolated `/tmp` checkout using Python 3.13.5 and PyYAML 6.0.3.
The package contains 123 public runtime/config/example/doc/test files, including new
implementation files. It contains no operational profiles, private settings, worlds,
credentials or production control state. Every file is SHA-256 checked before tests.

Round1 ran 579 tests and failed 55 scene methods because their shared copied fixture
omitted the new `admission_evidence.py` dependency. All failures had that same cause;
the fixture copy list was corrected.

Round2 passed **582 tests, 5 platform skips, 112.143 seconds**. Package SHA-256:
`bcfa06f49a262a2b13a9ef182ced78261e0c5b42091e6e4ff68e083e77a7f5f1`.
The only subsequent public source/test delta is the standalone legacy `.cmd`
comparison fix and its regression. The final package SHA-256 is
`35aaf2394e3a2028bfae5272867cf6f7b2c7c2da14e1ac0d0f74211cb9b9bbea`.
All 123 hashes were verified again; its final legacy module passed **30 tests,
one Windows-only skip, 0.544 seconds**. The later test-only extension for frozen
generation reports/tooling also passed on Linux (one test, 0.706 seconds); its
SHA-256 was checked as
`0b106127e9eacc14c3a9a378dd84df0b1017bfb0f74773171ea156186bbc10d0`.
This is a full-suite pass plus the exact subsequent deltas, not a claim that the
earlier full run included those later tests.

## Final Windows integration attribution

The complete first integration run finished 579 tests in 1438.458 seconds with
58 failure events, 7 error events and 14 platform skips. It had imported the
pre-fix reader and scene fixture before the fixes landed. Its 65 reported blocks
are fully attributed:

- 52 scene methods: copied fixture omitted admission_evidence.py; fixed.
- 7 candidate methods: loaded old `.cmd` mode comparison; all pass in the final
  37-test candidate/tooling run above.
- 5 renderer-test failure/error events: the already-known LF/CRLF and held
  Windows LockFileEx fixture issues in main's pending `tests/test_apply_config.py`.
  That existing correction is not included in this feature. A separate disposable
  validation copy combines final product bytes with exactly that pending test file
  (SHA-256 `440f07f370fe25186dd07d37be19e6a8e4b589f4772db2c9b4bb4d40a7a3fa32`).
- 1 ownership test: assertions completed, then TemporaryDirectory cleanup raised
  Windows WinError145 for an emptied control directory. The unchanged focused
  `test_held_locks_do_not_authorize_overwriting_live_evidence` passed including
  cleanup on rerun (0.410 seconds). No product or assertion change was made.

The independent reviewer additionally passed final recovery/migration/history
checks (54 tests, one skip), then final history after its `.cmd` correction
(30 tests, one skip), and the extended frozen-generation regression. Scene/snapshot
final-source modules passed **169 tests, 11 platform skips, 662.136 seconds**.
The disposable final-product plus pending-renderer-test combination passed all
**41 renderer tests, no skips, 203.555 seconds**. That pending test file remains
unchanged and uncommitted in main; it is not part of this feature's delivery.

All first-run failures are covered by the fixes and focused passes above. The
initial whole Windows run is deliberately recorded as failed, followed by final
affected-scope passes; it is not relabelled as a green whole-suite run.

## Completion gate

Independent full-scope review passed after concrete findings were fixed; see
`code-review.md`. Final AST parsing passed for all 19 changed/new Python files,
`git diff --check` passed, and both curated Trellis manifests validated (4 entries
each). No separate linter/type-checker is configured. Final operational bytes
match the final Linux package exactly; the only later public-file delta is the
independently verified frozen-generation test extension recorded above.

AC1-AC4 are exercised by the source-loss, integrity, inventory, lifecycle, history
and documented migration tests. AC5 is satisfied by the prior design review/user
approval and the independent implementation review. Required implementation work
is complete; production upgrade and native admission are explicitly separate.

## Review corrections

The independent full-scope check identified and fixed:

1. Archived report exclusions omitted selected descriptor/admission/lock files
   that live capture already excludes. A rehashed but semantically invalid archive
   now refuses; regression covers exact parity.
2. Archived config-lock verification rejected uppercase SHA-256 strings accepted
   by live config validation. Verification now normalizes digest comparison while
   retaining original lock bytes and admission digest binding.
3. Standalone history used the same Windows `.cmd` cross-API mode comparison that
   caused the new tooling reader failure; matching safeguards and regression added.

Current CLI also rechecks bytes used for the summary against the verified source
digests so a second-read mutation cannot become an accepted summary.

## Limits

These checks prove synthetic recovery and lifecycle/control behavior. They do not
prove native Paper/Geyser gameplay, new-host/platform acceptance, or availability
of external runtime, secrets, pack assets and entry services. Production remains
stopped and unadmitted, and was not upgraded, rendered, started or backed up by
these tests. No admission was fabricated or automatically migrated.
