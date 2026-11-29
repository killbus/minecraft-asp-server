# Bug analysis: Windows state publication versus an ordinary reader

Date: 2026-11-29. Existing trellis-check reviewer, isolated task worktree only.
Method: `trellis-break-loop`; production code belongs to the Python-entry
implementer and spec changes belong to the parent agent. No production access,
native gameplay, admission publication, commit or push is part of this analysis.

## 1. Root cause category

- **B — Cross-layer contract:** lifecycle state publication uses same-directory
  `MoveFileExW(REPLACE_EXISTING | WRITE_THROUGH)`, while `read_json` and status-test
  polling use ordinary Python file reads. On Windows the ordinary read handle
  does not share deletion, so an overlapping replace can fail even though the
  reader is legitimate, short lived and holds no deployment lease.
- **E — Implicit assumption:** the publication primitive assumed that an atomic
  replacement could proceed while another process was briefly reading the old
  state. The earlier one-shot Windows helper did not tolerate that condition.
  A file read closing promptly is insufficient if it overlaps the native call.
- **D — Coverage gap:** synthetic native-return tests and single-threaded state
  writes did not force an actual ordinary read handle to remain open at replace
  time. The new background identity handshake and existing foreground state
  polling exercise the producer/reader contract more frequently.

### Discriminating evidence

| Observation | Consequence |
| --- | --- |
| `.tmp/windows-held-reader-probe.json`: hold `state.json.open("rb")`, replace fails with WinError 5 / errno 13 in 1.449ms; old target and staged source both remain | Deterministically reproduces the primitive failure without a lifecycle process, PID handoff, Java or IPC |
| Close that same handle and repeat the same replacement; it succeeds and consumes the staged source | Confirms a transient sharing condition; source bytes and destination permissions were not changed |
| `.tmp/windows-publication-held-owner.log`: injected ordinary held reader in the actual foreground controller reproduces `Owner._start -> _publish("STARTING") -> atomic_json -> durable_replace -> MoveFileExW`, WinError 5 before child spawn | Confirms the actual owner path, not merely a similar primitive symptom |
| Four unheld diagnostic lifecycle cases passed | Consistent with an overlap-dependent failure; does not alone prove the diagnosis |
| Initial new primitive suite passed its publication assertions but failed `TemporaryDirectory` cleanup with WinError 145 after reader close and thread join, without child processes | Cleanup has an independent fixture/filesystem symptom; it is not evidence of owner monitor leakage or a reason to weaken ownership checks |

Confidence is high for the publication mechanism because the unchanged call
changes outcome when the one held reader is closed, and the exact owner stack
was separately reproduced. This does not prove every historical lifecycle
failure has the same cause. Final affected-runtime validation must remain explicit.
The cleanup observation supports delayed directory removal but does not identify
the external holder (for example, a scanner); no particular external tool is blamed.

## 2. Why earlier fixes did not resolve this failure

The earlier fixes addressed separately observed defects and remain relevant:

1. Actual owner identity and generation matching avoid treating the Windows venv
   launcher PID as the durable owner. They cannot prevent `MoveFileExW` from
   failing before child spawn.
2. Longer disposable helper lifetime and client wait allowed the intentionally
   bounded losing concurrent request to finish. They do not alter the Windows
   reader sharing mode or the one-shot replacement primitive.
3. Updating the foreground fixture's `Owner` factory signature fixes a real
   consumer of `owner_generation`; it does not change state-file publication.
4. Source-independent admission and its platform durability correction retain
   exact reviewed bytes. Once they use the shared Windows primitive they also
   inherit its sharing behavior; caller-specific copy/delete workarounds would
   obscure the shared contract.

Increasing readiness delays or suppressing cleanup errors would not be a root
fix. The selected fix belongs in the Windows durable replacement helper.

## 3. Prevention mechanisms

| Priority | Mechanism | Specific action | Status |
| --- | --- | --- | --- |
| P0 | Shared runtime primitive | Retry only WinError 5/32 with a monotonic 1-second deadline and sleeps capped at 10ms/the remaining budget; retry the same source/destination with `REPLACE_EXISTING | WRITE_THROUGH` | Implemented; independently inspected |
| P0 | Fail closed | Nonretryable errors propagate immediately; a persistent denial propagates after the deadline. Do not copy/delete, regenerate staged bytes, change permissions or relax leases/identity checks | Implemented; independent test review complete |
| P0 | Native regression | Hold a real ordinary reader until the first failure, then release and prove identical staged path/bytes/flags succeed; hold persistently and prove bounded failure preserves the old target; cover error 32 and immediate error 87; directly prove the primitive retains its staged source on denial | Five native tests PASS; with four strict-cleanup tests, 9 PASS in 2.245s, implementer log `.tmp/windows-publication-regression-final.log` independently reviewed |
| P0 | Cross-consumer regression | Repeat admission candidate/rollback, source-loss publication and the executable historical migration recipe's success/failure restoration cases after the shared primitive changes | 9 PASS, 80.318s; `.tmp/admission-durability-retry-windows.log` |
| P0 | Actual lifecycle gate | Repeat affected lifecycle/background/Python cases after the fix, including actual venv owner identity; retain earlier unchanged wrapper/scene/switch results | Final 29-test run PASS, 164.168s, one POSIX tmux skip; `.tmp/python-resume-repaired-final.log` |
| P0 | Native ownership boundaries | Verify shared publication around launch intent, suspended Job membership, before resume and all owner-death boundaries | Reviewer 10 PASS, 5.371s, no skips; `.tmp/instance-process-retry-windows.log` |
| P1 | Fixture isolation | A strict workspace scratch cleanup context retries only Windows error 145 for at most six attempts / 1.55s aggregate sleeps; requires resolved containment and rethrows permanent/unrelated failures | Implemented and independently reviewed; four tests PASS in the combined run above |
| P1 | Executable spec | Record Windows ordinary-reader sharing, exact retry contract and retained atomic durability in the lifecycle/backend guidance | Parent synchronized lifecycle and admission-publication specs |

The deadline bounds retry waiting, not a guarantee that the operating system will
complete each individual native filesystem call within one second. The loop uses
the remaining monotonic budget; there is no unbounded exponential backoff.
The direct durable primitive keeps the staged source on failure. Its
`atomic_json` caller intentionally deletes its own temporary file in `finally`;
the two native persistent-reader cases test these distinct ownership contracts.
Fixture cleanup uses a separate fixed-attempt schedule, never the production
replacement policy. The lifecycle cleanup joins its reader and asserts all helper
child identities are dead before strict directory removal.

## 4. Systematic expansion

- **Similar call sites:** `instance_process.atomic_json` publishes owner state,
  IPC and generation/control markers. `scripts/admission.py::_replace_bytes`
  and the fenced admission migration recipe in `docs/INSTANCE-SOP.md` call the
  same Windows durable helper. Their candidate and rollback bytes must retain
  the same durability and exact-byte semantics.
- **Architecture:** the Windows filesystem boundary owns this transient native
  behavior. The fix introduces no new persistence abstraction or public option.
  POSIX rename/fsync behavior and process ownership policy remain unchanged.
- **Review practice:** when a new poller or handshake reads an atomically
  replaced file, check platform sharing behavior in addition to JSON/schema and
  process identity. A matching target path and a real held-handle reproduction
  distinguish filesystem publication failures from startup timing failures.
- **Process:** keep publication WinError 5/32 and fixture cleanup WinError 145 as
  separate findings with separate bounded policies. A later empty directory is
  not evidence that an earlier cleanup error should be globally ignored.

## 5. Knowledge capture

- This research record links the deterministic primitive and actual owner traces
  and the relevant shared consumers.
- The parent agent synchronized `.trellis/spec/backend/instance-lifecycle.md`
  and `.trellis/spec/backend/admission-publication.md` with the final code.
  No template tree is assumed to exist; template synchronization applies only
  if the repository actually contains a corresponding maintained template.
- The independent integration/admission/Python review reports record the focused
  post-fix regression outcome and retain the earlier failures as historical
  evidence. All 42 changed/new Python files pass AST/in-memory compilation and
  `git diff --check HEAD` passes. The observed affected Windows gate is resolved;
  Linux remains pending because the disposable host is unavailable.
- No spec commit is made by this reviewer; integration/commits are explicitly
  assigned to the main agent for this task.
