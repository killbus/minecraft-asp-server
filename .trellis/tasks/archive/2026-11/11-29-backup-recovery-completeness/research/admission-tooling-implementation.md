# Admission and tooling implementation evidence

Date: 2026-11-29. Scope: isolated `feat/backup-recovery-completeness` worktree;
no production connection, source update, admission or native Java execution.

## Implemented interfaces

- `admission_evidence.py` owns fixed schema2 decoding, source digest checks,
  portable evidence path syntax, deterministic archive payload names and bounded
  regular-file reads. Windows stat comparisons use birthtime where available;
  Python3.14 fstat and Path.stat ctime semantics differ.
- `instance_context.validate_admission` reads the admission once and returns its
  exact `payload` plus immutable original-path-to-report-byte `reports`. It deduplicates
  shared paths, checks content hashes and individual/total payload limits, and rejects
  reports in any declared instance's native/settings/config sources. Profile evidence
  outside locked config is allowed. `recheck_admission` checks fresh-capture drift.
- `tooling_provenance.py` inventories the fixed operational glob, hashes all required
  source membership, captures exact UTF-8 requirements text and observed Python/PyYAML
  versions, and records a matching/modified/unavailable Git relation. Source exports
  nested inside another checkout do not borrow that checkout's HEAD. `Tooling` stores
  immutable canonical bytes; `document()` returns a fresh JSON-compatible copy.
- Production Services freezes tooling at Owner construction, checks it on fresh
  preparation/revalidation, and passes the same object into stopped-instance manual
  backup. Fresh offline dispatch freezes before taking its leases and rechecks at
  capture/publication. Outgoing generation snapshots retain their captured identity;
  status/stop do not consult the changed source tree. Test-only effects remain injectable.

## Windows checks

Python3.14.0 with existing isolated PyYAML6.0.3 dependency directory via PYTHONPATH;
TMP/TEMP were the worktree's ignored `.tmp` directory.

1. `python -B -m unittest tests.test_recovery_admission_tooling tests.test_instance_context -v`
   ran31 tests. All18 existing context tests passed. Three new assertions exposed one
   defect: nested source exports incorrectly borrowed parent Git HEAD. Corrected by
   requiring `git rev-parse --show-toplevel` to match the operational repository.
2. `python -B -m unittest tests.test_recovery_admission_tooling tests.test_deployment_backup_policy tests.test_instance_lifecycle -v`
   ran48 tests after the correction. All13 new admission/tooling tests and all25
   deployment-policy tests passed. All lifecycle behavioral assertions passed; one of
   10 lifecycle tests failed only during Windows temporary-tree cleanup with WinError145.
3. `python -B -m unittest tests.test_instance_lifecycle.LifecycleTests.test_spontaneous_exit_propagates_without_new_child -v`
   passed independently, including cleanup (1 test).
4. `git diff --check` passed for the eight owned source/test paths.

Covered real helper-process ownership and stopped-B backup through live-A authenticated
IPC, including refusal after owner's tool bytes change while A stays alive. Covered
admission exact bytes/single read, shared-report dedupe, hashes, empty/oversize/hardlink
reports, all-instance exclusions, same-size report drift, total limits, Git clean/
modified/export identities, extra source membership, unrelated docs, Git-only changes,
unsafe links, fail-closed walk errors, source capture races and metadata tampering.

Git fixture cleanup printed warnings for a few ignored scratch repositories (Windows
read-only Git objects); no successful assertion depends on removing those scratch trees.
The full assembled test suite and independent review remain parent-session work.
These tests supply no Java/Bedrock gameplay or production admission evidence.

## Follow-up: real Windows command-file metadata

The complete candidate suite exposed a second Windows API difference absent from
the initial minimal `.py` fixtures. For unchanged `.cmd` files, `Path.stat` reports
mode33279 (`0100777`) and `os.fstat` mode33206 (`0100666`): path-based stat infers
execute permissions from the filename extension, while the file descriptor has
no filename. Device, inode, hardlink count, size, mtime, birthtime and attributes
agreed. This was a false capture-drift refusal, not source edits during a test.

`read_regular_bytes` now compares the full mode within each API (path before/after,
descriptor opened/after) and masks only Windows's inferred execute bits when
bridging path to descriptor observations. Real type/read/write bits remain checked
across APIs; file attributes join the invariant signature. The earlier birthtime
fix remains necessary for Python3.14's differing ctime semantics.

A real `.cmd` inventory regression passes and an injected descriptor permission
change still refuses. Capture plus immediate revalidation of the actual executing
repository now succeeds (42 operational files at this check).

Follow-up `python -B -m unittest tests.test_recovery_admission_tooling tests.test_native_instance_acceptance -v`
passed37 tests in437.732s with2 preexisting Linux-only skips. This includes all14
admission/tooling tests and the full23-test candidate module. All seven candidate
methods that previously failed at actual-repository capture now pass. Log:
`.tmp/recovery-validation/windows-candidate-after-stat-fix.log`. Tooling source
changes performed by the independent reviewer during the broader run did not
cause any observed freeze drift in these tests.
