# Design review resolutions

Planning baseline: main at `6581d90`. No implementation/tests/native operations.
Independent review is recorded in `design-review.md`; final re-review PASS,
with no unresolved blocking design findings. Implementation remains unapproved.

## First-pass findings

| Finding | Resolution in revised design | Later validation |
| --- | --- | --- |
| D1 High: wrappers/raw backup bypass owner policy and race owner startup | Section 4 defines one authenticated dispatcher before root lease; offline deployment-then-root leases through copy/prune; direct internal copy requires capability; uncertain owner fails closed. | Same P0-to-P1 refusal on serverctl/wrapper/raw B, failed live IPC, uncertain evidence, owner-start race and stopped-B success through A owner. |
| D2 Medium: manual context/provenance can mix cached and fresh inputs | Section 4 requires fresh selection/capture under leases, binding/declaration comparison and source checks around capture; outgoing running generation retains separate captured evidence. | Settings edits consistently observed; declaration/root drift and during-capture edit refuse or produce coherent checked evidence. |
| D3 Medium: candidate retention lacks deletion contract | Section 9 defers candidate pruning/freshness, always copies freshly, discloses unapplied keep/cold settings; shares mirror outcomes and immutable policy. | No candidate history deletion, all mirror outcomes, fresh copies and applicability labels. |

Section 5 also limits captured continuation to safe valid policy-only drift.
Recheck current topology/protected paths before snapshot effects; new overlaps
or unreadable declarations refuse instead of authorizing writes using stale
protected-path evidence. Candidate isolation follows the same boundary.
Section 7 specifies pure host-independent archived policy/path verification;
recorded Windows/POSIX paths do not require current catalogs or destination disks.

## User corrections superseding the initial draft

1. No-catalog single-server operation must migrate, not remain compatible.
   Core requires catalog v2, including one-server deployments and raw writers.
   Old operational copier/environment/cleanup branches are removed. Preserve
   only exact offline root-marker adoption as a migration operation.
2. Historical backup support belongs in one standalone legacy script, outside
   core. New snapshots are layout3; core verifies/counts/prunes only layout3.
   The standalone read-only tool handles flat/layout2. Old histories are never
   moved, converted, counted for current keep/freshness or pruned automatically.

Consequences: stop/backup using prior release before replacing code; new core
does not retain no-catalog/v1 stop/status or candidate source-inventory adapters.
Candidate source must migrate to v2 first. Keep minecraft-server example as
instance-only settings rather than adding a duplicate template. Rollback after
implicit-root adoption must account for its new explicit identity. Startup and
current snapshot admission checks remain intact and pending.

## Planning convergence

PRD rewritten against final Goal/Background/Requirements/Acceptance/Out-of-scope
structure, preserving R1-R8 and AC1-AC7 mapping and repository-evidence anchors.
Technical choices and migration consequences are specified in design, execution
and test ordering in implement. No blocking product question is held aside;
the final reviewed design still requires user approval before implementation.
