# Independent final integration review

Date: 2026-11-29. Reviewer: existing trellis-check subagent.
Worktree: `.tmp/deployment-operation-boundaries` only; no commits or production
operations. This combines the three child reviews and the resumed Windows checks.

## Static verdict

Final static review and Linux/Windows helper validation PASS, including the
Windows publication-race correction and final Linux findings described below.
All required Linux coverage has now executed. There is no unresolved observed
code finding or platform validation gap in the implemented task scope. This
supersedes the historical unavailable-host checkpoint retained below.

The earlier child reviews traced admission observation and exact raw preservation,
layout5/recovery2 and frozen legacy4 semantics, all-world asset inventory and
streaming protection, immutable publication/request-time serving, Python selection
and actual owner identity, and reviewed admission publication. This final pass
checked their integration and public documentation rather than duplicating those
full reviews. See the three child `research/implementation-review.md` reports.

## Completed Linux integration and final fix review

`research/linux-validation.md` records all 45 modules: 678 unique methods,
666 executed successfully and 12 Windows-only skips, with 27 required native
Linux sentinels executed. Group 05 initially lacked five exported public examples;
the original failure remains recorded and two targeted example checks pass after
the export correction. Broad and focused reruns are not added as unique tests.
Full configuration/runtime group passes all 90 methods without the earlier
Windows exclusions. All runner processes exited; the validation-root/fixture-tmux
residual scan is empty.

Final reviewer fix: `admission._write_new` creates/protects each missing parent
level before payloads so a permissive umask cannot leave intermediate directories
at 0755. Existing ancestors stay unchanged. Full Linux admission/context/harness
66-test group passes, as do focused Linux prepare/rollback and independent
Windows prepare/source-loss tests; native nested Windows ACL proof also passes.
The implementation and spec preserve exclusive writes, fsync/read-back and the
bundle boundary. No shared permission helper or public interface changed.

Final fixture fix: three EnvBuilder constructors use POSIX symlinks and Windows
copies, matching platform CLI defaults. Portable Python's copied executable
failed its origin-relative libpython lookup before app code. Actual Linux tmux,
venv owner, punctuation and missing-dependency cases pass, as does the complete
54-method ownership group. Independent Windows affected three-case parity passes.
Lexical executable/prefix and venv-only marker assertions remain. No resolver or
base-interpreter fallback changed. Parent synchronized both executable specs.

Source audit retains the original 153-file archive, four reviewed old/new digest
pairs and five example supplements: final 158 files, 149 archive-identical, no
original mode changes. The complete before/after evidence is local under
`.tmp/linux-validation/validation/`; its downloaded archive digest is recorded in
the Linux report. Parent's example introduction now correctly states deployment
`public/packs/` and `/packs/`. Python syntax passes for all four fix files, six
changed Bash scripts pass Linux syntax, and final diff checking passes. No
standalone linter/type checker exists. All final fix/spec relationships have been
reviewed; no unresolved judgment call is being deferred.

## Final changes checked

- Windows admission writes and restoration now use the existing WRITE_THROUGH
  durable helper; POSIX retains atomic replacement and parent-directory fsync.
  The complete 24-method publication suite passed against the corrected branch.
- Parent's admission spec explicitly records both platform durability paths and
  same-generation lifecycle correspondence. SOP distinguishes staging reports,
  private preparation, explicit reviewed-digest publication and normal preflight.
- Catalog topology reserves deployment `public/packs`; selected local references
  feed scene preflight, startup, frozen inventory, archive verification and manual
  recovery. External packs remain declared external prerequisites. Scene root and
  URL prefix agree with HTTP and publication helpers.
- Runtime admission remains affirmative; offline protection observes safely
  stopped registered instances. Current retention is layout5-only and historical
  parsing stays in standalone legacy tooling. No no-catalog compatibility, Velocity
  integration, automatic admission or production startup was added.
- Wrappers select and propagate one lexical Python path; both tmux Python panes
  embed it. Parent-selected owner generation and authenticated actual process
  identity replace launcher-PID assumptions. Scene teardown preserves sidecars if
  authenticated stop cannot finish. Control remains independent of YAML.
- The background test's 75-second client timeout and 180-second concurrent fixture
  child lifetime accommodate its bounded 62-second losing request. They do not
  change production timeout policy. Added tests retain actual-vs-launcher and
  stale/missing/authenticated-failure checks.
- Final fixture corrections are scoped: single-world scenes create `public/packs`;
  the foreground helper's Owner factory accepts/forwards `owner_generation`.
  Both fix real consumers of the implemented interfaces. Prior helper lifetime
  edits remain intact. Whole-file line-ending churn was normalized while retaining
  logical changes, leaving a reviewable diff.

## Evidence and checks

Reviewer commands used `.tmp/validation-venv/Scripts/python.exe -B`:

| Scope | Result | Evidence |
| --- | --- | --- |
| `tests.test_admission_publication -v` | 24 PASS, 439.212s, no skips | `.tmp/admission-publication-final-windows.log` |
| `tests.test_instance_context -v` | 18 PASS, 83.505s, no skips | `.tmp/admission-context-final-windows.log` |
| `tests.test_native_instance_acceptance -v` | PASS: 24 tests, 576.896s, two Linux-only skips | `.tmp/admission-native-harness-final-windows.log` |
| AST and in-memory compile of every changed/new product/test Python file | 42 PASS, including durable helper, strict cleanup, native tests and latest fixture corrections | `.tmp/review-python-syntax-final.log` |
| `git diff --check HEAD` | PASS after Windows primitive and strict fixture changes | Git output |
| Focused admission publication and historical migration after the Windows retry fix | 9 PASS, 80.318s, no skips | `.tmp/admission-durability-retry-windows.log` |
| Native Windows publication plus strict cleanup tests (implementer result, reviewed) | 9 PASS, 2.245s, no skips | `.tmp/windows-publication-regression-final.log` |
| Final lifecycle/background/Python run (implementer result, reviewed) | PASS: 29 tests, 164.168s, one POSIX tmux skip; 28 executed | `.tmp/python-resume-repaired-final.log` |
| Native process ownership after the Windows retry fix (reviewer) | 10 PASS, 5.371s, no skips | `.tmp/instance-process-retry-windows.log` |

Reused counterpart Bash `-n` PASS for the six unchanged shell files:
`python-env.sh`, `start.sh`, `backup.sh`, `serve-packs.sh`, `scenes/frpc.sh`,
`scenes/frpc-shared-tcp.sh`. These shell files did not change during resumed tests.
There is no configured standalone linter or static type-checker in this repository;
syntax/diff and behavior tests are its applicable checks.

Reuse existing first-child 147-test protection results and 51-test history/migration
results for unchanged implementation scope. Capture, stopped snapshot, archive,
retention and restore semantics did not change; only the shared native replacement
retry changed. Its persistent/error behavior and ownership boundaries now have
native checks, and the migration's unchanged executable fenced recipe was also
covered by the focused nine-case rerun. Parent independently completed 75 complementary consumer
tests and 50 install/config tests; the latter explicitly excludes two pre-existing
Windows fixtures belonging to earlier main-workspace work. Do not present that as
an entirely clean repository discovery run. Counterpart runs the affected wrapper,
scene, owner and switch modules; final counts belong in the parent's resumed
validation report. Repeated focused runs must not inflate a unique test total.

## Scope and private data

New nonignored files are intended code/tests, specs/tasks and the synthetic legacy
fixture. Runtime instance data, actual profiles/settings, venv and public pack
payloads remain ignored. Legacy4 fixture uses nonexistent `/removed` bindings,
`env:UNRESOLVED`, example.invalid URLs and an explicit synthetic report, not native
acceptance. No credential-pattern matches were found in new task/fixture files.
Research Python probe output contains ordinary local developer paths/PIDs and is
labelled disposable stdlib evidence; it contains no secret values or production
admission. Nothing in the review writes to the shared main checkout or production.

## Historical Windows diagnosis and earlier Linux checkpoint

The counterpart's historical 35-test final run failed foreground/background startup
cases, including an actual `WinError 5` in the owner and a cleanup `WinError 145`.
The reviewer independently proved that an ordinary open reader on `state.json`
causes existing `durable_replace` to fail with `WinError 5`/errno13, preserving
both source and original target. Closing that same reader allows the exact same
replacement to succeed. Log: `.tmp/windows-held-reader-probe.json`. Parent polling
uses ordinary `Path.read_bytes`, and the foreground fixture also polls with an
ordinary read. The counterpart then reproduced the actual owner path before child
spawn: `Owner._start -> _publish("STARTING") -> atomic_json -> durable_replace ->
MoveFileExW`, WinError 5. Log: `.tmp/windows-publication-held-owner.log`.

The implemented fix retries only errors 5/32 for a monotonic one-second budget,
with at most 10ms sleeps, retaining the same staged source/destination and atomic
WRITE_THROUGH flags. Persistent denial and unrelated errors still propagate. The
reviewer inspected the implementation and native tests; nine affected admission
and migration cases passed after the change. No reviewer product change was made.
RCA: `research/windows-publication-race.md`, categories B/E with D coverage gap.
The parent synchronized the executable Windows contract into both specs.

The separate cleanup 145 also occurred after the new primitive test's assertions
passed, with no child process and a closed/joined reader; its surviving directory
was subsequently empty. This supports delayed directory removal and does not
establish an owner leak or name an external holder. The parent authorized a strict
workspace-scoped fixture cleanup retry for error 145 only, bounded and rethrowing
on exhaustion. Independent review confirms resolved `.tmp` descendant containment,
at most six attempts / 1.55s aggregate waits, immediate unrelated-error propagation,
and failure on exhaustion. The native and cleanup tests passed (five plus four).
Lifecycle cleanup joins the reader and asserts helper children are dead before
directory removal. Final lifecycle/background/Python validation passed (29 tests,
one POSIX skip), and the reviewer independently passed all ten native process
cases, including six owner-death boundaries, suspended Job membership and dual
record publication before resume. Existing broad lenient scratch removal is not
being extended or used to mask these failures. These final passes resolve the
observed Windows gate without retroactively attributing every historical failure
to one confirmed cause.

At the earlier checkpoint Linux was unavailable after the parent's connection
attempts. Required Linux renameat2, FIFO, native venv, real tmux with a stale
environment, native listener and current/history/source-loss integration are not
passed or waived. Windows native-harness skips are Linux owned-listener integration
and its Linux alias fixture. Synthetic helper successes do not establish Minecraft
client gameplay or authorize deployment admission. The parent records final
Windows evidence and historical failures in the resumed-validation report;
overall acceptance was left open. The completed Linux section and final report
above now supersede that platform status; gameplay and production admission
remain outside these helper-test claims.
