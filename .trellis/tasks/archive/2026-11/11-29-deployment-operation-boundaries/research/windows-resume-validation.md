# Resumed Windows validation

Final follow-up: Linux validation subsequently completed; see
`linux-validation.md`. Its nested-bundle permission fix passed two additional
Windows admission tests and actual ACL inspection; its POSIX venv fixture change
passed three affected Windows tests. The unavailable-Linux statements below
describe this earlier Windows checkpoint and are superseded by that report.

The user explicitly lifted the Windows test pause on 2026-11-29. Validation runs
in `.tmp/deployment-operation-boundaries` on `feat/deployment-operation-boundaries`,
using `.tmp/validation-venv/Scripts/python.exe` (CPython 3.14, PyYAML 6.0.3) and
Git Bash for shell fixtures. All native processes are disposable test helpers;
there is no Minecraft, production admission or gameplay acceptance claim.

## Results

| Scope | Result | Evidence |
| --- | --- | --- |
| Admission publication, including final Windows durable replacement and original restoration | 24 tests PASS, 439.212s | `.tmp/admission-publication-final-windows.log` |
| Instance context and declaration boundaries | 18 tests PASS, 83.505s | `.tmp/admission-context-final-windows.log` |
| Entry generation, resource-pack selection, backup settings, Paper semantics, instance guards and readiness | 75 tests PASS, 90.969s | `.tmp/complementary-windows.log` |
| Detached owner identity/deadline handshakes, including delayed first publication and negative authenticated responses | 7 tests PASS, 0.406s | `.tmp/python-resume-handshake.log` |
| Full native acceptance harness fixtures | 24 tests, 22 PASS and two Linux-only skips, 576.896s | `.tmp/admission-native-harness-final-windows.log` |
| Entry/backup/HTTP wrappers, all affected frpc scenes, lifecycle and switch | Initial 185 tests: 172 passed, two fixture failures, 11 platform skips; fixture corrections applied | `.tmp/python-resume-integration.log` |
| Corrected scene/lifecycle modules plus background and full Python environment | Historical failed run: 35 tests, three failures, one cleanup error, one POSIX tmux skip; resolved by later fix/rerun | `.tmp/python-resume-final.log` |
| Final lifecycle/background/Python environment after reader-race fix and strict cleanup | 29 tests, 28 PASS and one POSIX tmux skip, 164.168s | `.tmp/python-resume-repaired-final.log` |
| Runtime installation and configuration application | 50 tests PASS, 137.029s; two pre-existing fixture issues excluded explicitly | `.tmp/config-install-windows.log` |
| Windows replacement primitive and strict fixture cleanup | 9 tests PASS, 2.245s | `.tmp/windows-publication-regression-final.log` |
| Admission publication/rollback and historical migration after shared primitive fix | 9 tests PASS, 80.318s | `.tmp/admission-durability-retry-windows.log` |
| Native process ownership after shared primitive fix | 10 tests PASS, 5.371s, no skips | `.tmp/instance-process-retry-windows.log` |

The initial 185- and 35-test runs above retain failure history, not final verdicts.
The corrected single-world scene module's six cases passed in the 35-test run;
its remaining lifecycle/background failures are covered by the final repaired
29-test run. Other applicable cases from the 185-test run passed unchanged.
That run's 11 skips are one POSIX special-file case, nine Linux process-table
cases for mux/reload, and one absent listening-socket-tool case on this Windows
host. Final native process-boundary regression passes, including suspended Windows
Job creation, owner termination boundaries, leases and process identity refusal.

Earlier backup/observation/layout5/policy/asset/HTTP (147 tests, three skips) and
historical verifier/admission1 migration (51 tests, one skip) runs remain valid for
their unchanged implementation scope. Do not add focused reruns to an apparent
unique total, or interpret platform skips as passes.

## Real venv investigation

The initial resumed focused run had nine passing cases and one real Windows venv
case returning `owner readiness unconfirmed` (10 tests, 115.694s). Its temporary
owner log had already been cleaned by the fixture. The isolated rerun passed
(1 test, 13.429s). The fixture now includes owner.log in failure diagnostics;
the complete background suite subsequently passed after the confirmed publication
fix below. A single isolated rerun alone did not establish the first failure's cause.
The later combined rerun passed the real venv case but failed other lifecycle cases:
foreground owner returned WinError 5, readiness-failure observed no child launch,
and stale-identity setup could not establish ready state. A separate temporary
directory cleanup error also occurred. These results prompted instrumented owner
publication checks; the root-cause evidence is recorded below. The cleanup error
remains a separate, unproven symptom rather than being attributed to this cause.

The concurrent-client fixture also had a concrete mismatch: the losing parent's
bounded handshake can last 62 seconds, while its disposable child self-exited at
60 seconds. Only this test now selects a 180-second helper lifetime. Production
deadlines and normal graceful stop remain unchanged. The final full background
suite, including the concurrent case and real venv, passed after the shared fix.

Two deterministic old fixture mismatches in the first 185-test run were corrected:
single-world scenes now prepare deployment `public/packs`, and the foreground
helper's Owner factory forwards optional `owner_generation`. The corrected scene
module passed in the later run; the foreground path exposed the Windows access
failure diagnosed below. Both now pass. Neither change relaxed a product gate.

## Windows state publication race

The deterministic primitive probe (`.tmp/windows-held-reader-probe.json`) keeps an
ordinary read handle open on the destination: MoveFileExW fails with WinError 5
while both original and staged bytes remain intact; closing the reader makes the
identical replacement succeed. An instrumented exact foreground-owner fixture
confirms `Owner._start -> _publish(STARTING) -> atomic_json -> durable_replace ->
MoveFileExW` fails before spawning the child when a status reader overlaps it.
Full stack and retained fixture path: `.tmp/windows-publication-held-owner.log`.
Four non-held instrumented cases passed in 11.700s, retaining diagnostic roots.

The implementation now uses a one-second bounded retry for only Windows errors 5
and 32, preserving the same staged bytes and WRITE_THROUGH flags. Permanent
failure and other errors still propagate. Independent static review and native
released-reader/permanent-reader/error tests pass, including direct primitive
source preservation and atomic_json staging cleanup. Focused admission/migration
regressions also pass. Affected lifecycle/background/Python and native
process-boundary suites pass. This confirms the final tested behavior,
without assigning every historical intermittent failure to the same cause.

A separate strict fixture cleanup context retries only Windows directory error
145, within six attempts, after resolving containment below workspace `.tmp`.
It rethrows permanent or unrelated errors and requires callers to first stop their
helpers and join reader threads. Existing lenient scratch cleanup was not widened.
The new regression module includes failure propagation and containment checks.

## Existing configuration fixture exclusions

The isolated checkout deliberately preserves two existing Windows fixture defects
whose corrections already belong to the main checkout's entry-config task:

- `ArtifactConfigTests.test_ordinary_precedence_and_settings_references` writes
  platform-translated line endings where exact LF bytes are asserted.
- `SelectedConfigTests.test_held_root_lease_refuses_mutation_but_preview_remains_read_only`
  opens the byte protected by Windows LockFileEx while collecting a test inventory.

The resumed configuration run excludes these two by exact test ID and logs each
exclusion. Their unrelated main changes are neither imported nor reverted. This
is scoped affected-consumer validation, not a whole-repository clean-suite claim.

## Review and remaining platform gate

Independent review covers all three children, the approved parent contracts,
source/report flows, offline leases, layout5 and frozen history, pack safety,
interpreter propagation and documentation. New public fixtures contain synthetic
data and unresolved secret references, not production inputs. All 42 changed/new
Python files pass AST parsing and in-memory compilation; six changed Bash scripts
pass syntax checks, and git diff --check passes. There is no configured separate
linter or static type checker. Independent final review PASS for the implementation
and applicable Windows scope. No observed Windows failure remains unresolved;
the two explicitly excluded older configuration fixtures remain separate work.
All test sessions have ended, with helper exit/reader cleanup asserted by fixtures.

Linux remains pending: both ordinary and escalated SSH attempts to the prepared
disposable `debian` host timed out at 192.168.216.3:22. No Linux outcome was
recovered and no new Linux test started. Actual renameat2 publication, FIFO safety,
real tmux with a pre-existing conflicting environment, Linux venv ownership and
current/history/source-loss integration still need that platform. Overall
acceptance AC8 stays open; no task archival, merge, push or rollout follows from
Windows fixture success alone.
