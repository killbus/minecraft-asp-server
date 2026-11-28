# Static test coverage review during implementation

Review scope: changed tests versus committed baseline and approved implement.md
matrix. Read-only source inspection; no Windows/runtime tests. This is a
work-in-progress gap inventory, not the final code-check verdict. Tests worker
confirmed a dedicated `test_backup_policy.py` suite and historical-entrypoint
replacement are in progress; those files were not yet on disk at inspection.

## Preserved and deliberately retired baseline behavior

- `test_instance_backup.py`: substantive old copy scope, namespace identity,
  mirror, busy lease, exact envelope, permissions and path/retention safety
  assertions remain. Most diff is line-ending churn; ignore-space diff showed
  58 added / 33 removed lines. Layout expectation changes from 2 to 3.
- `test_old_partial_history_is_untouched_and_current_cleanup_is_confined`
  intentionally reverses old layout2 partial deletion, matching the new design.
  The old required-snapshot environment-ignore test correctly becomes retired
  environment refusal plus a fresh switch assertion.
- `test_instance_context.py` missing-catalog success is replaced by migration
  refusal/no created state. Existing explicit native-save and admission checks
  now use declared/admitted fixtures, preserving their purpose.
- Apply/install/guard fixtures now declare catalog2. Generic renderer/runtime
  assertions survive, but preparation uses `bind_identity`, so these suites
  alone do not prove the operator's unmarked migration/adoption path.
- New candidate source/candidate missing/v1 tests assert refusal and unchanged
  scratch bytes. Existing candidate A-B-A and resilient stop remain present.
- Old `test_backup_settings.py` still imported the removed module and old
  `test_single_world_scripts.py` still exercised retired implicit operation at
  inspection. Replace these with current contract tests, not skips preserving
  stale expected behavior. The tests worker has this replacement queued.

## Priority safety cases to establish before delivery

| Priority | Missing evidence at inspection | Concrete acceptance test |
| --- | --- | --- |
| High | New dispatcher has no callers exercised by the existing snapshot suite. `test_instance_entrypoints` records start/scene routing, not real manual backup dispatch. | Execute serverctl backup, backup wrapper and declared raw-root routes for stopped B while A owns the deployment. All reach authenticated owner IPC before root leasing. Failed IPC, missing/inconsistent owner evidence or held deployment lease must never enter direct copy. Offline copy holds deployment then root through copy/prune; a simultaneous owner cannot start. |
| High | Existing `HelperServices.prepare/revalidate/snapshot` bypass production policy functions. Old switch tests cannot prove policy freezing. | With actual catalog contexts and real `Services`, edit keep/targets/cold/mirror fields while A runs; both same-selection and A-to-B switch fail before announce/stop. A valid policy-only edit after confirmed A exit keeps A's captured copy destination, then refuses B/recovery; changing old base into protected data/settings/control refuses copy. |
| High | New manual-context and capture path is not covered by old generation provenance test. | Stopped B with consistent settings edits is captured from one fresh context. Declaration/root/profile/identity drift refuses. Edit settings/source bytes during capture/copy and assert no completed mixed snapshot or pruning. Check an internal direct copy cannot use wrong/unheld/root-only leases. |
| High | Migration fixture setup binds identity directly; no end-to-end migration source cases yet. | Missing/v1 operational CLI/writer calls refuse before lock/output/data mutation. Explicitly declare the unchanged old root, prepare/adopt with no runtime/admission, then use guarded apply/install. Exact old implicit marker may rebind; foreign/mismatched marker refuses. Undeclared/nested/cross-checkout raw paths cannot acquire a second root. Startup/current backup stay admission gated. |
| High | Old layout2 partial preservation alone does not establish all current retention boundaries. | Namespace containing completed valid2, broken2, flat, unknown, foreign3 and owned3: only verified owned3 count/prune. Old COMPLETE freshness never skips cold copy. Recognized corrupted/incomplete3 refuses and preserves all history. Removed destination remains untouched. |
| Medium | Narrow-control helper alone cannot prove actual CLI uses it. | Actual `serverctl status/stop` through authenticated helper owner with invalid policy, old settings backup, unsafe/unavailable backup disk and nonempty retired env succeeds without loading those inputs; malformed JSON/control and missing/v1 still refuse. Mutation commands refuse the same invalid inputs. |
| Medium | New snapshot fixture helper rewrites policy and hashed provenance together. | Raw `create_snapshot` mismatch tests bypass `configured()`: reject supplied keep/mirror/interval/required disagreement, policy-versus-hashed mapping mismatch, changed resolved paths, unsupported catalog schema. Verify archived Windows paths on Linux without opening them or resolving credentials; tampered policy metadata must fail. |
| Medium | Candidate baseline only copies one target; no newly required policy/mirror observations yet. | Candidate primary/optional/required mirror outcomes, always-fresh snapshots with keep/cold disabled, no pruning, truthful unapplied-policy label, safe post-stop policy change uses captured base and later refuses mixed revalidation. Reassigned protected base/source isolation fails before copy. |

Policy suite also needs strict leaf presence/types/duplicates/unknown keys,
empty versus nonempty retired env (including `0`), immutable shared identity,
pure decoding/fingerprinting, and host-settings backup rejection. The tests
worker explicitly confirmed these, narrow CLI control, context binding,
captured topology and manual dispatch are being added in the dedicated suite.

## Review implications

Do not treat a larger green legacy-suite count as sufficient evidence for the
new dispatcher, owner lifetime and migration contracts. Retain integration
assertions at the boundaries above while using mocks for Java/native runtime.
This review does not request Windows/native execution; those remain paused or
separately pending. Parent and test worker received the priority list during
implementation. Final checker should reconcile this inventory against the
completed test files and Linux results, closing covered rows rather than
reporting this intermediate absence as a permanent defect.

## Final reconciliation

The completed policy/dispatch/capture/current-history/candidate tests and final
524-test Linux run close the implementation gaps inventoried above. See
implementation-review.md and verification.md for reviewed boundary coverage and
remaining Windows/native acceptance. This inventory describes the earlier
implementation checkpoint, not unresolved final findings.
