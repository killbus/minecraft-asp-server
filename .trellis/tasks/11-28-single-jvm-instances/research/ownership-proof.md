# Native ownership prerequisite

Date: 2026-11-28. Scope: disposable Python helpers only. No Minecraft, Java,
production saves, live services, proxy research or benchmark was involved.

## Contract proved

`scripts/instance_process.py` owns permanent nonblocking OS leases, durable
launch evidence, OS process-creation identities and private child stdin.
Canonical root lease: `<instance>/.instance-control/lease.lock`; deployment
lease: `<control>/deployment.lock`. Lock files must never be unlinked.

Linux uses `flock` and passes both held descriptors through `exec`. Closing
the owner's descriptor does not issue `LOCK_UN`, so both remain held while
the orphan child is alive. Process identity includes boot UUID and start tick.

Windows uses `LockFileEx`. The native adapter constructs a kill-on-close Job
and supplies `PROC_THREAD_ATTRIBUTE_JOB_LIST` directly to suspended
`CreateProcessW`; there is no create-then-assign branch. A restricted handle
list inherits stdin/stdout only, never the Job handle. Identity uses process
creation FILETIME. Child identity is persisted before `ResumeThread`.
`IsProcessInJob` verified actual membership while the helper was suspended.

Launch writes an intent before process creation. Published evidence includes
owner/child creation identities, generation, cwd and argv. Parent lifecycle
may request both deployment and instance evidence paths; all intents precede
creation and all child records precede Windows resume. An intent with no
published child remains `RECOVERY_REQUIRED` even after locks release: no
timeout or missing listener establishes that the launch never happened.
Published identity blocks replacement until actual exit, including the Job's
asynchronous termination window. PID reuse is tested by changing a real live
process's recorded creation identity; the unrelated process is not adopted.

## Native execution evidence

- Windows 11 build 22621, 64-bit Python 3.14.0: initial focused suite **9 passed**.
- Debian, Linux 6.1.0-13-amd64, glibc 2.36, Python 3.11.2: initial focused suite
  **8 passed**, one Windows-specific proof skipped. Isolated remote directory:
  `/tmp/minecraft-instance-ownership-6z5EE4xy`.
- Both suites killed a disposable owner at `before_intent`, `after_intent`,
  `after_create`, `after_publish`, `before_resume` and `after_resume` boundaries.
- Windows children were contained by the Job after controller loss. Linux
  children deliberately survived stdin EOF and retained **both** locks until
  their fixture stop file requested exit. The files became acquirable only then.
- Verified real-process lease contention, canonical-path alias contention,
  owned stdin round-trip, exit publication, refusal to close a live child,
  malformed/duplicate state refusal, incomplete intent refusal and inaccessible
  identity refusal.

Invocation: `python -B -m unittest tests.test_instance_process -v` on Windows;
`python3 -B -m unittest discover -s tests -p test_instance_process.py -v` on Linux.
Final focused rerun (direct `sys._base_executable`, checking child PID equals
the helper's actual `os.getpid()`): **10 passed on Windows; 9 passed and the
Windows-only case skipped on Linux**. This includes dual-evidence publication.
The Windows Python shim originally wrapped the helper; the revised test avoids
confusing a launcher PID with the actual workload PID. Linux teardown can mark
the thread-group leader exited before its last helper thread releases shared
file descriptors. The test now proves both OS leases become acquirable within
the bounded fixture shutdown, rather than treating a leader observation as
instantaneous descriptor closure. Production remains blocked by those leases.

## Lifecycle integration proof

The parent assigned lifecycle integration after the native ownership gate.
Implemented `instance_lifecycle.py`, `serverctl.py` and real-helper lifecycle /
switch tests. The production owner composes the separately owned context,
semantic readiness, registration, privacy and snapshot modules.

Final command:

```text
python -B -m unittest tests.test_instance_process tests.test_instance_lifecycle tests.test_instance_switch -v
```

- Windows: **27 tests passed**, 46.620 seconds.
- Debian Linux: **26 tests passed**, one Windows Job test skipped, 21.705 seconds.
- `git diff --check` passed; AST parsing succeeded for all eight owned Python
  implementation/test files.

Lifecycle cases prove authenticated bounded IPC, forbidden arbitrary console
IPC, operation retry/different-payload refusal, busy concurrent requests, real
child stop and exit evidence, stop-timeout containment, foreground owner exit
with its stdin pipe still open, same-selection no-op, same-root save switch,
target reservation before interruption, ordered exit/snapshot/start, mandatory
snapshot failure staying stopped, one recovery and drift refusal. Recovery uses
a new generation with the original captured provenance; Windows console-close
requests graceful stop within the OS's available grace period.

Tests replace compatibility policy effects with helper-only services but use
real process launch, private stdin, file leases and lifecycle implementation.
Production background CLI, full startup/backup/scene regression and native
Paper/Geyser/client admission remain responsibilities of the integration gate;
these counts do not claim native Minecraft acceptance.

## Limits

These primitives protect cooperating launchers/writers, not arbitrary manual
Java commands. Higher-level callers must reserve the actual deployment/root
leases, inspect foreign activity, preserve state paths, enforce catalog/path
policy and serialize lifecycle changes. Offline recovery after incomplete
publication remains an explicit operator action; no orphan kill/adoption API
is provided. Native Paper readiness, plugins, saves, authentication and client
acceptance are separate gates and are not established by this helper proof.
