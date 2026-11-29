# Admission publication implementation

Date: 2026-11-29. Branch: feat/deployment-operation-boundaries.
Worktree: D:/Repositories/minecraft-asp-server/.tmp/deployment-operation-boundaries.
Delivered for independent review. Windows testing is paused by the user.
No production inputs, production admission or JVMs changed; no commit.

## Changes

- New scripts/admission.py implements exact schema1 review input and bundle.
  prepare requires an offline registered selected instance under deployment/root
  leases and proves prior child exit. It retains exact sources, staged reports,
  imports, candidate, input and original admission bytes or absence. Root adapter
  descriptor is canonical bytes with null source path. Output is new/private and
  disjoint from protected source/data/control/public/backup trees.
- Native claims require versioned actual-platform observation/candidate records,
  production_admission=false, observation_failed=false, retained manual pending
  checks and matching target descriptor/runtime/config-lock digests. Original
  reviewed reports must byte-match staged target copies for all ten categories.
  Each claimed platform needs its own observation and category mapping.
- Successful local readiness must belong to the final candidate's deployment,
  instance and generation. Final state is RUNNING/STOPPED with no last failure.
  observation_failed=false only means observation persistence succeeded, so it
  alone cannot authorize failed-only runs. Tests reject another candidate's or
  prior generation's RUNNING event. Real Owner._stop retains prepared while
  clearing child, preserving final instance/generation and frozen candidate.
- Bundle indexes have exact schemas, complete payload and filesystem membership,
  portable alias/device-safe names, SHA256/size verification and bounded reads.
  Reports/imports deduplicate SHA256 under a shared64MiB budget; each max8MiB.
  Admission/input/candidate max1MiB; source max16MiB/file and64MiB total; max4096
  payloads. Existing safe regular reader rejects links/hardlinks/special/races.
- publish requires exact reviewed manifest SHA256 and unchanged binding, sources,
  reports and original admission presence/bytes under the same offline leases.
  Retained imports are authoritative; native scratch may disappear after prepare.
  Publication installs only exact candidate admission, no reports. Validate/recheck
  afterward; on failure restore exact original bytes/absence only if active bytes
  remain this transaction's candidate. Independent replacements are preserved.
  Same-directory private temp, fsync/atomic replacement, POSIX directory fsync;
  bundle remains unchanged as checkpoint. No Java or automatic native approval.
- tests/native_instance_acceptance.py now outputs schema_version1 and actual
  collecting platform on candidate and observation records; pending/failed/false
  production-admission semantics preserved.
- New tests/test_admission_publication.py has23 test methods and many mutation
  subcases. tests/test_native_instance_acceptance.py adds version/platform checks
  and actual AcceptanceOwner/helper -> STOPPED observation -> separate registered
  target prepare/publish integration. Parent owns docs/specs; SOP CLI matches.

No edits to shared admission_evidence/observation/backup or Python/lifecycle/scene
modules. Native fixture evidence is explicitly synthetic, never production.

## Completed validation

Real Windows .tmp/validation-venv/Scripts/python.exe (CPython3.14/PyYAML6.0.3):

- python -B -m unittest tests.test_admission_publication -q:
  **23 PASS,429.548s**, session75632. Covers opaque original/absence preservation,
  native source loss, per-platform mapping, strict schemas, rehashed semantic
  tampering, manifest digest/membership, copy equality, source/report/negative
  state drift, held leases/live owner/registration/uncertain child refusal,
  pre/post-write failure, exact rollback and foreign-replacement preservation,
  hardlinks/limits/privacy, output no-overwrite/protection and sanitized CLI.
- After same-generation tightening, **4 PASS,221.023s**, session72393:
  - tests.test_admission_publication.AdmissionPublicationTests.test_wrong_platform_unversioned_failed_or_unobserved_candidate_refuses
  - tests.test_admission_publication.AdmissionPublicationTests.test_prepare_preserves_absence_and_publish_uses_exact_bytes_after_native_source_loss
  - tests.test_admission_publication.AdmissionPublicationTests.test_multi_platform_requires_actual_separate_observations_and_combined_report_equality
  - tests.test_native_instance_acceptance.NativeAcceptanceTests.test_actual_harness_owner_record_round_trips_reviewed_publication
  Real Owner integration used CandidateServices preparation with disposable
  helper workload/readiness, gracefully stopped and asserted actual child dead,
  released owner leases, and accepted its real generated record for a separate
  target with exact profile/locks. It does not establish native gameplay.
- Four edited/new Python files passed AST parse. Scoped git diff --check PASS;
  tracked native harness line endings retained without whole-file churn.

User pause arrived during session72393; interrupt sent immediately but it had
already completed successfully. No test sessions remain. No further tests started.

## Pending gates

- Independent static/code review.
- Full native-harness, historical admission1 migration, admission/context and
  broader lifecycle regressions not run by this agent after Windows pause.
  Linux checks pending (parent's disposable host unavailable at dispatch).
- Parent should add final failure-free, same-generation local readiness requirement
  to correspondence docs/spec; gameplay reports remain human reviewed.
- Source byte/count limits are conservative implementation bounds; shared catalog
  decoding/semantic readers are unchanged. Reports/admission retain approved bounds.
- No production rollout, real client evidence or native acceptance occurred.

## Independent review correction during Windows pause

Reviewer found that plain `os.replace` plus the Windows no-op directory fsync did
not meet the approved durable replacement contract. `_replace_bytes` now uses the
existing `instance_process_windows.durable_replace` on Windows (MoveFileExW with
REPLACE_EXISTING and WRITE_THROUGH), and retains `os.replace` plus parent fsync on
POSIX. Candidate installation and original-byte rollback share this function.

The prewrite-failure fixture now intercepts the actual platform replacement
primitive. Added a regression fixture that observes same-directory staged bytes
for candidate and restored original, asserts native durability dispatch, forbids
plain os.replace on Windows, and checks parent-sync dispatch on POSIX. The suite
now contains 24 methods; prior completed 23+4 results predate this narrow fix.
No tests or Python execution were run for this correction because Windows testing
is paused. The new durability regression and updated failure/rollback tests remain
pending execution with the other unresolved gates. No commit.
