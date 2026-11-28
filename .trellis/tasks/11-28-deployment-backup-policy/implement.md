# Implementation plan — reviewed Linux candidate delivered

## 1. Unified contexts and policy

- [x] Add pure frozen BackupPolicy decoder/canonicalization and effective policy
  fingerprint. Resolve paths once at context boundaries.
- [x] Require catalog v2 operationally; remove implicit legacy runtime context
  and host-settings backup. Keep narrow v2-only status/stop control reference
  and independent profile/admission v1.
- [x] Derive namespaces, extend validate_sources, freeze/check owner policy.
  Reject retired env at clients and owner mutations; stop/status independent.
- [x] Require registered or uniquely declared v2 raw-writer context, allowing
  offline preparation before runtime/admission. Keep exact old root marker
  rebind only for explicit offline adoption.

## 2. Lifecycle, gateway and snapshot core

- [x] Shared serverctl/wrapper/raw dispatcher: live-owner IPC before root lease,
  fail closed on uncertain evidence, offline deployment-then-root leases through
  copy/prune. Guard internal direct-copy capability.
- [x] Manual backup selects/captures/checks one fresh context under leases;
  refuse declaration/binding drift. Keep outgoing generation evidence separate.
- [x] Policy drives cold/switch/manual, revalidation/recovery and same-selection,
  preserving preflight-before-interruption and fresh required snapshot.
- [x] Emit layout3 with hashed catalog2 policy/bases; assert options/request
  correspondence by operation. Core inventory/verification/pruning only current.
- [x] Leave old/unknown history untouched without old-format decoding, freshness
  credit or pruning. Preserve creation-owned partial cleanup safety.

## 3. Historical tool and consumers

- [x] Standalone standard-library legacy_backup.py: explicit-path read-only flat
  and layout2 verifier/report. No core dependency, mutation/locks/restore/prune.
- [x] Remove instance_legacy_backup runtime copier and obsolete destination/
  cleanup entrypoints. Move current path/tree primitives from backup_settings
  to neutral ownership; historical parsing only in standalone script.
- [x] Update scenes, pack selection/serving, install/apply and wrappers. Pure
  artifact checks may remain generic without implicit runtime contexts.
- [x] Candidate/source v2 before scratch writes; shared frozen policy/mirror
  semantics; always fresh, no prune, cold/keep explicitly unapplied. Separate
  captured policy from actual path/source-isolation safety rechecks.

## 4. Examples, docs and executable specs

- [x] Catalog v2 example; minecraft-server example only values/resource_packs.
  No actual host configuration generated.
- [x] SOP: prior-release stop/backup, two migration source cases, reconciliation,
  root adoption, history locations, retired env, policy restart, admission
  blocker, rollback after marker adoption and standalone history verification.
- [x] Current docs stop advertising no-catalog operation or old cleanup. Keep
  explicitly historical docs labeled. Restore requires v2 before running again.
- [x] After verified implementation, sync lifecycle/startup/config/scene specs.
  Executable contracts now match the implemented candidate.

## 5. Required tests — Linux complete; Windows/native pending

| Group | Required observations |
| --- | --- |
| Policy/context | Strict keys/types/duplicates; missing catalog/policy; v1 refusal; immutable sharing; namespaces; collision/nesting/aliases; pure decoder; host backup rejection. |
| Lifecycle | Cold enable/interval; fresh switch/manual; timeout/failure; optional/required mirrors; pre/post-preflight policy drift; topology/protected-path drift refuses captured copy; no mixed recovery; actual v2 CLI stop/status with broken backup/settings/env. |
| Dispatch/manual | All routes agree with owner while A runs; failed IPC/uncertain evidence refuses; owner-start race and deployment/root ordering; coherent edited settings; declaration/root drift and edits during capture. |
| Migration/writers | Missing/v1 refusal; explicit migrated root/data unchanged; pre-admission adopt/install/apply but startup/backup gate; undeclared/nested/cross-checkout raw paths; no implicit fallback; adopted-marker rollback constraint. |
| Current snapshots | Layout3 exact envelope/manifest/COMPLETE/identity; policy/options; tamper refusal; pure evidence verification with Windows paths on Linux and unavailable/removed recorded targets; safe retention; removed targets untouched; mixed history counts/prunes only verified3 and grants no old freshness credit. |
| Legacy tool | Valid flat/layout2; bad hashes/file sets/COMPLETE/identity; traversal/links/junctions/hardlinks/special refusal; host-independent archived paths; unsupported current format refuses; no writes/locks/core imports. |
| Candidate | Source/candidate v2 before scratch writes; full base isolation; shared decoder; helper A-B-A; mirrors; always fresh/no deletion; disclosed unapplied settings; mid-switch capture; no admission; resilient stop. |

Run focused disposable Linux tests, then relevant/full Linux gate once:

```text
python3 -B -m unittest tests.test_instance_context tests.test_instance_backup tests.test_instance_switch tests.test_instance_lifecycle tests.test_instance_guard tests.test_instance_entrypoints tests.test_native_instance_acceptance
python3 -B -m unittest discover -s tests -p "test_*.py"
python .trellis/scripts/task.py validate .trellis/tasks/11-28-deployment-backup-policy
git diff --check
```

Add policy and standalone-history suites. Migrate old operational fixtures to
v2; retain historical fixtures only for the legacy tool and current-core
non-deletion boundary. Include host-settings, apply/install/pack/raw writer,
background and scenes. Windows runtime tests stay paused; no Paper/Geyser or
production operations. Document/schema checks are not runtime acceptance.
Record any recurring known baseline website-helper error separately.

## 6. Gates and rollback points

- [x] Independent design re-review, fix findings, converge PRD, deliver final
  summary and obtain subsequent implementation approval.
- [x] Only then task.py start, Trellis implementer and independent code checker.
- [x] Fix findings, justified regressions and required gate; sync specs, commit
  coherent code/docs/tests/evidence and journal.
- [ ] Windows/native admission remain pending. Archive only when acceptance is
  satisfied; an implementation candidate does not imply rollout.

High-risk files: context/guard, dispatcher/lifecycle, snapshot inventory/
provenance, legacy verifier, candidate harness and raw writers. Keep old
release/configuration for migration. No real-data migration or rollback during
implementation.

Final evidence: research/verification.md and research/implementation-review.md.
User implementation approval followed the design PASS on 2026-11-28.
