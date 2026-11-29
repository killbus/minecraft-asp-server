# Final Linux validation

Date: 2026-11-29. Reviewer: existing trellis-check agent. Isolated worktree:
`.tmp/deployment-operation-boundaries`. Final verdict: **PASS** for the implemented
operation-boundary contracts and their Linux/Windows helper validation. No
unresolved code finding or required Linux platform gap remains. This result does
not establish Minecraft client gameplay or publish production admission.

## Environment and evidence

Disposable Debian host was reached through its second NIC `10.1.1.216`, retaining
SSH host-key identity `192.168.216.3`. Root:
`/tmp/minecraft-operation-validation-XnhbCxJU`; exported repository: `repo`.
Interpreter: `venv313/bin/python`, CPython 3.13.2 with PyYAML 6.0.3. Real tmux
3.3a, OpenSSL 3.0.11, bash/sh, Git, ss, /proc, loopback IPv4/IPv6, hardlinks,
symlinks, FIFOs and native renameat2 were available. Extracted tmux libraries were
added to its library search path; no base-Python library workaround was added.

The flock-guarded supervisor ran eight groups serially and stopped at each failure.
Application files were frozen during each native owner test. Every group command,
exit status, elapsed time, full output and historical failure is preserved under
local `.tmp/linux-validation/validation/`. The remote evidence directory was
archived and downloaded as `.tmp/linux-validation/validation-evidence.tar.gz`;
matching remote/local SHA256:
`c891ef59fe581faf955be3d0b72c82542bb38c9021e0d5d45e651ab0bd824149`.

## Results

All **45 repository `test_*.py` modules** are represented exactly once. There are
**678 unique test methods: 666 executed successfully and 12 Windows-only skips**.
No missing/duplicate modules or duplicate test IDs were found. Focused correction
runs are not added to this unique total. This is a combined final result, not a
claim that one untouched invocation passed every test.

| Group | Unique methods | Windows-only skips | Final result | Broad-run seconds |
| --- | ---: | ---: | --- | ---: |
| 01 protection, packs, recovery, backup policy | 125 | 0 | PASS | 77.549 |
| 02 historical backup and admission migration | 51 | 1 | PASS | 9.805 |
| 03 admission publication, context, native harness | 66 | 0 | PASS after permission correction | 91.905 |
| 04 process, lifecycle, switch, background, Python, scratch | 54 | 3 | PASS after venv fixture correction | 90.745 |
| 05 wrappers and frpc/shared TCP scenes | 151 | 2 | PASS after export correction and two focused checks | 45.246 |
| 06 entry/config consumers, guards, readiness | 75 | 1 | PASS | 24.058 |
| 07 installer, configuration application, runtime verifier | 90 | 0 | PASS, no exclusions | 22.049 |
| 08 remaining repository tools and Windows publication module | 66 | 5 | PASS | 28.469 |

Group 05's original invocation has exit 1: its sole failure was missing exported
public examples. It remains unchanged in the evidence. After transferring the
five files, both `SceneExampleTests` methods passed (2 tests, 0.022s), including
the previously vacuous secret-shaped-value scan. All other group 05 methods had
already passed against unchanged code, including actual mux lifetime and reload.
`summary.json` records `passed_after_export_correction`, original failure and the
focused correction rather than rewriting the original status.

The twelve skips are exclusively: legacy Windows junction (1); suspended atomic
Job proof (1); strict Windows error-145 cleanup cases (2); CMD wrapper cases (2);
Windows path alias case (1); native Windows file-sharing publication cases (5).
Exact IDs/reasons are retained in `summary.json`. No Linux FIFO, renameat2, tmux,
owned-listener, IPv6, filesystem-alias or required shell-tool test was skipped.
Group 07 includes both configuration cases excluded from the earlier Windows
run; neither is excluded on Linux.

`sentinels.json` confirms all **27 required Linux sentinel IDs** from the plan
executed: immutable/racing pack publication, bounded FIFO reads and HTTP alias
refusal, selected-source/pack loss recovery, frozen legacy verification, exact
admission rollback, source-loss publication, nested private modes, native A/B
ownership/listeners, actual venv and stale tmux environment, concurrent startup,
owner-death lease boundaries, mux process lifetime and IPv4/IPv6 readiness.

## Findings fixed and regression evidence

1. **Private bundle intermediate directories.** Initial group 03 ran 66 tests in
   73.359s and failed one mode assertion: `sources/templates/plugins` was 0755.
   `Path.mkdir(parents=True, mode=0o700)` applies mode only to its final component.
   The bundle root was already 0700; this proves nested contract drift, not data
   disclosure. `admission._write_new` now creates and protects each missing level
   top-down before payload writing, leaving existing external ancestors alone.
   The existing test runs under umask 0 and asserts the external parent is
   unchanged. Focused Linux prepare/source-loss/rollback: 3 PASS, 11.115s; complete
   group 03 rerun: 66 PASS. Independent Windows affected tests: 2 PASS, 45.611s.
   Actual nested Windows ACL inspection passes for four directories and a file,
   with operator-only protected ACLs and unchanged external storage ACL. Evidence:
   `before-permission-fix/`, `private-permissions-*`, plus local
   `windows-admission-private-fixed-tests.log` and
   `windows-admission-private-fixed-acl.log`. Parent spec and
   `linux-bundle-permissions.md` match the reviewed implementation.
2. **Portable-Python venv test construction.** Initial group 04 ran 54 tests in
   82.644s, with one failure, three errors and three expected skips. Default
   `EnvBuilder` copies caused libpython loader exit 127 before project code. A
   disposable copied-versus-linked comparison reproduced the cause. Three fixture
   constructors in two test files now use `symlinks=os.name != "nt"`, matching the
   platform venv CLI convention. No runtime resolver or base fallback changed.
   Exact lexical executable/prefix, venv-only marker and missing-YAML/control
   assertions remain. Four Linux focused cases passed, including real tmux and
   actual detached owner/stale generation; complete group 04 rerun passed.
   Independent static review and three affected Windows tests PASS (14.150s),
   preserving Windows launcher copies. Evidence: `before-venv-fixture-fix/`,
   `venv-loader-probe.log`, `venv-fixture-focused.*` and local
   `windows-venv-fixture-parity.log`. Python environment spec records this fixture
   convention and its required identity assertions.
3. **Incomplete validation export.** Original packaging omitted `examples/`.
   Five tracked public scene examples were transferred with independent hashes;
   no application or test behavior was changed to bypass the existence check.
   The parent corrected the ignored packager. Review also found an outdated
   example introduction describing configurable pack roots; parent synchronized
   it to deployment `public/packs/` and fixed `/packs/`, matching the implemented
   scene and serving contract. Both example checks then passed. Later-module
   source dependencies were inspected; no other product input was missing.

## Source integrity

The original 153-file archive remains intact, SHA256:
`f7ada19e243d90af53aaca14463bd2419df5e052d29a1ab4af14abb5183ba31a`.
Final audit verifies **149 original members byte-identical, exactly four reviewed
changes, and five separately hashed supplemental examples: 158 total files**.
All original exported modes match the before audit. No source chmod churn was
introduced. `source-before.json` and `source-after.json` retain every full digest,
mode and the old/new digest pairs; `supplemental-files.json` retains all five
example digests. Final changed-file digests:

| Path | SHA256 |
| --- | --- |
| `scripts/admission.py` | `7425be0e488b190bd316ae08008e7ec7f8ea7f4d3eda8ff938488db3ac9dcdd4` |
| `tests/test_admission_publication.py` | `651e6037a52652e90b4e14d10480fe8b70639099672195d43bd4486ddc741c9c` |
| `tests/test_instance_background.py` | `ed70db685dc3976d1529b56c77e34c95b4a63deabf381ef79c097635dc90e26e` |
| `tests/test_python_environment.py` | `07a2d7325a6e1592c9b680f75f91015d7503c7c5bba58cf5529c0b1a450a3151` |

## Final review checks

Six changed Bash scripts passed Linux `bash -n`. Prior 42-file Python AST and
in-memory compile evidence is supplemented by the same checks on all four changed
Python files; `review-fixes-syntax.log` passes. Final `git diff --check HEAD`
passes. No standalone linter or static type checker is configured; these are the
applicable syntax checks, not a claim that an absent type checker ran.

After the supervisor exited, a /proc scan of the test user excluded only the
inspector ancestry and found **no active helper referencing the validation root
and no disposable `asp-env-` tmux server**. `residual-helpers.json` retains the
empty result and timestamp. No broad process cleanup or production action was
performed. Independent review of the final fixes, related specs and public
example text found no unresolved interface/design issue; existing Windows
verification remains applicable except where the explicit regressions above
replace it. Parent may close the implemented task's platform gate using this
report and the stable child review reports.
