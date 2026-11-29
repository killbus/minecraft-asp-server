# Python entry environment implementation

Date: 2026-11-29. Worktree: `.tmp/deployment-operation-boundaries`, branch
`feat/deployment-operation-boundaries`. No production changes or commits.

## Implemented boundaries

- `scripts/python-env.sh`, `python-env.cmd`, `python_environment.py` select present
  ASP_PYTHON, then existing settings/python.path, then OS-specific deployment .venv.
  No PATH Python fallback, activation or installation. Pointer is strict UTF-8,
  one absolute path, optional LF/CRLF, no BOM/controls/double quote. Executable
  spelling is retained, including POSIX venv symlinks.
- Runtime checker requires Python >=3.11 and requirements.txt's one PyYAML pin;
  control mode does not import YAML. CMD reads path as environment/data in inline
  PowerShell, uses UTF-8 console interchange, disables delayed expansion, calls a
  static relative helper from scripts and invokes the selected executable directly.
  No new operational language file escapes tooling inventory.
- Start/backup/serve-packs wrappers and both frpc scenes use the selected executable.
  Every server/pack tmux command embeds literal quoted ASP_PYTHON. Nested scenes
  receive its exported value. Genuine serverless/no-session/deferred down paths
  bypass Python. Live-owner stop uses control mode before sidecar teardown.
- `serverctl.background_start` passes sys.executable and a parent UUID through
  internal `_owner --owner-generation`; Owner records it before publication.
  Readiness requires deployment/generation, live actual owner identity and matching
  authenticated status. Foreground owners still generate their own UUID.
  A launcher exit before the first owner publication does not prove actual owner
  exit; the parent continues within its overall readiness deadline. Once learned,
  actual owner creation identity controls liveness. Uncertain owners are not killed.
- `instance_lifecycle.request(..., deadline=None)` bounds connect, send and every
  response receive by the remaining internal deadline, including a dripping peer.
- `.gitignore` excludes exact `/settings/python.path` and `/.venv/`.
- Windows `durable_replace` retries only native errors 5/32 for at most one second,
  retaining the exact staged bytes and atomic/write-through flags. Persistent
  denial and every other error propagate. This fixes a confirmed ordinary status
  reader/publication collision; it does not relax identity or admission checks.

## Validation environment and earlier checks

Windows CPython3.14 real validation venv with PyYAML6.0.3. Git Bash from the local
Git installation. These checks exercise helpers, not Minecraft admission.

1. Initial combined entrypoints/backup/serve/background run: 20 tests, 155.196s;
   17 passed and 3 failed. Two CMD failures came from static helper lookup when
   current-directory executable lookup is disabled; changed to `call .\python-env.cmd`.
   One Git Bash wrapper failure was MSYS rewriting a URL prefix to an installation
   path; the wrapper now excludes the exact prefix argument from MSYS conversion.
2. Focused retry: 5 tests, 29.830s. Four wrapper tests passed. Real venv lifecycle
   assertions passed but cleanup found the redirector briefly retaining owner.log.
   Added actual redirector creation-identity observation and bounded fixture exit
   wait; no force-kill or ownership relaxation.
3. Final completed run: **9 tests passed, 116.927s**:
   `tests.test_python_environment` (the eight tests then present) and
   `tests.test_instance_background.InstanceBackgroundTests.test_real_venv_preserves_marker_and_rejects_stale_generation`.
   Covered default venv, no-YAML runtime refusal/control success, strict pointer
   variants and override precedence, wrong pin, no fallback, real venv path with
   spaces/Unicode/percent/exclamation/ampersand/parentheses/apostrophe/dollar/backtick,
   venv-only module surviving detached start/status/stop, actual owner identity,
   stale generation, matching owner after launcher exit, and bounded dripping IPC.
   The real marker fixture confirmed owner/child/redirector exit.

Session IDs 30958, 83588 and 76717 finished before the explicit Windows-test
pause. The user later explicitly authorized resuming Windows helper tests.

## Resumed Windows verification and defects resolved

Independent static review found an early-exit race when a redirector exits before
the first owner state publication. Removed launcher-only early failure: wait until
the overall deadline unless an already learned actual owner is conclusively dead.
The seven background handshake/deadline cases passed in 0.406s, covering delayed
first publication, stale identity/generation, missing IPC, mismatched authenticated
generation, authenticated failure and a dripping peer. Background fixture waits
allow the existing 62-second overall bound. Only the concurrent-client fixture
extends its disposable workload lifetime to 180 seconds: its previous 60-second
self-exit incorrectly preceded the losing request's legitimate 62-second wait.
Production timeout and ownership behavior are unchanged.

The affected integration run (`.tmp/python-resume-integration.log`) ran 185 tests
in 567.915s: 172 passed, 11 platform skips, two fixture failures. Corrected the
single-world shared scene's pack root to `public/packs` and updated the foreground
helper's Owner factory to forward `owner_generation`. All six single-world scenes
then passed. Remaining integration modules included entrypoints, single-world
scripts, pack serving, scene manifests/spawning/configuration/reload/lifetime,
lifecycle and switch. The 11 skips require POSIX FIFO, Linux process-table
identity, or a listening-socket inspection tool.

The first focused resumed run and later 35-test run exposed intermittent Windows
publication failures (bare WinError5, zero child launch, readiness unconfirmed) and
one cleanup WinError145. Real venv start/status/stop passed on repeat, so a passing
retry alone did not resolve these. Kept the failing results in
`.tmp/python-resume-focused.log` and `.tmp/python-resume-final.log`.

Diagnostic wrappers retained roots and printed the exact native call stack without
changing semantics. Four ordinary targeted cases passed (11.700s). A deterministic
ordinary held reader against the published state then reproduced the foreground
failure before child spawn:

`Owner._start -> _publish(STARTING) -> atomic_json -> durable_replace -> MoveFileExW`

The API returned WinError5; source and destination remained unchanged, and closing
the reader permitted the same replacement. Evidence:
`.tmp/windows-held-reader-probe.json`, `.tmp/windows-publication-held-owner.log`,
and retained roots under `.tmp/windows-publication-diagnostics/`. This confirms a
real supported-operation race; it does not establish that every historical
failure had exactly the same timing.

The independent Windows deletion issue also reproduced in a file-only regression
with no child processes: its reader thread was joined, the reader was closed, the
final contents assertion passed, but immediate TemporaryDirectory removal raised
145; the surviving directory was empty when inspected. Added a separate strict
test cleanup API under workspace `.tmp`: check resolved descendant containment,
retry only Windows145 six times, then raise. Other errors immediately raise.
Lifecycle fixtures wait for child exit, join their output reader, and verify all
observed child identities are dead before cleanup. Existing lenient scratch APIs
and production cleanup behavior are unchanged.

`tests.test_instance_windows_publication` (five native cases) and
`tests.test_scratch_strict` (four cases) passed in 2.245s. These prove a released
reader allows the same staged source/bytes/flags, persistent readers fail bounded
while preserving old target and primitive source, error32 retries, error87 fails
immediately, and fixture deletion cannot hide permanent errors or escape `.tmp`.
Log: `.tmp/windows-publication-regression-final.log`.

Final affected lifecycle/background/Python selection verification ran **29 tests
in 164.168s: 28 passed, one expected real-POSIX-tmux skip**, with no failure or
cleanup error (`.tmp/python-resume-repaired-final.log`). It includes all ten
lifecycle tests, six detached-background tests, seven identity/deadline tests and
five real environment-selection tests. Both original background failures, the
foreground failure, the lifecycle cleanup case, real venv marker/actual owner
identity and concurrent-client single-child guarantee passed together. No broad
185-test rerun is needed for unchanged scene fixtures.

Prepared POSIX-only `RealTmuxEnvironmentTests`: start a real pre-existing isolated
tmux server with conflicting PATH/ASP_PYTHON, obtain actual shared-scene pane commands,
run server/pack panes, and compare preflight/owner/pack venv-only observations.
**Not run**: Linux SSH remains unavailable to the parent. The test creates
an isolated tmux server and kills only that test socket during cleanup.

Updated copied-script fixtures to include resolvers/checker/requirements and literal
interpreter pointers; changed exact pane-command assertions. Strengthened serverless
and no-server down fixtures with an unavailable explicit interpreter and checked
absence of any server command. Their Windows integration run is recorded above;
Linux-native behavior remains unverified.

## Follow-ups / review handoff

- Independent reviewer owns final native process tests and admission/migration
  consumer regressions plus aggregate syntax/diff checks. Product and tests are
  frozen after the passing runtime run; original failure evidence is retained.
- Run the POSIX real-tmux test and real-venv background test on prepared disposable
  Linux with tmux library environment, followed by the affected integration suite.
- Parent owns operator docs/specs and independent review. No production pointer,
  native server start, real gameplay evidence or admission was created.
