# Preserve one Python environment across entry processes

Status: implementation and Linux/Windows validation complete. Parent: `11-29-deployment-operation-boundaries`.

## Goal and value

Entry commands work without manual venv activation and preserve one interpreter
through preflight, tmux, pack serving, backup and detached owner processes.

## Requirements

Own parent R7 and AC7. Resolve present ASP_PYTHON, otherwise settings/python.path,
otherwise OS-specific deployment .venv. Invalid selected sources fail without PATH
fallback/install. Retain lexical venv executable spelling. Runtime dependencies
are checked before sidecars; control status/stop remain usable without YAML.
An existing tmux environment cannot override the selected interpreter. Windows
venv launcher PID differs from actual owner PID; verify actual process creation
identity, matching requested owner generation and authenticated IPC together.

## Acceptance

1. Shell/CMD wrappers select the same interpreter from any cwd and propagate literal
   paths/argv/exit codes, including spaces and supported punctuation/Unicode.
2. Empty/bad override, invalid pointer, missing default or runtime dependency
   mismatch refuses before effects; no activation, install or ambient fallback.
3. An existing real Linux tmux server with conflicting PATH/ASP_PYTHON still runs
   all Python components under the selected environment.
4. Actual Linux/Windows venv background start/status/stop retain a venv-only marker
   and verify actual owner identity/generation; stale state cannot be accepted.
5. Control-only operations need no YAML; serverless/status/attach/reload scene
   operations retain Python independence. Stop failure leaves sidecars intact.

## Exclusions and dependencies

No interpreter downloader, package manager, auto-venv creation at startup or Python
fields in native instance settings/catalog. Standard venv/pip preparation is enough.
Do scene integration after offline-protection-packs relinquishes those scripts;
this child is otherwise independent of admission publication. No production setup
mutation during implementation.
