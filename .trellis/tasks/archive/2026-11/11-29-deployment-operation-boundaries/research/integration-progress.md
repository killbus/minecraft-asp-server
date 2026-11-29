# Implementation integration progress

Implementation approved on 2026-11-29. All product changes are in
`.tmp/deployment-operation-boundaries`, branch `feat/deployment-operation-boundaries`.
Main remains on `main`; pre-existing Windows fixture edits and unrelated tasks,
extensions and other worktrees are preserved. No production mutation has occurred.

## Final acceptance

Linux validation and the final independent review are complete. Across all 45
test modules, 678 unique methods comprise 666 executed passes and 12 explicitly
Windows-only skips. All 27 required Linux sentinels executed, including real
tmux, venv ownership, renameat2, FIFO and native listeners. Final source-byte and
residual-helper checks passed. See `linux-validation.md` for exact commands,
counts, source hashes, historical failures and corrections.

Linux exposed a nested private-directory permission defect, now fixed with
per-level protection and a permissive-umask regression. Its affected Windows
tests and real ACL inspection pass. A portable-Python venv fixture correction
also passes Linux and affected Windows tests. Five missing public examples were
added to the validation export, and their two checks rerun successfully; the
example introduction now matches the deployment-owned pack root.

AC1-AC8 and all three child implementation gates pass within the approved helper
validation scope. Minecraft gameplay and production admission remain separate
operator evidence. The earlier pending/unavailable checkpoints below are retained
as history and superseded by this final result. Work commits, main integration,
task archival and journal recording follow the existing delivery authorization.

## Linux validation resumed

The user explicitly requested Linux validation on 2026-11-29. The original SSH
NAT address `192.168.216.3:22` still timed out. Read-only host checks identified
the same Debian VM's second NIC at `10.1.1.216`; SSH succeeded using the original
trusted host key through `HostKeyAlias=192.168.216.3`. No SSH trust bypass, VM
restart or production fallback was used. The previous `/tmp` validation root
was absent, and no earlier test process was found.

A new isolated root `/tmp/minecraft-operation-validation-XnhbCxJU` contains the
current public source in `repo`, CPython 3.13.2/PyYAML 6.0.3 in `venv313`, and
tmux 3.3a plus libraries extracted under `tools`. No system package was installed.
The transferred 153-file source archive has verified SHA256
`f7ada19e243d90af53aaca14463bd2419df5e052d29a1ab4af14abb5183ba31a`.
The independent reviewer owns serial execution of the matrix in
`linux-validation-plan.md`, plus the remaining repository test modules. Linux
results are still pending; the unavailable-host statements below record earlier
checkpoints and no longer describe current connectivity.

## Validation resumed after user-directed pause

On 2026-11-29 the user explicitly lifted the pause: "windows 可以继续，如果仍需要的话。"
Windows checks have completed for the final admission durability and delayed
owner publication corrections, followed by affected integration suites. The
independent checker owns publication/native evidence validation; the Python
implementer owns wrappers/background/scene/lifecycle validation. Current detailed
results and resolved/unresolved failures are in `windows-resume-validation.md`;
the confirmed Windows reader/replacement defect is in `windows-publication-race.md`.
Earlier results below remain historical evidence with their original scope.

The user explicitly requested **pause Windows tests** during implementation.
All active agents were notified; no new Windows tests or executable test probes
ran during the pause. The parent and admission test commands
had already completed when interruption was sent; their completed results are
retained below. Python implementer and independent reviewer confirmed no running
test sessions. All three implementations and independent static reviews are now
handed off; this checkpoint records their final findings and outstanding validation.

Completed before the pause:

- Parent combined backup/observation/layout5/tooling/policy/resource-pack/HTTP
  suite: 147 tests PASS, three platform skips, 727.989 seconds. Two scratch-tree
  cleanup warnings were emitted; no product failure. Log:
  `.tmp/protection-windows.log`.
- Admission publication: initial 23 tests PASS, 429.548 seconds; four final
  correspondence/retained-import/multi-platform/actual harness-owner roundtrip
  cases PASS, 221.023 seconds. Real fixture owner stopped and identity exit checked.
  These results predate the final durable-replacement correction; the updated
  24-method suite had not run at the pause checkpoint. It has now passed, followed
  by focused cross-consumer regression after the shared primitive retry fix.
- Python environment: nine targeted tests PASS, 116.927 seconds, including real
  Windows venv marker/status/stop, literal punctuation paths and deadline checks.
  The later delayed-owner-publication fix/regression is not covered by that run.

Applicable Windows validation now passes after the confirmed reader/publication
repair and fixture corrections. Two older configuration fixture defects are
explicitly excluded and left with their original task. Linux remains pending;
do not archive tasks or claim overall integration completion yet.

## Current state

- Offline protection and packs implementation complete; independent review PASS
  after narrow corrections, recorded in child research/implementation-review.md.
  Windows evidence is in the child's core/packs/history implementation reports.
- Python environment implementation handed off; resumed validation found a Windows
  ordinary-reader/durable-replacement race and two outdated consumer fixtures.
  The shared primitive now retries only errors 5/32 for a bounded second; focused
  regression passes. Final lifecycle/background/Python29 (one POSIX tmux skip)
  and native process10 runs pass. No observed Windows failure remains open.
- Admission publication implementation and independent static review PASS after
  the Windows durability correction. Earlier 23+4 completed Windows test results
  predate this correction; current24 and post-primitive9 runs pass. Shared evidence
  reader fix was handed off before admission implementation could edit that helper.
- Parent SOP and code-spec drafts now cover all three contracts. Final alignment
  with implemented CLI passed independent static review; remaining runtime gates
  and final deltas still require recording.

## Review corrections

- Shared report reader now uses safe open flags and immediate descriptor identity
  before reading; the old check/open/read sequence could consume a replaced link
  or block on a replaced FIFO. Focused Windows tests passed; POSIX FIFO pending.
- Deep JSON parser recursion failure becomes bounded raw-only invalid observation.
- Manual backup now proves registered instance identity, not merely declaration;
  the narrow dispatcher fix passed five targeted tests, including real stopped-B
  backup under live A and refusal before capture for an unregistered root.
- Expensive stopped-B backup fixture can exceed its old 30-second self-exit limit.
  Only that fixture opts into 180 seconds; normal graceful stop and default limits
  are unchanged. Isolated regression passed.
- Windows real-venv historical verifier plus executable admission1 migration
  recipe: 51 tests PASS, one platform skip, 156.585 seconds. No fenced migration
  code was altered by new SOP sections.
- Python independent read-only review found early parent exit when a Windows
  redirector exits before publishing actual-owner state. The implementation now
  retains the bounded readiness window; its delayed-publication regression and
  updated 75-second failure/concurrent-client fixtures were unrun at the pause;
  resumed handshake tests pass. The concurrent fixture's child lifetime now allows
  its bounded losing request to complete without artificial child self-exit.
- Admission static review found plain Windows os.replace lacked the existing
  WRITE_THROUGH durable-replacement path. Forward publication and original-byte
  restoration now share the existing durable_replace helper on Windows; POSIX
  retains os.replace plus parent-directory fsync. Independent static review PASS.
  The updated platform failure fixture and new candidate/original-byte durability
  regression were unrun at the pause checkpoint and now pass.
- Windows ordinary readers block MoveFileExW replacement during STARTING state
  publication, confirmed with an exact owner stack. The durable primitive retries
  only WinError 5/32, preserves source bytes/flags and fails persistent denial.
  Native primitive/strict cleanup9 and affected admission/migration9 pass; actual
  lifecycle/background/process verification also passes. Separate cleanup error
  145 is addressed by a bounded strict workspace-only fixture cleanup context;
  no product ownership checks or permanent failures are suppressed.

## Linux validation status

Prepared `/tmp/minecraft-operation-validation-qf64sq3x` on disposable `debian`:
Python 3.13.2 venv with PyYAML 6.0.3 and extracted tmux 3.3a plus runtime libraries.
Source snapshot transferred; first-child combined command was attempted under
`repo-core`. SSH then closed remotely and subsequent port-22 attempts timed out.
No result was recovered, so this is not Linux PASS evidence. Reconnect and inspect
the existing log/process before repeating. Local WSL is not installed.
The resume attempt, including an escalated SSH retry, still timed out on port 22
at 192.168.216.3. No Linux run or cleanup was started in this resumed session.

Required remaining Linux coverage includes current core/history/source-loss,
actual renameat2 publication, FIFO read/HTTP handling, native venv ownership and
real pre-existing tmux with conflicting environment. The prepared host may be
reused only after checking whether the earlier run remains active.

## Resume details

The user has authorized resuming Windows tests. Prioritize delayed owner
publication, background failure/concurrent-start fixtures,
and admission durability, failure and rollback tests; then run the affected
wrapper/scene/lifecycle/switch/native admission regressions and the
integrated suite. Completed historical and first-child runs need repetition only
if later changes affect them. Main's existing `tests/test_apply_config.py` Windows
fixture corrections belong to the earlier entry-config task; inspect their record
before interpreting whole-suite failures and do not absorb them silently.

Use `.tmp/validation-venv/Scripts/python.exe` in the worktree for Windows.
Linux executable is `/tmp/minecraft-operation-validation-qf64sq3x/venv313/bin/python`;
prepend `tools/usr/bin` under that root to PATH and set LD_LIBRARY_PATH to its
`tools/usr/lib/x86_64-linux-gnu` for extracted real tmux. The source packager at
worktree `.tmp/package_validation.py` copies only tracked/unignored public source,
tests and docs to `.tmp/validation-source.tar.gz`; regenerate after final edits.
The `repo-core` Linux snapshot predates review fixes and remaining children.

New code/spec/docs remain uncommitted. Both main and isolated task records contain
the pause checkpoint and report pointers; actual product files remain only in the
isolated worktree. Windows checks have completed as described above, and all
test sessions have ended. Full-scope review and source/syntax checks pass.

## Final integration gate

All three implementations, applicable Windows and Linux checks and independent
full-scope review are complete. Docs, full diff, private-data exclusion, final
source-byte identity and syntax checks pass. The Linux report retains initial
failures and scoped successful corrections without inflating the unique count.
Commit/merge/push use established authorization; archive/journal follow work
commits. Production rollout remains a separate concrete operation with actual
capacity/checkpoint inspection. No production admission or gameplay readiness
is inferred from helper tests.
