# Research: one Python environment across deployment entrypoints

- Query: Eliminate manual venv activation and keep preflight, tmux, packs, backup and detached owner on one interpreter, including Windows process identity.
- Scope: internal code/spec inspection and disposable native Windows helper probes; planning only.
- Date: 2026-11-29

## Findings

### Recommendation

Use a deployment-local `.venv` by default, one deployment-local bootstrap pointer `settings/python.path` when reusing an external environment, and one explicit operation override `ASP_PYTHON`. Each selection is one absolute executable path. Resolve once at the outer operation and propagate that exact path. Do not add Python to instance settings JSON, the instance catalog or scene manifests: it runs deployment tooling, including the parser needed to read those documents. Do not discover the production host's private venv location by convention.

Precedence is **present ASP_PYTHON > existing settings/python.path > deployment .venv**. The pointer is UTF-8 without BOM, exactly one nonempty absolute path, optional final LF/CRLF, no controls or extra lines. Read as data; never source it. An explicitly present empty/invalid override or existing unreadable/invalid pointer fails. A missing/broken default fails with preparation instructions; neither case falls back to PATH, an activated VIRTUAL_ENV, `py`, another installation or a package installer. Linux default is `<root>/.venv/bin/python`; Windows default is `<root>/.venv/Scripts/python.exe`. Use an absolute spelling that retains the venv executable path: resolving its final symlink to the base interpreter destroys the environment. The project's `safe_paths.checked_path()` rejects links and returns `resolve()`; it is inappropriate for interpreter executables (`scripts/safe_paths.py:14`).

Introduce a small shared launcher resolver for each shell and a stdlib environment check, rather than duplicating selection in every wrapper. The check distinguishes runtime operations (Python >=3.11, importable pinned PyYAML) from control operations (Python >=3.11, no YAML requirement). `requirements.txt:2` is the source of the only pin, `PyYAML==6.0.3`; do not grow a package manager or copy this pin into several wrappers. Existing semantic YAML parsing imports PyYAML lazily but only checks import success, not its version (`scripts/paper_profile.py:30`).

Preparation is an explicit maintenance action, for example `python -B scripts/prepare_python.py` using the operator's selected base interpreter to create `.venv` and install `-r requirements.txt`. Support a check-only command, reject overwriting an existing environment or external pointer, and keep installation entirely outside launch. The command is optional convenience around standard `venv` and `pip`, not an interpreter downloader. Add `.venv/` and exact `/settings/python.path` to `.gitignore`; neither is ignored today. Current production can reuse its verified Python3.13.5 environment by writing `/root/.local/share/minecraft-asp-server/venv/bin/python` once into the ignored pointer; daily scene commands then need no `source` or environment prefix and no duplicate environment. An explicit command override remains supported. Fresh deployments use the conventional `.venv`. Do not symlink `.venv` to hide external ownership or copy an existing venv as though portable.

### Exact caller map

| File / caller | Current behavior | Required integration |
| --- | --- | --- |
| `scripts/start.sh:33` | Checks PATH `python3`, then execs it at line 40. | Resolve/check once, `exec "$ASP_PYTHON" -B ...`; preserve selection/exit semantics. |
| `scripts/start.cmd:40` | Checks PATH `python`, then invokes at line 47. | Same precedence; invoke the selected executable as one quoted argument, preserve `-pause` and exit code. |
| `scripts/backup.sh:5`, `scripts/backup.cmd:3` | Bare interpreter calls. | Same runtime resolver; `backup-debug.cmd:4` inherits through backup.cmd. |
| `scripts/serve-packs.sh:14`, `scripts/serve-packs.cmd:12` | sh falls back python3 -> python; cmd uses python. | Remove independent fallback; execute the already selected interpreter. |
| `scripts/scenes/frpc.sh:709` / `cmd_up` | Bare preflight at line 865; generated `bash scripts/start.sh` at line 852. | Resolve only for a server-owning/deferred scene, preflight with selection, embed the selected interpreter environment in the server command. |
| `scripts/scenes/frpc-shared-tcp.sh:1465` | Bare preflight, nested frpc calls at 1568/1675, server command at 1529, packs command at 1552. | One outer resolution; export/pass to nested frpc and explicitly embed in both tmux commands. |
| `scripts/scenes/frpc.sh:1084` / `cmd_down` | Bare `python3 serverctl.py stop` at 1122. | Control-only resolver after existing no-session/serverless/deferred short circuits; authenticated stop and proven owner exit stay mandatory. |
| `scripts/serverctl.py:150` / `background_start` | Uses `sys._base_executable` at 157 and equates `Popen.pid` with state owner. | Preserve venv via `sys.executable`; correlate the actual owner using the generation contract below. |

`serverctl.py status/stop` use narrow `load_control_reference` at line 227, deliberately avoiding full profile/settings/backup validation. `instance_lifecycle` and `tooling_provenance` imports are stdlib; PyYAML is lazy in semantic validation. Do not introduce unconditional full-dependency preflight around these commands. Scene `status`, `attach`, `help`, `reload`, genuinely serverless `up`, and teardown of absent/deferred/serverless sessions remain Python-independent. If the selected interpreter itself is unavailable for a live-owner stop, refuse without tearing down sidecars; the operator can explicitly choose another compatible interpreter for control, never receive a silent fallback.

### tmux propagation and quoting

Both scene scripts create panes with `tmux ... -c "$ROOT"` then respawn string commands (`frpc.sh:974`, `frpc-shared-tcp.sh:1757`). The only explicit session environment currently set is `LC_ALL` (`frpc.sh:978`, `1007`). No fixed Python path or PATH is carried into the server/packs commands. An old tmux server can therefore resolve different Python binaries than the invoking shell used for preflight.

Retain wrappers as the user-facing interface, but construct commands such as `ASP_PYTHON='<selected executable>' bash scripts/start.sh ...` and `ASP_PYTHON='<selected executable>' '<serve-packs.sh>' ...` using existing `quote_sh()` (`frpc.sh:147`; equivalent in shared scene). Also export the selection for synchronous nested frpc invocation. The inherited `ASP_PYTHON` is an already fixed source, so inner resolution cannot discover another interpreter. Explicit command assignment is authoritative even when tmux holds a stale variable. `tmux set-environment` alone is insufficient as the correctness mechanism. Never `eval` settings, source an activation script, interpolate unquoted executable strings, or store executable plus flags in ASP_PYTHON. `-B` stays a separate argv entry.

For Windows helpers, keep `DisableDelayedExpansion`; do not send untrusted path text through `call`'s second expansion or interpolate it into a PowerShell command string. A shared CMD resolver can be called with no dynamic path arguments, return selection via environment, and callers then invoke `"%ASP_PYTHON%"` directly. If PowerShell is used for normalization, read `$env:ASP_PYTHON` as data. Preserve spaces, Unicode, `%`, `!`, `&`, parentheses and shell punctuation as literal path content or reject unsupported characters with an explicit error before launch. Do not broadly reject common Windows installation paths just to simplify quoting.

### Windows detached owner: chosen actual-identity contract

The previous ownership work intentionally used `_base_executable` for helper workloads because Windows Python launchers can have a different PID from the workload (`.trellis/tasks/11-28-single-jvm-instances/research/ownership-proof.md:52`). A real stdlib venv has the same issue; merely substituting `sys.executable` in production is incomplete.

Choose reuse of the already persisted `owner_generation`, not a new pipe protocol:

1. `background_start` generates a fresh UUID4 before spawning. It invokes `[sys.executable, '-B', serverctl, '_owner', ..., '--owner-generation', uuid]`; this hidden argument is accepted only by `_owner`, never by public `run/start/switch`.
2. Pass the UUID into `run_owner`/`Owner` before `Owner.acquire()` performs its first `_publish()`. Foreground runs continue generating their own UUID. Existing `Owner.__init__` computes actual `process_identity(os.getpid())` (`instance_lifecycle.py:226`) and state already contains the generation (`:275`). No state schema change is needed.
3. Parent reads state but accepts only exact deployment ID + its requested generation, valid actual-owner creation identity, and `process_identity(state.owner.pid) == state.owner`. A matching PID without matching generation/creation evidence is insufficient. Stale generation/foreign state must be ignored or refused, never adopted.
4. Confirm through existing authenticated `request(deployment, 'status')`, whose IPC record and returned status already bind owner identity and owner_generation (`instance_lifecycle.py:632`). Require that returned generation/identity equal the parent's selected ones before returning ready or a lifecycle failure. Socket timeouts remain bounded by the overall deadline.
5. Inspect matching actual-owner evidence before interpreting launcher exit. `Popen.poll()` is evidence about the launcher, not proof the actual owner exited; once learned, the actual owner identity governs liveness. A launcher exit, missing handshake, damaged state or timeout must never trigger blind process termination, sidecar teardown, or a false STOPPED result. Return failure with “inspect status before retrying”; preserve existing state/leases and let the owner retain responsibility. No automatic admission or retry is added.

This is startup correlation within the existing private control directory and authenticated IPC trust boundary, not protection against a malicious same-user process. A command-line generation is not a secret. Existing lease ownership and IPC token/identity checks remain authoritative. Windows Job-contained Java launch is unchanged; do not replace `_base_executable` in unrelated native helper tests where the helper itself substitutes for the Java workload.

### Native probe evidence

`research/python-probe-observations.json` records Windows CPython 3.14.0 observations. A fresh stdlib venv launched with Popen produced launcher PID 41724 and actual Python PID 72388 while retaining the correct venv `sys.prefix`. A second real-venv helper, `research/python-owner-probe.py`, loaded a module installed only in that venv, published a stale generation followed by the expected generation, and used existing production `process_identity`/`atomic_json`. Parent rejected the stale generation, verified the actual live owner, retained the selected environment, and ended the helper via a bounded stop marker: launcher PID 55336, actual owner PID 77468. The scratch venv was removed after preserving observations; no product code or production state changed.

The probe settles the venv/identity mechanism. It does not test the future production implementation, authenticated IPC integration or Minecraft readiness; those remain implementation acceptance tests.

### Implementation checks that matter

- Run wrappers from an unrelated cwd with `.venv`, an explicit interpreter outside the repo and paths containing spaces/Unicode/shell punctuation. Assert argv and exit propagation on actual Bash and CMD.
- Reject empty/missing/non-executable/too-old selection and absent/wrong pinned YAML before tmux/session/sidecar effects. Even if PATH has a working Python, explicit/default selection errors must not fallback or install packages.
- Execute captured tmux pane commands under a deliberately different PATH and ASP_PYTHON, then verify preflight, server owner and pack server report the same selected executable/prefix. Include an actual pre-existing tmux server on Linux; stubs alone cannot prove its environment behavior.
- Extend `tests/test_instance_background.py` with an actual stdlib venv, a venv-only marker dependency, detached `start/status/stop`, actual PID/creation identity, stale generation, and bounded failure paths. Preserve current stale-PID/state tests and verify no owner/child remains after fixture cleanup. Run Windows and Linux.
- Verify `stop/status` still operate with missing PyYAML and damaged instance settings/admission; serverless scene/status/attach/reload still work without Python setup.
- Update copied-script fixtures: `tests/test_instance_entrypoints.py:39`, `tests/test_frpc_scene_manifest.py:79` copy only named scripts today. Add the new resolver/check files and requirements fixture rather than globally disabling checks. Existing tests asserting literal `bash scripts/start.sh` output must account for explicit interpreter propagation while preserving ordering assertions.
- New `.py/.sh/.cmd` operational helpers automatically enter `tooling_provenance.py:29` inventory. Avoid introducing an operational `.ps1` silently outside that inventory; either use existing shells or explicitly extend its versioned contract if a real PowerShell source helper is necessary.

### Related specs / references

- `.trellis/spec/backend/instance-lifecycle.md:26`: Python3.11+, dependency pin, ownership and stop/status invariants; native identity requirements at line 207.
- `.trellis/spec/backend/frpc-scenes.md`: optional composition, before-sidecar validation, server-last ordering, stop failure preserves scene.
- `.trellis/spec/backend/deployment-backup.md:150`: exact operational tooling/dependency inventory, stop available after source drift; environment binaries remain external recovery prerequisites.
- `.trellis/spec/backend/config-bundle.md` and `settings/README.md:29`: selected instance settings have a distinct native-config role. No interpreter field or unrelated config-bundle redesign is needed.
- `.trellis/spec/guides/cross-layer-thinking-guide.md`, `code-reuse-thinking-guide.md`: one source across process boundaries, shared decoder/resolver rather than independent wrapper policy.
- No external documentation lookup was required; standard Python `venv`, `sys.executable`, subprocess, and actual local native process evidence were sufficient.

## Caveats / Not Found

No existing deployment Python selector/preparation helper was found. Current production Python3.13.5 external venv path is supplied session context, not re-probed here. Windows native probe used available Python3.14.0; Linux behavior and production background implementation need their own acceptance runs. A selected interpreter is an execution dependency, not a backup payload; recreate `.venv` from the recorded tooling requirements during recovery. No automatic source/bootstrap environment mutation belongs in start or backup.
