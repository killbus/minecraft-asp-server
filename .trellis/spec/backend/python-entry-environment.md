# Python environment across entry processes

## 1. Scope / Trigger

Applies to shell/CMD wrappers, synchronous nested scenes, tmux panes and detached
lifecycle ownership. Explicit Python script invocation keeps the caller's Python.

## 2. Signatures

```text
ASP_PYTHON=/absolute/path/to/python
settings/python.path             # ignored, one literal absolute UTF-8 path
.venv/bin/python                 # Linux default
.venv/Scripts/python.exe         # Windows default
serverctl.py _owner --owner-generation UUID   # internal only
```

## 3. Contracts

Select present ASP_PYTHON first, then an existing settings/python.path, then the
deployment's platform-specific .venv executable. Present empty/invalid overrides,
invalid pointers and missing defaults refuse; no ambient PATH fallback or automatic
installation. Pointer bytes contain one absolute UTF-8 path without BOM, optional
final LF/CRLF and no other control characters/lines. Read as data, never source.

Preserve the executable's absolute lexical path, including a venv symlink; do not
resolve it to the base interpreter or substitute sys._base_executable. Shared
checks require Python >=3.11. Runtime actions require requirements.txt's pinned
PyYAML; status/stop require Python only and retain narrow control validation.
Explicit .py calls propagate sys.executable. Environment binaries and dependency
installation remain external recovery prerequisites.

Resolve and check before sidecars. Export ASP_PYTHON to nested scenes and embed
its literal quoted value in every Python-using tmux pane command. A pre-existing
tmux server can retain a conflicting environment; updating that environment alone
does not establish the pane's executable. Genuine serverless/control scene actions
remain Python independent. A live-owner stop without Python refuses before sidecar
teardown. CMD delayed expansion stays disabled; never call a dynamic executable
through a second expansion. Support literal path punctuation or refuse explicitly
before effects.

Detached parent selects a fresh owner-generation UUID and passes it to internal
_owner before state initialization/publication. Readiness requires matching
deployment/generation, live published actual PID/creation identity and authenticated
status agreement. Windows venv redirectors can exit or have a PID different from
the actual owner; neither is ownership proof. Foreground owners retain self-created
UUIDs. Cap IPC connect/read waits by the remaining overall readiness deadline.
Failure must not kill uncertain processes or bypass lease/launch-evidence recovery.
If a redirector exits before the first matching owner publication, continue the
bounded wait. Early failure needs learned actual-owner death or authenticated
failure; the redirector return code is not such proof.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Explicit empty ASP_PYTHON with valid default | Refuse selected override |
| Malformed pointer or unsupported literal path | Refuse before effects |
| Missing runtime YAML | Runtime refuses; valid Python control stays usable |
| Pre-existing tmux environment points elsewhere | Explicit pane selection wins |
| Launcher PID differs from owner PID | Validate actual owner identity and authenticated generation |
| Stale state or generation mismatch | Refuse readiness |
| Status socket stalls | Overall startup deadline remains bounded |
| Live owner needs stop but interpreter unavailable | Refuse before sidecar teardown |

## 5. Good / Base / Bad Cases

- Base: explicitly create .venv and install requirements once, then use wrappers.
- Good: point settings/python.path at an existing external venv and reuse it without
  activation or duplicating its packages.
- Bad: silently use system Python after the declared venv fails validation.
- Bad: compare Popen.pid with an owner record through a Windows venv redirector.

## 6. Tests Required

Precedence/presence, UTF-8/BOM/line controls, literal spaces/Unicode/punctuation,
Bash/CMD parity, missing dependency/control behavior, pre-effect failure ordering,
real pre-existing tmux with conflicting environment, real Linux/Windows venv marker
through start/status/stop, actual process identity, stale generation, launcher exit,
missing/stalled IPC and bounded deadline. Verify disposable process cleanup.
Create native fixture venvs with the platform CLI convention: POSIX executable
symlinks and Windows launcher copies (`EnvBuilder(..., symlinks=os.name != "nt")`).
Portable Python distributions may locate libpython relative to their executable;
copying that executable alone can fail in the loader before project code runs.
Keep assertions on the selected lexical executable, venv prefix and venv-only
module marker so the fixture cannot silently test the base interpreter instead.

## 7. Wrong vs Correct

Wrong: use the base interpreter to avoid the Windows redirector PID discrepancy.
Correct: keep the selected venv and identify the actual owner through published
creation identity, the parent-selected UUID and authenticated IPC.
