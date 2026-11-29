# Independent admission publication review

Date: 2026-11-29. Role: trellis-check. Worktree:
`D:/Repositories/minecraft-asp-server/.tmp/deployment-operation-boundaries`.
Review against approved parent section 7, this child's PRD/design/implementation/
check context, source safety and lifecycle specs. The initial review was read-only
during the Windows pause. The user subsequently explicitly resumed Windows testing;
final resumed Windows and completed Linux evidence are recorded below.

## Verdict

Static code review PASS after the implementer's Windows durable replacement fix.
The reviewed transaction and evidence flow matches the approved contract. Resumed
Windows publication and context suites PASS, including the final durability fix.
Integrated affected Windows checks also pass. Required Linux integration and the
final nested-permission correction pass; no unresolved code or required helper
platform gate remains, as recorded by the parent.

## Completed Linux validation and nested-permission finding

Full admission/context/native-harness group: 66 PASS, 91.905s, no skips. This
includes Linux owned-listener A/B transitions, lease/IPC identity, actual alias
refusal, exact retained source-loss publication and candidate/original rollback.
Historical migration group also passes (51 methods, one Windows-only skip).
Task-wide coverage is 45 modules, 678 unique methods, 666 successful executions
and 12 Windows-only skips, with all 27 required Linux sentinels executed. Parent
`research/linux-validation.md` retains exact scopes, historical failures and the
unrelated five-file example export correction.

Initial Linux group found one concrete mode defect: an intermediate template
directory was 0755 despite the bundle root's 0700. Path.mkdir with parents=True
applies mode only to its final component. Reviewer fixed `_write_new` to create
and protect each missing parent level top-down before payload writing. Existing
storage ancestors remain unchanged; exclusive file creation, 0600, fsync and
read-back remain. The existing test now runs under umask 0 and asserts parent
preservation. The private root already prevented traversal; no disclosure is
inferred from the nested-mode failure. The admission spec and parent
`linux-bundle-permissions.md` match this correction.

Focused Linux preparation/source-loss/exact rollback: 3 PASS, 11.115s; complete
group rerun: 66 PASS. Independent Windows affected tests: 2 PASS, 45.611s, plus
native ACL proof for four nested directories and a payload, each protected and
operator-only, with external storage SDDL unchanged. This is final reviewer code
work after the earlier read-only checkpoint. Evidence is local under
`.tmp/linux-validation/validation/` and `windows-admission-private-fixed-*`.
Final source audit records exact old/new digests, syntax/diff checks pass and no
test helper/tmux remains. No standalone linter/static type checker is configured.

## Finding: Windows replacement durability

`scripts/admission.py:_replace_bytes` originally called `os.replace` on every
platform, followed by `_fsync_directory`, which does nothing on Windows. Approved
parent section 7 requires the existing tested migration recipe's durable replacement
semantics. That recipe uses `instance_process_windows.durable_replace`, implemented
with `MoveFileExW` flags `REPLACE_EXISTING | WRITE_THROUGH`.

The implementer added the narrow Windows helper branch, preserving POSIX
`os.replace` and parent-directory fsync. Both candidate publication and restoration
of present original bytes share this helper. The prewrite-failure fixture now
intercepts the platform's actual replacement primitive. A new regression checks
same-directory staged candidate/original bytes through the real platform helper,
asserts POSIX directory fsync, and rejects ordinary `os.replace` on Windows.
The reviewer read the corrected source and fixture and, after the user resumed
Windows tests, ran the complete 24-method publication suite successfully. No other
unresolved product finding was identified.

## Reviewed contracts

- Review input has exact schema1 keys, exact ten-category evidence/report maps,
  sorted unique Linux/Windows claims, lowercase hashes, literal absolute import
  paths and bounded nonblank reviewer statement. The active platform is required.
- Harness candidate and observation outputs now carry integer version1 and actual
  collecting platform. Correspondence requires matching actual claim platform,
  false production admission, successful observation persistence, retained pending
  checks and descriptor/runtime-lock/config-lock digests matching captured target
  bytes. It does not parse prose into a pass or authenticate reviewer assertions.
- Local readiness must occur for the final candidate's deployment, instance and
  generation. Final observation is RUNNING or STOPPED without last_failure. The
  actual owner retains its prepared generation/candidate through graceful stop;
  the added harness roundtrip exercises that generated record, not only a manually
  assembled JSON fixture. Synthetic reports remain explicitly non-native evidence.
- Every category's reviewed original bytes equal its staged target report copy.
  Target source/report hashes cannot be refreshed during publication. Source
  capture includes exact catalog, settings, descriptor, both locks and template
  membership. The root descriptor has canonical synthesized bytes and null path.
  Unresolved settings are preserved without resolving environment secrets.
- Prepare and publish hold deployment then selected-root leases, reject live or
  uncertain owner/child evidence, check foreign game processes and require exact
  registered identity. Reloaded context and complete captured source bytes are
  compared again while the leases are held. Preparation does not grant admission.
- Review bundles are new private directories outside protected deployment trees;
  payload readers share bounded regular-file, ancestor, link/hardlink and drift
  checks. Source/report/import byte budgets and member counts are enforced.
- Manifest fields, binding and row keys are exact. Payload members have portable
  relative syntax, file aliases are rejected, hashes/sizes are checked, and actual
  files plus allowed directory prefixes must match manifested membership. Every
  payload must be referenced by candidate, input, original, sources or evidence.
  Duplicate JSON keys and non-JSON constants refuse. The exact manifest bytes are
  covered by the explicitly supplied reviewed digest.
- Retained reviewed imports are authoritative at publication: no native scratch
  re-read is needed. Current target sources, staged reports and original admission
  presence/bytes still must exactly match. The bundle is checked before and after
  publication and receives no new checkpoint members; it is itself the checkpoint.
- Publication writes only the exact retained candidate, then invokes the ordinary
  runtime admission validator for this host, rechecks target sources/reports and
  verifies candidate bytes remain active. Missing reports are never repaired.
- Failure handling reads current active bytes before rollback. It restores exact
  original bytes or prior absence only while the active bytes are the transaction's
  candidate; an independently changed active record is retained and reported.
  The tests cover both original states, report drift and a foreign replacement.
  As with the existing recipe, source checks do not lock arbitrary external editors;
  no stronger filesystem compare-and-swap guarantee is inferred from this code.
- No changes to production startup admission gates, no Java execution and no
  automatic evidence approval were introduced. Historical admission1 conversion
  remains a separate recipe. Parent has synchronized the SOP and admission spec,
  including same-generation readiness and explicit implementation bounds.

## Verification and remaining gates

### Resumed Windows validation

Interpreter: `.tmp/validation-venv/Scripts/python.exe`, CPython 3.14 with pinned
PyYAML 6.0.3. Each command uses `-B`; all fixtures are disposable, and the harness
uses helper workloads rather than Minecraft. No reviewer product edits were needed.

| Command after interpreter | Result | Log |
| --- | --- | --- |
| `-B -m unittest tests.test_admission_publication -v` | 24 PASS, 439.212s, no skips | `.tmp/admission-publication-final-windows.log` |
| `-B -m unittest tests.test_instance_context -v` | 18 PASS, 83.505s, no skips | `.tmp/admission-context-final-windows.log` |
| `-B -m unittest tests.test_native_instance_acceptance -v` | PASS: 24 tests, 576.896s, 2 Linux-only skips | `.tmp/admission-native-harness-final-windows.log` |

The first command covers the real Windows `durable_replace` primitive for both
candidate and original bytes, active-platform replacement failure injection,
restoration of prior absence/present bytes, foreign replacement preservation and
the complete reviewed-bundle checks. The context suite confirms production
admission remains required and bound to exact sources/platforms.
The native harness suite exercises actual helper-owner startup, graceful stop,
confirmed process exit, generated final-generation evidence and publication into
a separate registered target. Its two skipped cases are Linux-owned listener
integration and the Linux alias fixture; they remain required Linux coverage.
All reviewer test sessions completed with exit 0; none remain running.

Full changed/new product/test Python AST parsing and in-memory compilation passed
for 42 files after the durable-helper, strict-cleanup and final fixture edits; log
`.tmp/review-python-syntax-final.log`. Scoped `git diff --check
HEAD` also passed. No configured standalone linter/static type checker exists.
The parent added explicit Windows WRITE_THROUGH/POSIX fsync requirements to the
admission spec, matching the implementation and the new regression.

Historical migration evidence: `.tmp/docs-history-windows.log` records 51 tests
PASS, one platform skip, 156.585s. After the Windows sharing-race fix changed the
shared durability helper, the reviewer repeated nine affected publication and
executable migration recipe cases: **9 PASS, 80.318s**, no skips, log
`.tmp/admission-durability-retry-windows.log`. These cover candidate/rollback
platform durability, prewrite preservation, postwrite restoration of absence and
exact original bytes, unrelated replacement retention, source-loss publication,
and migration success with held leases plus atomic-failure and postvalidation
restoration. The complete semantic suites above were not repeated because their
schema/provenance code did not change.

Independent inspection confirms that the shared Windows helper retries only
errors 5/32 with a one-second monotonic deadline, using the same source and
destination with unchanged REPLACE_EXISTING/WRITE_THROUGH flags. Nonretryable
errors propagate immediately and persistent denial still fails. Staged bytes
are not regenerated and there is no copy/delete or permission fallback. The
parent synchronized this contract into the admission/lifecycle specs. The
Python-entry implementer's final native/strict-cleanup nine-case run and
lifecycle/background/Python 29-test run pass (the latter skips one POSIX tmux
case). The reviewer independently passed all ten Windows process-ownership
cases after the helper fix. Their detailed evidence is recorded in the parent
integration report; no observed Windows blocker remains in that reviewed scope.

### Initial pause checkpoint (historical)

- Reviewer lint/type/syntax/tests: NOT RUN during the user pause. There is no
  separately configured project linter or static type checker; syntax and scoped
  diff checks remain part of the integration gate. Read-only inspection is not
  represented as executable verification.
- Implementer evidence before pause: 23 publication tests passed in 429.548s;
  after same-generation tightening, four focused publication/actual-harness
  roundtrip tests passed in 221.023s. Four-file AST parse and scoped diff check
  passed before pause. See `research/admission-implementation.md` for scope.
- Those passes predate the Windows durability correction. Its platform selection,
  pre/post-write failure and exact restoration tests must run after authorization
  resumes. Full native-harness, historical migration recipe, admission/context and
  affected lifecycle regressions remain outstanding, along with disposable Linux.
- No real native gameplay, production admission publication, commit or push was
  performed or authorized by this review.
