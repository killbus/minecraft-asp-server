# Implementation review

Date: 2026-11-28. Reviewer: `trellis-check` / `implementation_check`.
Scope: `feat/single-world-start` worktree, baseline design commit `0d58023`.
Final targeted continuation: `trellis-check` / `final_check`, reviewing the
isolated native acceptance harness and its private semantic-reader split.

## Disposition

The candidate implementation has been reviewed against the complete PRD,
design, implementation checklist, all check-manifest specifications, repository
evidence, and the new `instance-lifecycle.md` contract. Concrete defects below
were corrected directly and received focused regression coverage. No Velocity
runtime, performance research, production server start/stop or data migration
was performed.

This is a code-candidate review, not native Minecraft acceptance or production
approval. No admission record is shipped. The task must not be archived as
though AC8 or both-platform final acceptance were complete. The parent records
the final regression result separately after integrating all reviewer changes.

## Findings fixed

1. **Foreign listeners were checked too late.** `preflight()` checked foreign
   Java processes, but its endpoint check was disabled by default. The first
   actual endpoint check occurred after stopping and snapshotting A. A foreign
   non-Java listener could therefore interrupt A before refusal. Added native
   listener checks allowing occupied targets only when owned by A's complete
   creation identity; scene preflight now uses the same check. Tests exercise
   real foreign TCP/UDP peers and verify A remains alive before a refused switch.
   Files: `instance_readiness.py`, `instance_lifecycle.py`, `check_scene.py`.

2. **Outgoing snapshot safety was not checked before interruption.** B's
   preflight validated its own backup inputs, while an unsafe A namespace could
   be discovered only after A stopped. Added `Services.validate_snapshot()`
   using A's captured provenance before announcement/stop. A failing safety
   check preserves RUNNING and never performs the snapshot. Required write or
   disk failures discovered after exit still correctly leave BACKUP_FAILED.
   File: `instance_lifecycle.py`.

3. **Nested raw paths could bypass registration.** Registration only examined
   the exact requested root. An installer/apply/backup request targeting a
   descendant could treat it as unmarked and acquire a different lease.
   Ancestor markers now cause refusal before nested lease creation; explicit
   adoption also refuses nesting below a registered root. Unmarked roots with
   leftover launch evidence now check that evidence instead of ignoring it.
   File: `instance_guard.py`.

4. **Omitted managed apply settings bypassed the selected host document.**
   `offline_writer(..., settings=None)` skipped comparison, allowing managed
   apply to render from defaults/environment. Managed config writes now require
   the declared settings path. The legacy optional-settings interface remains
   valid. Positive and negative guard cases cover this distinction.
   File: `instance_guard.py`.

5. **Standalone pack projection could modify a running instance's config.**
   The selector CLI wrote its generated properties without the root lease.
   Actual CLI projection now takes the canonical offline lease and rechecks
   selection. `--check` remains read-only; no-policy fallback creates no lock.
   Owner-internal projection keeps using the already-held lease without
   re-entry. A regression verifies busy refusal, read-only checking while
   owned, and successful projection after release.
   File: `select_resource_pack.py`.

6. **Background stop could lose its success response.** A real Linux daemon
   integration test found that `finished` allowed process exit while its daemon
   IPC request thread was still flushing the stop result. ControlServer now
   joins its bounded request threads during close. Background readiness also
   compares the full owner creation identity, preventing same-PID stale state
   from reporting readiness. The ownership agent's five actual-background tests
   pass on Linux, including stale creation evidence and IPC stop completion.
   Files: `instance_lifecycle.py`, `serverctl.py`.

7. **Recovery could select the wrong resource pack.** For an original catalog
   start without explicit `--world`, recovery passed the captured save to Java
   but let the pack selector read a potentially changed native `level-name`.
   Managed policy projection now uses the captured world. No-policy implicit
   native names retain prior semantics. A regression changes native level-name
   and proves the original save's pack is projected on recovery.
   File: `instance_lifecycle.py`.

8. **Transition-time partial console text could retain a generation.** New
   buffered input now receives a generation only in RUNNING or recovered-running
   phase. Text begun during transitions cannot become a command for the new
   generation. POSIX SIGHUP now follows the same graceful-stop signal path as
   SIGINT/SIGTERM; unavoidable forced loss retains existing crash containment.
   File: `serverctl.py`.

9. **Mandatory snapshots still parsed the startup interval.** Invalid
   `BACKUP_MIN_INTERVAL` could block a required snapshot despite the contract
   that switch snapshots ignore that input. Required snapshots now use zero
   directly; a focused regression passes an invalid interval and verifies the
   required fresh snapshot call proceeds.
   File: `instance_lifecycle.py`.

10. **Foreground IPC test assumed publication implied unlocked mutation.**
    RUNNING is durably published before the initial transaction unlocks, so a
    concurrent stop may correctly return busy. The real foreground test now
    makes bounded retries only for busy and still requires a successful stop
    response and actual owner exit. No production busy behavior was weakened.
    File: `tests/test_instance_lifecycle.py`.

The snapshot worker additionally fixed snapshot-file confidentiality on Windows
and POSIX and bounded a slow-trickle Minecraft status response by an absolute
deadline. Those changes and their tests were reviewed; their dedicated results
are recorded by that worker and included in the parent's gate.

11. **Native candidate bootstrap workflow was missing.** The implementation
    now includes `tests/native_instance_acceptance.py`, with explicit native-test
    authorization, a separate prepared scratch deployment and UUID, contained
    writable paths, no links/hardlinks or copied production registration, and
    source-listener port separation. It uses the production owner, leases,
    child launch, stdin and readiness primitives with an in-memory candidate.
    Candidate snapshots and observations remain explicitly unadmitted; they
    never create `admission.json`. The private `_read_semantics()` extraction
    reuses the exact reader while the public `validate_semantics()` retains
    its production admission check. No production command gained a bypass.

    Targeted review corrected the initial harness's live launch-evidence
    refusal, source-listener reuse and mutable-tree dependency in stop/status.
    A private candidate control binding now permits authenticated shutdown
    despite runtime/source drift. Supplemental observation-write failure is
    recorded without preventing normal stop. Candidate snapshots require the
    held root lease and retain exact captured inputs, argv and implementation
    identity. The Linux integration covers real current stdout readiness,
    owned listeners, A-to-B-to-A switching, ordered offline snapshots and
    stopped old identities, followed by shutdown despite source corruption,
    runtime drift, a new link and a failed observation write. A focused cleanup
    case verifies that an unexpected error plus stop timeout retains owner/IPC
    until exit instead of force-killing or closing ownership. The harness
    workflow gate is resolved; native gameplay acceptance remains separate.
    Files: `tests/native_instance_acceptance.py`,
    `tests/test_native_instance_acceptance.py`, `scripts/paper_profile.py`.

## Verification

- Focused Linux reviewer run: 67 tests across guard, readiness, lifecycle,
  switch and resource-pack selection; 66 passed and one exposed the foreground
  test race described above. The corrected final Linux core rerun completed
  **48 tests: 47 passed, one Windows Job case skipped**, in 14.432 seconds.
  This rerun covers lifecycle, switch, background, process, scene-config and
  scene-spawn modules; the previous foreground race is resolved.
- Native Linux background integration: 5 passed, reported by the ownership
  agent after the IPC/full-identity fixes.
- Final Linux candidate-harness and semantic-reader run: **24 passed** in
  27.859 seconds (17 harness tests and seven semantic tests). The final reviewer
  inspected the completed `.tmp/linux-native-harness.log` and corresponding
  code/test paths. Only disposable Python/socket helpers ran; these are not
  Paper/Geyser acceptance results.
- Parent's final Linux full discovery: **516 run: 488 passed, 27 skipped,
  one unchanged baseline website-helper error**, 159.713 seconds. Source hashes
  for all 107 transferred files and Linux Python/Bash/JSON syntax checks passed.
  See `implementation-verification.md` for logs and the baseline reproduction.
- Earlier native ownership evidence covers Windows and Linux crash/lease
  primitives; see `ownership-proof.md`. This reviewer made no primitive changes.
- Repository has no configured linter or static type-checker. Python AST parsing
  and `git diff --check` are the applicable syntax/whitespace checks; these are
  not represented as static type analysis.
- The user explicitly paused Windows testing during review. No Windows tests
  were started afterward. All subsequent changes require resumed Windows
  verification before claiming the final cross-platform gate.

## Findings not fixed / remaining gates

- **Native profile admission and gameplay acceptance remain pending.** The
  isolated candidate-context harness is implemented and its Linux fixture
  workflow is verified as recorded above. No actual Paper/Geyser startup,
  save round-trip, public Java/Bedrock login, UUID/inventory/statistics, pack,
  real-IP, reconnect, or
  entry-sidecar PID survival acceptance was performed. This requires separate
  authorized scratch runtimes and client evidence, not a fabricated admission
  JSON or a production skip flag. Baseline and every additional exact build
  remain unadmitted. AC3/AC5/AC7/AC8 native portions remain pending.
- **Windows final regression remains paused at the user's request.** Prior
  Windows results establish earlier primitives, not the latest complete tree.
- **Process discovery remains conservatively global.** Unknown/unowned Paper
  anywhere on the host blocks preflight; the current deployment's proven owned
  A is excluded for stopped-B operations. This is safe but can prevent operating
  unrelated deployments on one host. Narrowing foreign-process attribution
  needs an explicit platform contract and is not a mechanical review change.
- **Baseline website helper race is outside this task.** The parent's full
  Linux gate exposed a connection-reset race in unchanged
  `tests/test_plain_website_check.py` / `scripts/plain_website_check.py`.
  The local HTTP backend can lag the proxy-port ready check. Parent confirmed
  these files are unchanged and reproduced the failure on design baseline
  `0d58023`. Do not imply a completely green repository gate while this result
  remains unresolved.
- **No HAProxy runtime smoke claim.** Native HAProxy executable is unavailable
  on the test host; template/scene fixture checks do not replace that smoke.

These limitations do not authorize starting the user's runtime. Keep catalog
admission fail-closed, preserve the in-progress task and report candidate
delivery separately from rollout completion.
