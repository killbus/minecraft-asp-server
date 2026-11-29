# Implementation plan: recoverable local-profile backups

Status: implementation approved by the user on 2026-11-29 after final design
review and delivery. Work proceeds in the isolated feat/backup-recovery-completeness
worktree. Prior profile correction was delivered separately as commit 940afd1.

Completion: implementation, independent full-scope review, fixes and required
Windows/Linux checks are complete. See research/code-review.md and
research/implementation-verification.md for exact scope, counts, initial failure
attribution and final passes. Delivery includes no production upgrade/admission.

## Ordered work

1. Review and converge PRD/design. Resolve findings in task artifacts; curate both
   JSONL manifests. Record independent review and subsequent user approval.
2. Implement admission2 parsing and frozen safe report capture. Add focused tests
   for exact bytes, shared reports, aliases, malformed digests, limits and drift.
   Keep missing admission refusal and platform/lock gates.
3. Implement pure archived catalog validation, exact catalog capture, input inventory
   and tooling identity. Avoid probing archived paths or reading environment secrets.
   Integrate process-lifetime tooling freeze and fresh-operation drift checks while
   retaining stop/status and outgoing generation backup behavior.
4. Implement layout4 capture/verification and current read-only verify CLI. Include
   semantic cross-checks and exact envelope/source coverage. Keep publication/lease/
   permission/mirror contracts. Update current inventory/prune/freshness to version4.
5. Extend standalone legacy verifier for layout3. Document and test an explicit
   offline admission1->2 reviewed manual recipe with a private original and candidate.
   No historical parser in core, no missing-admission synthesis, no archive conversion.
6. Exercise a source-loss reconstruction fixture with multiple original instances
   and one selected-only working catalog. Verify external prerequisite reporting and
   path flavor portability. Confirm no automatic restore/admission or secret output.
7. Update profiles/settings guides, INSTANCE-SOP and lifecycle/config/backup specs
   from the reviewed contract. Include upgrade, same-root recovery, selected-only
   isolated recovery, tooling and secret prerequisites, and rollback instructions.
8. Independent full affected-scope check, fix and rerun relevant tests. Record Linux
   and Windows evidence honestly; unperformed native/gameplay tests remain explicit.
9. Commit/push approved changes. Deployment upgrade remains a separate controlled
   action with offline copies and explicit admission state; do not manufacture an
   admission for the current main instance merely to demonstrate the backup.

## Affected modules to inspect

- scripts/instance_context.py: admission, catalog decode, frozen source context.
- scripts/instance_backup.py: capture, layout verification, inventory and publication.
- scripts/instance_lifecycle.py: implementation identity, preflight, generation/manual paths.
- scripts/instance_guard.py and instance_process.py: reuse lease/identity primitives.
- scripts/host_settings.py, apply_config.py and entry_config.py: reuse precedence/ownership
  facts, avoid invoking secret resolution from capture/verification.
- Small focused module(s) for recovery/tooling data if separation materially improves
  testability; no general registry or provider framework.
- scripts/verify_backup.py, legacy_backup.py; no production admission-writer CLI.
- Existing context/backup/lifecycle/private-permission/legacy/candidate tests and fixtures.
- profiles/README.md, settings/README.md, docs/INSTANCE-SOP.md and relevant backend specs.

## Test matrix

| Contract | Required verification |
| --- | --- |
| Admission/report binding | Wrong/missing digest, empty/oversize report, shared path, aliases/hardlinks, mid-capture change; exact original bytes |
| Catalog coherence | Multiple declarations/default/timeouts retained, original bytes preserved, selected mapping agreement, frozen old policy vs safe current drift, valid external ../ paths, root-adapter admission mapping |
| Secret/input inventory | Literal/env/default/missing/CLI caveats, eager env ref, managed PACK_URL and entry, no env reads or value/hash disclosure |
| Tooling | Clean commit, modified relevant source, unrelated dirty docs, export/noGit, unsafe traversal/links/hardlinks, membership change, requirements agreement, owner drift, stopped-B manual flow and frozen generation |
| Snapshot4 | Exact envelope/semantic checks, missing/extra evidence, cross-platform syntax, unreadable traversal, private permissions and completion-last |
| Legacy separation | Real layout3 rules accepted only standalone, core skip/no credit/no prune, corrupt4 refuses, old history unchanged |
| Migration | Documented recipe tested on fixtures, stale/missing1 refusal, valid1 exact semantics preserved, private original/candidate, held leases, drift/atomic-write failures |
| Reconstruction | Remove original sources; recover selected profile/report/catalog inputs byte-for-byte, derive working one-instance catalog, reverify config/runtime with synthetic fixtures |

Run focused unittest modules first, then the repository's complete relevant Python
suite once the final change is assembled. Discover actual module names before
recording commands; don't substitute fixtures for native acceptance. Use
`python -m unittest discover -s tests` when applicable to final scope and document
platform skips/failures. Run `git diff --check` and available configured static checks.

## Rollback and checkpoints

- Planning phase has no product changes.
- Preserve old admission/implementation and existing backups before upgrade.
- On any provenance mismatch, refuse before publication and retain uncertain partials
  per existing policy. Never delete owner markers or move history to force success.
- Keep unrelated local Windows/Create/task/test changes out of commits.
- Stop owners before rollback; leave layout4 archives intact and restore only reviewed
  old source/admission pair. No runtime save downgrade or data migration in this task.
