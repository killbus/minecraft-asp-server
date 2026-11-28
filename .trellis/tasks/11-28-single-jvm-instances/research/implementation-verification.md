# Implementation verification

Date: 2026-11-28. Worktree: `.tmp/single-world-start`, branch
`feat/single-world-start`. Design baseline: `0d58023`.

## Delivery boundary

This is an implementation candidate for isolated Paper instances and one game
JVM per deployment. Velocity remains deferred because it adds performance cost;
there was no performance research. Geyser-Spigot remains in Paper.

The user approved code implementation and disposable tests, then explicitly
paused Windows testing. No subsequent Windows tests were run. No production
runtime, save, host settings, server process or external entry service was
changed. No Paper/Geyser game process was started and no profile admission was
created. Native client acceptance and production rollout remain separate gates.

## Environment and method

- Windows evidence before the pause: Windows 11 build 22621, Python 3.14.0.
- Linux: Debian, kernel 6.1.0-13-amd64, Python 3.11.2.
- YAML semantic tests use pinned PyYAML 6.0.3, isolated in a test dependency
  directory. Linux uses its pure Python loader; no host package was installed.
- Tests use temporary copies, actual disposable Python children, loopback
  protocol peers and scene command fixtures. They do not infer native game
  compatibility from matching hashes or helper-process behavior.
- There is no repository-configured linter or static type checker. Python AST
  parsing, shell syntax checks, Trellis context validation and `git diff --check`
  are recorded separately from runtime tests.

## Recorded test runs

| Run | Result | Interpretation |
| --- | --- | --- |
| Ownership/lifecycle before pause, Windows | 27 passed, 46.620 s | Actual helper processes, atomic Job containment, ownership and failure paths; earlier tree only |
| Same ownership/lifecycle, Linux | 26 passed, 1 Windows-only skip, 21.705 s | Both inherited lifetime leases and crash boundaries |
| Context + semantic, Windows before pause | 24 passed | Strict source/path/schema and safe YAML |
| Entrypoint + pack serving, Windows before pause | 16 passed | CMD/Bash argument, exit and directory contracts |
| Installer + configuration apply, Windows before pause | 11 + 54 passed | Earlier writer integration; latest fixes still require resumed Windows regression |
| Guard + resource-pack, Windows before pause | 27 passed | Earlier guard/selector version |
| Snapshots, Linux | 23 passed, 14.270 s | Includes private permissions and refusal on permission-setting failure |
| Readiness, Linux | 13 passed, 6.472 s | Earlier reader including bounded slow-trickle exchange; later endpoint cases included in final gate |
| Existing scene group, Linux | 125 passed, 57.819 s | Scene lifecycle, teardown, reload and composition fixtures |
| Background owner, Linux | 5 passed, 14.931 s | Real detached owner/IPC, concurrent starts, creation identity and failure cleanup |
| Initial full Linux discovery | 498 run; 11 failures, 1 error, 27 skips, 314.421 s | Scene fixture omissions corrected below; unrelated baseline HTTP error reproduced separately |
| Final core/scene correction group, Linux | 48 run; passed with 1 Windows-only skip, 14.432 s | Lifecycle, switch, background, process and both corrected config/spawn scene suites |
| Candidate harness + semantic reader, Linux | 24 passed, 27.859 s | 17 candidate isolation/owner tests plus 7 semantic cases; real Python helper A-to-B-to-A, snapshots, readiness, IPC and timeout retention |
| Final full Linux discovery | 516 run; 488 passed, 1 error, 27 skips, 159.713 s | All instance/scene corrections and candidate-harness tests pass; only the unchanged baseline website helper error remains |

The final group includes required-snapshot interval handling, original-world
resource-pack recovery and bounded foreground busy retries. Independent review
findings and fixes are in `implementation-review.md`. All test counts above are
individual runs, not an additive total of unique tests.

The independent targeted harness review passed. Production context selection
and `validate_semantics()` still require admission; only the isolated test tool
uses the shared private semantic reader with a candidate context. Candidate
snapshots and observations explicitly remain non-production evidence. Tests
confirm that source/runtime damage and supplemental report-write failure cannot
block authenticated status or normal stop. No Minecraft client or JVM was used.

The final Linux tree was verified against SHA-256 for all 107 transferred
source/example files; no runtime, save or host settings were transferred.
Linux syntax checks passed for 61 Python ASTs, five Bash files and five JSON
files. Trellis manifests validate (implement: five entries; check: six entries),
and `git diff --check` passes. No dedicated lint/type-check tool is configured.

Local evidence files (ignored scratch artifacts):

- `.tmp/delivery-full.log`: final 516-case discovery and the single traceback.
- `.tmp/delivery-syntax.log`: final source-hash and syntax result.
- `.tmp/linux-native-harness.log`: focused 24-case candidate/semantic run.
- `.tmp/final-focused.log`: focused 48-case core/scene run.
- `.tmp/linux-delivery-sha256.json`: exact transferred source checksums.

## Initial full-run failures and disposition

Eleven failures in `test_frpc_scene_configs.py` and `test_frpc_scene_spawn.py`
depended on a real repository `server/` directory. Their fixtures now copy the
scene tools into a disposable deployment and preserve their existing assertions.
Both modules passed together (12 cases), then again in the 48-case final group.

The remaining error was
`test_plain_website_check.PlainWebsiteCheckTests.test_the_whole_check_runs_against_a_mocked_tunnel`:
`ConnectionResetError` from `plain_website_check.local_get`. The website helper
waits for its proxy listener while the separately launched HTTP backend can
still be starting. Its script, test and probe dependency are unchanged by this
task. A separate directory populated directly from design commit `0d58023`
reproduced the same error: 9 tests, 8 passed, 1 error. This is an existing
repository gate limitation, not a passing full-suite claim. It remains outside
the isolated-instance change. The final 516-case run reproduced this same single
error with no failures; it did not expose additional instance-control defects.

## Remaining acceptance

- Final Windows regression stays paused. Later guard, snapshot permissions,
  IPC, readiness, pack recovery, scene fixtures and candidate-harness changes
  must be verified on Windows before claiming the final two-platform gate.
- Native HAProxy/TLS smoke was attempted; the Linux host lacked `haproxy`.
  Template and fixture tests do not replace this native smoke.
- Exact Paper/Geyser startup, Java/Bedrock public login, UUID/inventory/stats,
  save round-trip, packs, real IP, reconnect and sidecar PID survival have not
  been accepted. Each additional exact build requires separate evidence.
- Global foreign-Paper discovery intentionally remains conservative: unrelated
  unowned Paper processes on the same host can block an operation.

Keep the task `in_progress`; do not archive or label this implementation as an
admitted production deployment. Resume native acceptance only in an explicitly
authorized isolated test deployment with complete copied saves.
