# Deployment operation boundaries

Status: implementation and Linux/Windows validation complete; AC1-AC8 passed.
User authorized advancing the discussed corrections on
2026-11-29. This task owns their integrated design and acceptance, not the
unrelated `config-bundle` task selected by a prior session fallback.

## Goal

Operators can protect a stopped instance before runtime admission, publish
Minecraft-owned resource packs independently of the tunnel provider, and invoke
the supported entry without manually activating Python. Formal production
startup/switch still requires reviewed, exact-profile native admission.

## Background and confirmed decisions

- Production `main` is stopped on e2c0cca, has no admission, and holds its local
  Paper26.2b135 profile and settings outside Git tracking. A verified external
  offline checkpoint exists from the preceding rollout. No native acceptance is
  implied by successful source deployment or configuration checks.
- `scripts/instance_backup.py:219` currently requires valid admission even for an
  offline copy. Startup and scene preflight also require it, intentionally.
- `scripts/serve_packs.py:26` rejects serving an instance/source/control/backup
  directory. Independent shared HTTP service across switches remains desirable.
- `scripts/scenes/frpc-shared-tcp.sh:172` still defaults to `server/packs`, which
  conflicts with the current instance-directory restriction. Pack assets belong
  to the Minecraft deployment, not `~/asp-frpcs`.
- Shell entrypoints call bare `python3`; manually activating a venv does not
  reliably choose the interpreter inside an existing tmux server.
  `scripts/serverctl.py:157` also uses `_base_executable`, bypassing the selected
  venv. A native Windows probe confirms that venv launcher and actual owner PID
  differ, so the fix must preserve both environment and ownership proof.
- Public source must contain examples and contracts, not production profiles,
  settings, pack ZIPs, secrets or acceptance reports.

## Requirements

| ID | Requirement |
| --- | --- |
| R1 | Production start and switch-target preflight retain reviewed admission, exact source/runtime integrity, platform, registration, ownership and native readiness gates. No bypass flag or automatic admission creation. |
| R2 | A safely stopped declared instance with valid catalog/profile/settings/locks/templates and matching installed runtime can be backed up before admission or with stale/invalid admission. Capture truthful acceptance status and available safe evidence; verified recovery data does not grant runtime admission. This is not damaged-source salvage. |
| R3 | Backup keeps deployment/root ownership, immutable source observations, byte-integrity checks, private permissions, completion-last publication, mirror and retention behavior. Unsafe or unreadable sources must not silently become absent evidence. |
| R4 | Provide a documented, executable path from isolated preparation and native evidence to a reviewed admission candidate and deliberate publication. Existing records are preserved; fixture success cannot stand in for gameplay evidence. |
| R5 | Public resource-pack artifacts belong to the deployment. Instance/world settings select them; a persistent independent HTTP service publishes stable immutable names. Default entry invocation needs no tunnel-owned asset directory or ad-hoc pack path override. |
| R6 | Explicit local pack references cover default and every named world of the selected instance. Preserve exact referenced bytes and membership, classify remote-only references as external, and isolate publication from mutable/private inputs. Missing or corrupt required local bytes refuse a complete snapshot; unreferenced/other-instance assets are outside its coverage. |
| R7 | Entrypoints select one validated Python interpreter and propagate it explicitly through preflight, lifecycle, pack server and tmux processes. No manual `source` or implicit package installation at launch. |
| R8 | Define versioned snapshot evolution and a controlled, reversible production rollout. Preserve historical snapshots and existing private deployment inputs; no live migration or save downgrade. |

## Acceptance criteria

| ID | Observable outcome | Requirements |
| --- | --- | --- |
| AC1 | Missing/stale/invalid admission still refuses production startup/switch while status/stop and preparation remain available. | R1 |
| AC2 | Offline backup and independent verification succeed for safe instances with absent or stale admission, preserve exact inputs and truthfully report unadmitted status; no admission is written. | R2,R3 |
| AC3 | Busy/orphaned ownership, linked inputs, source drift, unsafe report references and incomplete copies cannot publish a successful archive. | R3 |
| AC4 | The SOP and tooling expose preparation, evidence review, candidate inspection and explicit publication with no automatic approval or gameplay claims. | R4 |
| AC5 | Owned pack serving uses the deployment directory by default, keeps URLs/content stable across instance switches and serves no private instance inputs. | R5 |
| AC6 | Recovery tests remove original selected inputs and required pack bytes, reconstruct from saved evidence with original asset names, and separately enforce admission before startup. Default/inactive-world packs are covered; unreferenced/remote assets are not falsely claimed. | R2,R6,R8 |
| AC7 | A scene with an already-running tmux server using a different PATH executes all Python components with the selected interpreter; missing dependencies refuse before sidecars. | R7 |
| AC8 | Linux and Windows applicable tests pass with honest native-test limitations; independent design/code review and rollout evidence identify all remaining prerequisites. | R1-R8 |

## Out of scope

Velocity, another Minecraft engine/version, running two production JVMs,
automatic native acceptance, signed approvals, a secret manager, HTTP/CDN
downloads at backup time, a pack builder or garbage collector, arbitrary damaged-
source salvage, automatic restore/rebind, and production startup.
Actual gameplay requires separate real-client evidence. No blanket cleanup of
unrelated worktrees, task records or historical backups.

## Delivery ownership and acceptance mapping

| Child | Requirements | Primary acceptance |
| --- | --- | --- |
| `11-29-offline-protection-packs` | R1-R3,R5,R6,R8 | AC1-AC3,AC5,AC6 |
| `11-29-admission-publication` | R1,R4,R8 | AC1,AC4 |
| `11-29-python-entry-environment` | R7 | AC7 |
| Parent integration/review | R1-R8 | AC8 and all cross-child interactions |

Each child has a separate executable plan and curated context. The integrated
design defines one archive transition, review/publication contracts and rollout
constraints. Independent design review is recorded in `review.md`; implementation
requires the final planning review. There are no unresolved product decisions.
