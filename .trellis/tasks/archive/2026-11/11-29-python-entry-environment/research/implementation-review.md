# Independent Python entry review

Date: 2026-11-29. Role: trellis-check. Worktree:
`D:/Repositories/minecraft-asp-server/.tmp/deployment-operation-boundaries`.
Read-only product review of this child against parent design section 8, child
PRD/design/plan, Python environment spec and relevant lifecycle/scene contracts.

## Verdict

Production code review and affected Windows validation PASS after the launcher
identity and Windows publication corrections. The user resumed Windows testing;
the final lifecycle/background/Python run passed, and the reviewer independently
passed native process ownership boundaries and affected admission/migration paths.
Required Linux integration also now PASS, including actual tmux, selected venv
and native owner boundaries. No reviewer test sessions remain running and no
unresolved code or helper-platform gate remains in this child scope.

## Completed Linux validation and fixture review

Full process/lifecycle/switch/background/Python/scratch group: 54 methods PASS,
90.745s, three Windows-only skips. Real stale-environment tmux runs both generated
pane commands with the selected venv marker. Actual detached owner, generation
authentication, concurrent single-child launch and six owner-death boundaries
passed. Wrapper/scene group passed all application cases; a missing-example export
was repaired and both example checks rerun successfully, with original failure
retained. Full task result: 45 modules, 678 unique methods, 666 successful
executions and 12 Windows-only skips. See parent `research/linux-validation.md`.

Initial ownership run exposed a test-fixture issue before project code: copying
the portable Python executable into a new venv lost its origin-relative libpython
lookup and exited 127. Copied-versus-linked native reproduction isolated the cause.
Three EnvBuilder sites in `test_python_environment.py` and
`test_instance_background.py` now use `symlinks=os.name != "nt"`, matching the
platform CLI default. Independent source review agrees; exact lexical executable,
prefix, venv-only module and no-YAML/control assertions remain. No product Python
selection or base fallback changed. Four focused Linux cases, the full group and
three affected Windows tests (14.150s) pass. Windows keeps its launcher copies.
The parent Python-environment spec documents this exact fixture convention.

Local evidence: `.tmp/linux-validation/validation/venv-loader-probe.log`,
`venv-fixture-focused.*`, `04-ownership-python.*`, archived pre-fix group, and
`.tmp/linux-validation/windows-venv-fixture-parity.log`. Final source audit matches
the approved four changes and five public example supplements; original modes
are unchanged. Six Linux Bash syntax checks, updated Python syntax and final diff
checks pass. Final helper/tmux residual scan is empty. No standalone linter or
type checker is configured. Synthetic helper validation grants no production
admission or Minecraft gameplay claim.

## Final resumed Windows verification

All runs use the worktree's `.tmp/validation-venv/Scripts/python.exe -B` unless
testing an explicitly created disposable venv. Fixtures run helpers, not Minecraft.

| Scope | Result | Evidence |
| --- | --- | --- |
| Lifecycle, background, Python environment/identity, implementer | 29 tests PASS, 164.168s, one POSIX tmux skip; 28 executed | `.tmp/python-resume-repaired-final.log` |
| Native replacement and strict cleanup, implementer | 9 PASS, 2.245s, no skips | `.tmp/windows-publication-regression-final.log` |
| Native process/ownership, reviewer | 10 PASS, 5.371s, no skips | `.tmp/instance-process-retry-windows.log` |
| Admission and historical migration after shared primitive correction, reviewer | 9 PASS, 80.318s, no skips | `.tmp/admission-durability-retry-windows.log` |
| All changed/new product and test Python AST/compile, reviewer | 42 files PASS | `.tmp/review-python-syntax-final.log` |

`git diff --check HEAD` passed after final code/tests. Six changed Bash scripts
passed the implementer's syntax check and are unchanged since. No standalone
linter or static type checker is configured. Earlier applicable wrapper, scene
and switch successes remain valid: the initial 185-test run had two concrete
fixture failures, both repaired and covered by later runs. The six corrected
single-world scene tests passed in the intermediate 35-test run; remaining
lifecycle/background failures from that run passed in the final 29-test run.
The parent `research/windows-resume-validation.md` preserves exact scope/skips
and historical failures; these overlapping runs are not added as a unique total.

The reviewer confirmed a held ordinary Windows reader makes the old one-shot
replacement fail with WinError 5, then succeeds unchanged once the reader closes.
An actual foreground-owner trace confirmed `_publish("STARTING")` failed before
child spawn. The shared helper now retries only errors 5/32 for a monotonic
one-second budget while preserving exact staged bytes, source/destination and
REPLACE_EXISTING/WRITE_THROUGH flags. Other errors propagate immediately;
persistent denial still fails. Native tests cover release and persistent readers,
direct source preservation, atomic_json-owned staging cleanup and error classes.

The independent cleanup 145 symptom also occurred without lifecycle processes.
The narrow fixture change verifies `.tmp` descendant containment, retries only
Windows 145 at most six times, and rethrows on exhaustion/unrelated errors.
Lifecycle cleanup joins its reader and asserts all helper children are dead;
background venv cleanup waits for both actual owner and observed launcher exit.
Existing broad lenient scratch removal is unchanged. These fixes do not relax
lease, identity, Job containment, admission or process-exit requirements.

Final process tests pass all six owner-death boundaries, suspended Windows Job
membership, publication before resume, duplicate/missing leases and stale PID
refusal. Final background tests pass actual venv-only marker/prefix/executable,
authenticated generation matching, stale identity rejection and concurrent
single-child ownership. Historical intermittent failures are preserved without
asserting that every one was proved to have the same cause. The complete RCA is
`../11-29-deployment-operation-boundaries/research/windows-publication-race.md`.

## Initial review during the testing pause (historical)

The following findings and evidence reflect the earlier pause checkpoint. Their
then-pending checks are superseded by the completed Windows/Linux results above.

### Finding corrected by the implementer

`serverctl.background_start` originally checked matching actual owner state before
`Popen.poll`, but returned failure when the launcher had already exited and no
matching state had been observed yet. An actual owner that published its identity
on the next iteration could therefore never become ready. This is the redirector
exit-before-first-publication race identified by the parent and confirmed here.

The implementer removed launcher-only early failure. The parent now waits within
the same overall deadline until matching actual identity and authenticated state
arrive, and uses `poll` only to reap the redirector. A previously learned actual
owner's proven exit can still fail early. The generation, deployment, creation
identity, authenticated status and final liveness checks remain intact. Added a
delayed first publication regression; this latest change and its test are unrun
under the user's pause.

### Fixture correction by the implementer

The existing two-background-clients fixture allows only 25 seconds per
`communicate`. After the correct launcher-delay change, a lease-losing client that
never sees its own generation may wait its full `ready + 60` deadline (62 seconds
in that fixture). Reported this concrete test interaction to the implementer and
parent. The implementer raised the concurrent-client communicate timeout and its
CLI fixture timeout to 75 seconds, without restoring launcher-only failure.
This correction is a read-only-reviewed fixture edit; its rerun remains pending
under the Windows test pause.

### Reviewed contracts

- Bash and CMD choose present ASP_PYTHON, then pointer, then platform .venv. They
  do not search for another Python, activate a venv or install dependencies.
  Paths remain lexical; the final venv symlink is not resolved to base Python.
- Pointer bytes are validated as strict UTF-8 without BOM and with optional one
  LF/CRLF; empty, relative, additional-line/control and malformed sources refuse.
  Bash validates original pointer bytes with the selected stdlib checker; CMD
  reads them through a static PowerShell expression as data. CMD keeps delayed
  expansion off and invokes the dynamic executable directly, without CALL's second
  expansion. Static resolver calls use `.\python-env.cmd` from the scripts cwd.
- Runtime checks enforce Python >=3.11 and the requirements.txt PyYAML pin; control
  checks do not import YAML. Direct .py invocation retains its caller's interpreter.
- Synchronous nested scenes receive exported ASP_PYTHON. Both generated server and
  owned pack tmux commands embed its quoted literal value, rather than trusting a
  retained tmux environment. The existing shell quote helper handles apostrophes.
- Genuine serverless frpc startup, absent/deferred/serverless teardown and scene
  status/attach/reload bypass Python selection. Live-owner teardown resolves a
  control interpreter and requires successful authenticated stop before removing
  sidecars. Shared composition always owns an eventual server and preflights it.
- Detached owner uses sys.executable and a parent-generated UUID passed only by
  internal _owner. Owner computes actual os.getpid creation identity before its
  first publication. Foreground owners generate their own UUID. IPC record/state
  agreement and response identities remain checked.
- IPC deadline is recomputed before connect/send and each recv. A peer dripping
  bytes cannot reset the overall readiness budget. Response size and newline
  completeness checks remain. No uncertain owner is killed by failure handling.
- New .py/.sh/.cmd helpers fit the existing operational tooling inventory. The
  pointer and local venv are ignored deployment inputs. SOP explains explicit
  environment setup and that direct Python examples require the prepared caller.

### Verification evidence and limits

- Before the pause, the reviewer ran one disposable CMD broken-pointer-symlink
  probe with a valid default venv. It correctly returned 2 without running the
  application; it did not silently fall back. No product files were changed.
- Implementer reported nine focused tests passed before the pause, including
  literal punctuation and real Windows venv behavior. These are implementer
  results, not an independent full-suite rerun, and predate the final delayed
  publication correction.
- Reviewer did not execute lint, AST/compile, static type checking or additional
  tests after the pause. The repository has no independently configured linter or
  static type checker; applicable syntax/diff checks remain an integration gate.
- Real tmux fixture is present and now imports uuid. It starts a separate tmux
  server with stale PATH/ASP_PYTHON and runs emitted pane commands with a venv-only
  marker. Reading the test does not substitute for executing it on Linux.
- Final affected background/lifecycle/switch/wrapper/scene suites, latest delayed
  publication regression, corrected fixture timeout and Linux runtime evidence
  remain pending. No production or native Minecraft behavior was exercised.
