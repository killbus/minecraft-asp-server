# Python environment across entry processes

## 1. Scope / Trigger

Applies to shell/CMD wrappers (`scripts/python-env.sh`,
`scripts/python-env.cmd`, `scripts/python_environment.py`), synchronous nested
scenes, and tmux panes that invoke Python. Explicit Python script invocation
keeps the caller's Python.

## 2. Signatures

```text
ASP_PYTHON=/absolute/path/to/python
settings/python.path             # ignored, one literal absolute UTF-8 path
.venv/bin/python                 # Linux optional local venv
.venv/Scripts/python.exe         # Windows optional local venv
python3 / python on PATH         # final fallback (>= 3.11, stdlib only)
```

## 3. Contracts

All operational scripts use Python 3.11+ standard library only (`requirements.txt`
declares zero third-party runtime packages; `PyYAML` is retired).

Interpreter selection precedence in `python-env.sh` and `python-env.cmd`:
1. Present `ASP_PYTHON` environment variable (`ASP_PYTHON_SOURCE=override`) —
   if set (even empty or invalid), refuse with exit `2` and never fall back.
2. Existing `settings/python.path` (`ASP_PYTHON_SOURCE=pointer`) — one literal
   absolute UTF-8 path without BOM, optional final LF/CRLF and no other control
   characters/lines; read as data, never sourced; invalid pointer refuses with
   exit `2` and never falls back.
3. Existing deployment `.venv` executable (`ASP_PYTHON_SOURCE=default`).
4. System `python3` / `python` found on `PATH` (`ASP_PYTHON_SOURCE=path`),
   resolved to its absolute executable path and assigned to `ASP_PYTHON` before
   running `python_environment.py`.

`python_environment.py` validates:
- `sys.version_info >= (3, 11)`;
- `ASP_PYTHON` is a valid absolute path without control characters, BOM, or
  quotes;
- when `ASP_PYTHON_SOURCE == "pointer"`, `settings/python.path` bytes still
  match `ASP_PYTHON`.
- `--mode` (`runtime` / `control`) is retained as a no-op compatibility alias;
  no `requirements.txt` or `PyYAML` check is performed.

Preserve the executable's absolute lexical path, including a venv symlink; do
not resolve it to the base interpreter or substitute `sys._base_executable`.
Resolve and check before sidecars. Export `ASP_PYTHON` to nested scenes and
embed its literal quoted value in every Python-using tmux pane command.
Serverless scene actions and `frpc.sh down` remain completely
Python-independent. CMD delayed expansion stays disabled.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Explicit empty or invalid `ASP_PYTHON` | Refuse exit `2` (no fallback) |
| Malformed `settings/python.path` | Refuse exit `2` (no fallback) |
| No `ASP_PYTHON`, no `python.path`, no `.venv`, system Python >= 3.11 on `PATH` | Succeed using resolved absolute system Python path |
| No Python >= 3.11 available anywhere | Refuse exit `2` |
| Pre-existing tmux environment points elsewhere | Explicit pane selection wins |
| `frpc.sh down` with missing/invalid Python | Succeeds via native `tmux send-keys stop` without Python |

## 5. Good / Base / Bad Cases

- Base: run wrappers directly on a host with system Python 3.11+ and no `.venv`
  or pip packages installed.
- Good: point `settings/python.path` or `ASP_PYTHON` at a specific Python 3.11+
  executable when overriding the host default.
- Bad: fall back to `PATH` after the operator explicitly set an invalid
  `ASP_PYTHON` or malformed `settings/python.path`.
- Bad: require creating an empty `.venv` or installing `PyYAML` just to run
  stdlib-only scripts.

## 6. Tests Required

`tests/test_python_environment.py`: 4-tier precedence (`ASP_PYTHON` ->
`settings/python.path` -> `.venv` -> system `PATH`), stdlib-only execution with
no `PyYAML` installed, explicit empty/invalid `ASP_PYTHON` and malformed
`settings/python.path` refusal without fallback, UTF-8/BOM/line controls,
literal spaces/Unicode/punctuation, Bash/CMD parity, pre-effect failure
ordering, real pre-existing tmux with conflicting environment, and native
fixture venvs (`EnvBuilder(..., symlinks=os.name != "nt")`).

## 7. Wrong vs Correct

Wrong: reject missing `.venv` or check `import yaml` when all scripts are pure
Python standard library.
Correct: fall back cleanly to system `python3`/`python` (>= 3.11) on `PATH`
when no explicit override, pointer, or `.venv` is present, while still refusing
explicit invalid overrides.
