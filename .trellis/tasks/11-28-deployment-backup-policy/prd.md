# Centralize deployment backup policy and migrate single-server operation

## Goal

Configure backup storage and policy once per deployment, with independent data
and snapshots per instance. Use the same explicit instance model for one or
many servers, so adding an instance does not duplicate storage policy.

## Background and authorization

On 2026-11-28 the user requested Trellis design, independent review, correction
and delivery for deployment-owned policy, instance-owned data and lifecycle
triggers. During review the user explicitly required no-catalog single-server
operation to migrate rather than remain compatible, and historical backup
support to live in a standalone legacy script outside core. These decisions
supersede the initial draft's compatibility proposal. The user subsequently
approved implementation; the reviewed Linux candidate is delivered. Windows
and native acceptance remain pending (research/verification.md).

Baseline: main at `6581d90`; related task: `11-28-single-jvm-instances`.
Current targets come from each settings document while retention/mirror/cold
controls come from environment. No actual catalog or host settings exists in
this checkout. Exact source anchors and affected consumers are recorded in
`research/repository-evidence.md`; review findings/resolutions are in research.

Windows tests remain paused. Native admission from the related task remains
pending; migration does not grant admission. No live settings, servers, saves,
backups, unrelated `extensions/` remnants or preserved journal stash may change.

## Requirements

| ID | Requirement |
| --- | --- |
| R1 | Each deployment declares one explicit catalog and one policy: destination bases, retention, mirror requirements and cold-start settings. No per-instance overrides or named policies. |
| R2 | Instances own rendering/resource-pack settings and data. Snapshot namespaces derive from deployment/instance identity, not repeated destination configuration. |
| R3 | All lifecycle, manual, wrapper and registered/raw writer routes use the declared model; no implicit unregistered/no-catalog operation or environment backup overrides. |
| R4 | Switch validates safety before interrupting A, proves exit and completes a fresh required snapshot before B. No policy disables that gate. Stop alone saves/exits without snapshot. |
| R5 | Policy is fixed for an owner/backup operation. Dispatch and leases prevent alternate gateways or owner-start races from changing it. Manual evidence uses one coherent checked selection. Status identifies effective policy; stop remains available for v2 backup-policy errors. |
| R6 | Current snapshots preserve data scope, ownership, locks, privacy and verification while recording actual policy. Core operates only on current format; historical data is neither rewritten nor pruned by current retention. |
| R7 | Missing/v1 catalogs receive actionable offline migration, not fallback. Stop/backup with prior release before upgrading. Preserve native saves/valid identities and require explicit reconciliation; no automatic host writes or history moves. |
| R8 | One independent read-only legacy script checks old flat/layout-2 history. Core has no legacy snapshot reader/copier dependency. Docs explain policy, settings, control, migration, rollback and historical limitations. |

## Acceptance criteria

| ID | Observable result | Requirements |
| --- | --- | --- |
| AC1 | Two instances share immutable policy with distinct namespaces; a third needs no policy copy. Missing/invalid/duplicate/unknown fields, per-settings backup and unsafe paths refuse. | R1, R2 |
| AC2 | Startup/backup/wrapper/scene/raw writer routes require v2 and agree on policy. Unmarked declared roots can be prepared offline; undeclared/nested roots cannot bypass selection. Missing/v1 catalogs and retired environment inputs have actionable errors. | R3, R7 |
| AC3 | Cold skip/interval never suppresses switch/manual. Stop timeout and required snapshot failure prevent B. Mirror outcomes and current-format retention match policy. | R3, R4, R6 |
| AC4 | Policy edit while A runs refuses switch/backup without interruption. Live-owner IPC and offline deployment/root leases close gateway/start races. Fresh manual sources never mix contexts. Mid-transition edits cannot redirect captured outgoing copy or launch mixed inputs; v2 stop/status survives policy/settings errors. | R5 |
| AC5 | Current hashes cover declared/resolved policy and options correspond. Core verifies/counts/prunes only layout3; old/unknown history stays untouched and grants no freshness credit. | R6 |
| AC6 | Disposable no-catalog/v1 fixtures follow documented offline migration to explicit v2 without save moves or admission bypass. Rollback documents adopted-root identity constraint. Legacy runtime/copier/cleanup paths are retired. | R3, R7 |
| AC7 | Standalone historical script detects corrupt/incomplete/unsafe flat/layout2, creates no files/locks and is never imported by core. Candidate source/candidate require v2, preserve isolation/evidence boundaries and disclose unapplied retention/cold policy. | R6, R8 |

## Out of scope

Velocity/performance research, named policies, per-instance overrides, schedules,
remote storage adapters, compression/deduplication, automatic restore/migration,
candidate pruning/freshness and broad control-plane redesign. Linux helper
tests/design review cannot close Windows or native admission acceptance gaps.
