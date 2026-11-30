# Python environment across entry processes

## 1. Scope / Trigger

Applies to shell/CMD wrappers, synchronous nested scenes, and tmux panes that
invoke Python. Explicit Python script invocation keeps the caller's Python.

## 2. Signatures

```text
ASP_PYTHON=/absolute/path/to/python
settings/python.path             # ignored, one literal absolute UTF-8 path
.venv/bin/python                 # Linux default
.venv/Scripts/python.exe         # Windows default
```

## 3. Contracts

Select present `ASP_PYTHON` first, then an existing `settings/python.path`,
then the deployment's platform-specific `.venv` executable. Present
empty/invalid overrides, invalid pointers and missing defaults refuse; no
ambient `PATH` fallback or automatic installation. Pointer bytes contain one
absolute UTF-8 path without BOM, optional final LF/CRLF and no other control
characters/lines. Read as data, never source.

Preserve the executable's absolute lexical path, including a venv symlink; do
not resolve it to the base interpreter or substitute `sys._base_executable`.
Shared checks require Python >=3.11. Runtime actions require
`requirements.txt`'s pinned `PyYAML`. `python_environment.py --mode control`
remains accepted as a harmless compatibility alias for Python-only checks,
though scene teardown (`frpc.sh down`) no longer invokes Python at all.
Explicit `.py` calls propagate `sys.executable`. Environment binaries and
dependency installation remain external recovery prerequisites.

Resolve and check before sidecars. Export `ASP_PYTHON` to nested scenes and
embed its literal quoted value in every Python-using tmux pane command. A
pre-existing tmux server can retain a conflicting environment; updating that
environment alone does not establish the pane's executable. Serverless scene
actions and `frpc.sh down` remain completely Python-independent. CMD delayed
expansion stays disabled; never call a dynamic executable through a second
expansion. Support literal path punctuation or refuse explicitly before
effects.

There is no detached `_owner` daemon or loopback IPC startup wait: Linux
`start.sh` hands off through `exec python -> exec java` with zero resident
Python process, and Windows `start.cmd` runs foreground `serverctl.py run`
inheriting the native console directly.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Explicit empty `ASP_PYTHON` with valid default | Refuse selected override |
| Malformed pointer or unsupported literal path | Refuse before effects |
| Missing runtime YAML | Runtime refuses |
| Pre-existing tmux environment points elsewhere | Explicit pane selection wins |
| `frpc.sh down` with missing/invalid Python | Succeeds via native `tmux send-keys stop` without Python |

## 5. Good / Base / Bad Cases

- Base: explicitly create `.venv` and install `requirements.txt` once, then use wrappers.
- Good: point `settings/python.path` at an existing external venv and reuse it without activation or duplicating its packages.
- Bad: silently use system Python after the declared venv fails validation.
- Bad: require Python inside `frpc.sh down` when tearing down a native tmux server pane.

## 6. Tests Required

`tests/test_python_environment.py`: precedence/presence, UTF-8/BOM/line
controls, literal spaces/Unicode/punctuation, Bash/CMD parity, missing
dependency/control alias behavior, pre-effect failure ordering, real
pre-existing tmux with conflicting environment, and native fixture venvs
(`EnvBuilder(..., symlinks=os.name != "nt")`). Keep assertions on the selected
lexical executable, venv prefix and venv-only module marker so fixtures cannot
silently test the base interpreter instead.

## 7. Wrong vs Correct

Wrong: depend on a pre-existing tmux server's environment or require a Python
IPC call to stop a Paper tmux pane.
Correct: embed the validated lexical `ASP_PYTHON` in Python-using panes at
startup, and stop the server pane natively via `tmux send-keys stop`.
