# Optional admission startup review

## Scope and final verdict

PASS. Independent code/spec review and bounded Windows/Linux verification found
no remaining implementation blocker. This is the requested lightweight correction; no strict mode,
skip flag, catalog policy, archive version or synthetic admission was added.

## Findings resolved during review

- The new CLI preflight test initially expected `admission-absent`. The shared
  observation format has always used `record-absent`; the implementer corrected
  the test without changing the format.
- Operator documentation still described admission as mandatory in the switch
  paragraph, settings guide and scene guide. These were reported to the parent
  for correction alongside its existing documentation/spec changes.
- The recovery-spec conclusion still implied required manual host/platform
  acceptance before service. The parent corrected it to automatic preflight and
  separate gameplay verification, consistent with ordinary startup.
- The obsolete admission-gate comment in the scene fixture was reported and
  corrected by the implementer. The candidate harness's unused import was also
  removed by the implementer.
- Linux verification exposed two fixture regressions. The stale-lock test passed
  a preparation context without an effective world to generation capture; it now
  selects the ordinary startup context. The candidate-owner integration test
  substituted dynamic endpoints only after spawning, leaving installed native
  configuration inconsistent with the newly shared readiness semantics. It now
  prepares the scratch catalog and native configuration with ephemeral ports
  before owner creation and binds disposable peers to those exact ports. Real
  semantic validation, socket ownership and protocol readiness remain intact.
  Only the two test files changed; product code remains frozen.

## Code paths checked

- `DeploymentContext.select` still requires a prepared native save and intact
  profile/template sources, but no longer calls affirmative admission validation.
- Ordinary lifecycle preflight still checks registration, runtime lock bytes,
  Java version, installed semantics, selected packs, foreign processes, listener
  ownership and snapshot paths. Process ownership and lease code is unchanged.
- Readiness obtains the supported adapter through real installed semantics.
  Fresh child-specific Paper/Geyser events, process creation identity, owned
  TCP/UDP listeners and the PROXY-aware Minecraft status response remain required.
- Launch capture uses the existing bounded safe observation implementation and
  preserves absent, safe invalid, stale and other-platform states. Its raw/report
  limits, protected-path checks, known-reference coverage and rechecks of both
  presence and bytes remain intact. Unsafe or unreadable evidence is not relabelled
  as absent.
- Generation snapshot verification no longer requires observation status `valid`;
  it still derives the exact status, reasons, report members and payload digests.
  Generation snapshots retain the launch observation when later files change;
  fresh revalidation still refuses changed provenance.
- Scene and CLI preflight report the captured status instead of parsing admission
  independently. Ordinary startup does not create an admission file.
- Explicit `validate_admission`, reviewed prepare/publish, the shared observation
  reader and standalone historical verifier are unchanged. Candidate testing
  retains isolation and shared semantics without an in-memory fake Admission.

## Coverage assessment

The targeted tests cover read-only no-admission scene and run/start/switch
preflight; no-admission readiness with real disposable protocol peers; generation
snapshot verification for absent/invalid/stale/other-platform observations;
frozen absence, appearance during capture and explicit strict validation; unsafe
recognized paths and hardlinks; and bad runtime, semantics, save, Java and
registration. Existing observation tests cover inaccessible files, limits,
aliases, unsafe references, replacement races and forged archive claims. Existing
readiness tests retain foreign/stale process, missing media, wrong log, malformed
status and configured PROXY-header checks. No required coverage gap was found.

## Verification

- `git diff --check`: pass.
- AST parse and in-memory compilation of all 16 changed/new Python files: pass.
- Dedicated lint/type-check commands: none configured; no static type checker
  result is claimed.
- Coordinated Linux affected tests: initial run executed 310 tests in 434.982
  seconds, with 307 passed, one platform skip, one failure and one error. Both
  fixture issues are corrected above. The two affected modules then passed all
  42 tests in 89.950 seconds, exit 0, no skips; the exported test hashes match the
  reviewed local files, and the runner confirmed source bytes stayed unchanged.
  Combined coverage across the 18 modules is 309 passed and one expected Windows
  CMD skip. No unrelated suites were repeated.
- Bounded Windows tests: pass, 21 tests in 221.353 seconds, exit 0, no skips, using
  the existing validation environment with PyYAML. Command: `python -B -m unittest
  tests.test_optional_admission_startup tests.test_instance_readiness -v`. This
  includes actual Windows IPv4/IPv6 TCP/UDP ownership and PROXY-aware Minecraft
  status peers. The earlier missing-PyYAML setup attempt and interrupted run are
  not counted as validation evidence.
- Windows context module after the fixture correction: pass, 18 tests in 50.292
  seconds, exit 0, no skips. Total distinct Windows coverage is 39 tests across
  the three modules; the separate one-test confirmation is not double-counted.

## Source-only delivery review

The private deployment helper pins the stopped deployment and exact old/target
commits, holds deployment/root leases, preserves old public source plus protected
input hashes and metadata, permits only fast-forward source delivery, and runs
ordinary preflight plus the actual scene dry-run. It checks the instance remains
stopped with no admission creation or protected-input changes. Checkpoint files
and directory entries are now fsynced following review. Actual deployment results
belong in the delivery record; this review does not claim deployment execution.

## Remaining findings

None. No production service or game JVM was started by this review. Disposable
test peers do not establish Paper/Geyser gameplay acceptance or public entry
reachability. Production preflight can invoke Java's version probe; that is not
a game server launch.
