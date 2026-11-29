# Python entry environment: child design

Parent [integrated design](../11-29-deployment-operation-boundaries/design.md)
section 8 is authoritative; research/python-entry.md lists every caller and the
native Windows probe evidence.

## Selection and propagation

Shared Bash/CMD selection reads one executable, never executable-plus-flags.
Precedence: present ASP_PYTHON > existing settings/python.path > OS .venv path.
Pointer is one absolute UTF-8 no-BOM path, optional final LF/CRLF, no other lines
or controls. Ignore exact pointer and .venv paths in Git. Do not source the pointer
or resolve final executable symlink; interpreter paths differ from protected data
paths. A stdlib checker validates Python>=3.11; runtime mode checks the requirements
PyYAML pin, control mode avoids it. Standard explicit setup is documented.

Export selected ASP_PYTHON to nested scripts and embed it as a quoted literal in
each tmux command. Do not rely on old tmux PATH or set-environment alone. CMD keeps
delayed expansion disabled and never call-expands an executable path a second time.
Direct Python entry uses sys.executable for child Python, as chosen by its caller.

## Detached ownership

Parent generates UUID4 and passes internal _owner --owner-generation. Owner stores
it before acquire/publication while obtaining actual os.getpid creation identity.
Parent waits for matching deployment/generation/live actual identity then checks
authenticated IPC status equality. Launcher PID is not the owner identity. Check
matching actual owner before interpreting launcher exit, with a bounded overall
readiness deadline and status connect/read timeout capped by the remaining time.
On uncertainty leave durable evidence/leases and report failure with inspection
guidance; do not kill unknown processes or claim they stopped.

Foreground behavior and Java Job containment are unchanged. Do not mass-replace
_base_executable in workload test helpers where direct PID equality is intentional.
