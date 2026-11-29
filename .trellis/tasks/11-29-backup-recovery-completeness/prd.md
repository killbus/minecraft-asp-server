# Recoverable backups for deployment-local profiles

## Goal

An operator must be able to reconstruct the selected instance's declared inputs
and verify its captured acceptance evidence from a backup, with explicit external
requirements for secrets and runtime/tooling. Production profiles remain local
and ignored; publishing them in the public source repository is not a recovery
mechanism.

## Background

The user requested a design, independent review, corrections, and delivery before
implementation of the backup gaps found during profile publication correction.
Current layout3 preserves selected profile descriptor/admission/locks/templates,
settings, selected catalog mapping and native state. Capture excludes the full
catalog and evidence report bytes (`scripts/instance_backup.py:138`, `:205`).
Admission1 does not bind report content (`scripts/instance_context.py:535`).
Implementation identity can name a commit with different working bytes or hash
only one file (`scripts/instance_lifecycle.py:102`). Native collection excludes
root packs and external entry services (`scripts/instance_backup.py:346`). Existing
unadmitted instances cannot create a current core backup. Full evidence and
source anchors are in research/backup-recovery-audit.md.

## Requirements

- R1: Preserve the complete declared deployment catalog and explain its relationship
  to the selected instance and captured generation/offline observation. Other catalog
  entries must not imply backup coverage for those instances.
- R2: Preserve every report referenced by the captured admission record, with
  verifiable content integrity and safe, deterministic restoration information.
- R3: Make secret restoration requirements explicit. Do not silently collect process
  environment secrets or change existing literal settings behavior.
- R4: State exactly which implementation and runtime prerequisites remain external,
  how they are identified and verified, and when recovery is incomplete. Distinguish
  archive integrity from supplied external prerequisites and new-host acceptance.
- R5: Define old snapshot compatibility, retention/freshness behavior, source upgrade
  ordering, and migration without rewriting or deleting historical backup evidence.
- R6: Keep restore offline and deliberate; do not silently rebind deployment identity,
  overwrite unrelated local profiles, or claim old admission validates a new host.
  Permit a documented selected-only recovery when other declared instances' files
  are unavailable; the original complete catalog remains preserved as evidence.

## Acceptance Criteria

- AC1 (R1): A snapshot's full catalog is byte-preserved, integrity-checked and
  distinguishable from the selected-instance/runtime-generation mapping.
- AC2 (R2): Missing, changed, unsafe or corrupt admission report content cannot be
  accepted as intact captured evidence; shared report paths are handled consistently.
- AC3 (R3/R4): Recovery documentation and machine-readable metadata identify external
  prerequisites without exposing secret values in metadata/output or reading environment
  secrets. A clean source-loss exercise reconstructs selected declared inputs and
  verifies matching external tooling. Existing exact settings/native payload may
  retain sensitive values under private permissions.
- AC4 (R5/R6): Upgrade and recovery behavior for existing snapshots and admissions is
  specified, including failure before publication, stopped-instance boundaries and
  identity preservation.
- AC5: Design and implementation plan receive independent review, findings are
  resolved, and product code is unchanged until the user approves the final design.

## Out of Scope

- Velocity, multiple concurrent server JVMs, or new server engines.
- Publishing operational profiles or private acceptance reports.
- Automatically capturing environment secrets, adding a secret manager or encryption
  product, automatic restore, or rewriting historical archives in core.
- Performing current server admission/gameplay acceptance as part of design work.
- Backing up every catalog instance or all host/tunnel/TLS/pack assets in one snapshot.
- Automatically renewing admission or treating synthetic recovery fixtures as gameplay proof.

## Planning Status

Planning is authorized. Design and execution plan passed independent review after
all six major and two minor findings were resolved; see research/design-review.md.
PRD convergence and context-manifest validation passed. Implementation awaits the
user's subsequent approval of the final reviewed summary. Product source remains
unchanged by this task.
