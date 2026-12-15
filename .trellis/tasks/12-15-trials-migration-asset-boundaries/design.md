# Technical Design: Clean Boundaries for Trials Migration Assets

## §1 Design Goal and Decision Traceability

This design defines where each asset from the Trials v1.1 legacy-tick migration
belongs, so that the repository stays small and reviewable while migration
evidence remains auditable.

The boundary is derived from the repository's actual responsibility:

- reusable migration mechanics and durable migration knowledge are source,
  reviewable, and testable (PRD R1, R2, R3);
- world saves, generated archives, raw evidence, and Paper-specific validation
  builds are deployment artifacts or runtime data (PRD R5, R6);
- `trials_arrival` is map/deployment content, not server infrastructure
  (PRD R4);
- a tracked release record may identify an artifact, but must not duplicate it
  (PRD R7).

Repository evidence for this boundary is the existing ignore policy
(`.gitignore:3`, `.gitignore:6`, `.gitignore:7`, `.gitignore:11`) and the
absence of tracked map datapacks. The current migration script is untracked and
still contains Trials-specific defaults (`scripts/migrate_legacy_block_ticks.py:24`,
`scripts/migrate_legacy_block_ticks.py:996`,
`scripts/migrate_legacy_block_ticks.py:1057`), so it must be generalized before
it becomes a maintained repository asset.

## §2 Non-Goals

- No source-code edits, script generalization, or test renames in this task.
- No Git commit, push, tag, release, or branch switch.
- No moving, deleting, or repackaging the existing `artifacts/` or `.tmp/`
  outputs.
- No copy of `trials_arrival` into this repository.
- No promotion or rebuild of the disposable Paper validator.
- No production cutover and no writes to `instances/trials`.

## §3 Modules and Single Responsibilities

### §3.1 Repository modules

| Module or asset | Location | Single responsibility |
| --- | --- | --- |
| Legacy tick migration CLI | `scripts/migrate_legacy_block_ticks.py` | Parse a source ZIP and explicit datapack input, validate and normalize legacy tick NBT, write a new world-only output and audit report. It must not know a map name, deployment path, or production instance. |
| Migration behavioral tests | `tests/test_migrate_legacy_block_ticks.py` | Pin the transformation, safety, path, and packaging contracts with synthetic fixtures; do not depend on real worlds, Paper, network, or operator paths. |
| Durable migration spec | `.trellis/spec/backend/world-tick-migration.md` | Define the normative Paper tick-migration invariants, CLI contract, validation matrix, and wrong/right examples for future maintainers. |
| Spec index entry | `.trellis/spec/backend/index.md` | Make the new migration spec discoverable from the backend guidelines index. |
| Operator guidance | `docs/SINGLE-WORLD-SOP.md` | Explain the offline preparation step and the external artifact/content locations to an operator; link to, rather than duplicate, the normative spec. |
| Release/verification record | The migration task's `verification.md` (for example `.trellis/tasks/<migration-task>/verification.md`, archived by Trellis) | Record source identity, tool and datapack hashes, artifact identity, counts, and validation outcome without embedding the artifact or its full manifest. |

### §3.2 External ownership domains

| Asset | Owner and home | Boundary rule |
| --- | --- | --- |
| Untouched author archive | External caller/operator input (for example a staged `.tmp` input or operator artifact store) | The archive is input, not repository source. The migration and release record identify it by name and SHA-256; the repository never stores its bytes. |
| `trials_arrival` datapack | Operator content store or content repository | The infrastructure repository owns the explicit input and tree-hash contract, not the pack bytes. The migration CLI receives the pack path and safe destination name. |
| Clean world directory and world ZIP | Artifact/backup store | Mutable game state and large binaries are never committed to Git or Git LFS. |
| Full `manifest.json`, `SHA256SUMS`, raw `validation-report.json` | Artifact/backup store, colocated with the world ZIP | These describe a specific binary artifact and must travel with it. They are not repository source. |
| Paper validator source, JAR, scratch worlds, and logs | One-off audit/artifact evidence | The JAR is a build artifact. Source and build recipe are promoted only if no-tick Paper validation becomes a maintained recurring operation, in a separate task; even then the JAR stays external. |
| Production native save and server runtime | Operator deployment (`instances/`) | The repository may describe or validate its boundary, but never owns or versions the live world or plugin state. |

## §4 Dependency Direction and Forbidden Edges

### §4.1 Allowed dependency direction

The intended dependency DAG is:

1. The migration CLI depends only on Python standard-library facilities and
   explicit caller-provided inputs.
2. Tests depend on the CLI and synthetic fixtures.
3. The durable spec and operator guidance depend on the CLI contract and the
   observed Paper behavior; they do not depend on a particular artifact path.
4. An artifact manifest depends on the source archive hash, migration-tool hash,
   datapack tree hash, and validation outputs.
5. A small repository release record depends on the artifact identity and
   hashes, and may reference the spec and operator guidance.

The data flow is one-way:

```text
source archive + explicit datapack input + expected hashes
  -> migration CLI
  -> new world-only output + audit report
  -> disposable no-tick Paper validation
  -> external artifact bundle
  -> small repository release record
```

### §4.2 Forbidden reverse edges

- The migration CLI must not read a repository release record, a fixed
  `artifacts/` path, or a production instance to discover its inputs.
- The CLI must not know `trials_arrival`, `trials-of-the-past`, or a Trials
  source URL/hash.
- The artifact bundle must not require repository source edits to be
  interpreted; it carries the tool hash and validation evidence it describes.
- The production runtime and launchers must not depend on task directories or
  migration evidence to start.
- The durable spec must not depend on an active task directory as its only copy
  of the migration contract.

## §5 Migration CLI Contract

### §5.1 Required inputs and explicit policy

The maintained CLI must expose deployment policy through arguments rather than
module constants:

```text
python scripts/migrate_legacy_block_ticks.py check \
  --source-zip PATH --source-sha256 HEX \
  --datapack PATH --datapack-name NAME [--report PATH]

python scripts/migrate_legacy_block_ticks.py migrate \
  --source-zip PATH --source-sha256 HEX \
  --datapack PATH --datapack-name NAME \
  --output PATH --report PATH
```

- `--source-zip` is required and names the untouched author archive.
- `--source-sha256` is required; there is no Trials default and no implicit
  fallback to the current file hash.
- `--datapack` is required and names the operator-owned pack directory.
- `--datapack-name` is required, is a single safe path segment, and determines
  the destination `datapacks/<datapack-name>/`.
- `--output` is required for `migrate` and must be a new path. The CLI must not
  overwrite an existing world.
- `--report` is required for `migrate`; `check` may omit it or emit a report to
  an explicit path.
- All output paths are caller-owned. The CLI must not infer that an output
  belongs under `artifacts/`, `instances/`, or `.tmp/`.

The `check` and `migrate` subcommands are intentionally separate: `check`
performs a read-only validation of the declared inputs, while `migrate` is the
only mode allowed to stage and write a new output tree.

The CLI must reject an unsafe datapack name, a missing or mismatched source
hash, an output that overlaps the source or datapack input, a symlink or
junction input, a duplicate/case-colliding archive member, and any unexpected
world root. The existing world-only, NBT-preservation, stale-tick, and atomic
staging semantics remain unchanged.

### §5.2 What the CLI does not do

- It does not boot Paper or execute any server tick.
- It does not inspect a production world to infer missing inputs.
- It does not decide artifact retention, upload a ZIP, or write a repository
  release record.
- It does not own or embed the Paper validator.

## §6 Durable Spec and Release Record

### §6.1 Normative spec

The new `.trellis/spec/backend/world-tick-migration.md` is the durable contract
home. It records:

- the Paper 26.2 failure mode and why a missing priority field drops the whole
  `block_ticks` list;
- the explicit legacy type mapping and the rule that unknown IDs fail closed;
- priority normalization and preservation of existing valid priorities;
- preservation and reporting of pre-existing stale ticks;
- the no-tick preparation rule and the disposable-copy validation rule;
- the world-only packaging and clean-policy rules;
- the boundary between repository mechanics, operator content, and external
  artifacts.

The spec must be linked from `.trellis/spec/backend/index.md`. A task directory
may contain research and verification history, but it is not the only copy of a
reusable rule.

### §6.2 Operator guidance

`docs/SINGLE-WORLD-SOP.md` gets a short operational section only when the
generalized CLI is implemented. It tells the operator where the source archive,
datapack input, and external artifact bundle live, and what validation evidence
to retain. It must not duplicate the complete NBT contract from the spec.

### §6.3 Small release record

The repository retains the migration task's `verification.md` as the small
human-readable record (or the corresponding tracked task/archive record for a
recurring migration). It may contain:

- source archive name and SHA-256;
- migration-tool SHA-256 and datapack tree SHA-256;
- artifact name, ZIP SHA-256, compressed/uncompressed sizes, and file count;
- migration counts and stale-tick count;
- Paper no-tick validation outcome and datapack functional-probe outcome;
- artifact-store location or owner and date.

It must not contain the world bytes, the full per-file manifest, raw server
logs, or the Paper validator JAR. The full `manifest.json`, `SHA256SUMS`, logs,
and raw validation report remain in the artifact bundle.

## §7 Validation and Error Contract

### §7.1 Boundary checks

- The CLI must run without network access and without Paper.
- Unit tests must use synthetic region/ZIP fixtures and must not require
  `instances/`, `artifacts/`, `.tmp/`, Java, or Paper.
- A static review or test must confirm the maintained script has no
  `trials_arrival`, `trials-of-the-past`, or hardcoded source hash defaults.
- A boundary review must confirm no large artifact or map datapack is staged
  for Git.

### §7.2 Paper validation evidence

Paper validation is a separate, disposable-copy step. Its evidence must record
the pinned Paper version, the validator identity or build hash, the before/after
tick counts, and the absence of `block_ticks ... No key p` and validator-failure
markers. The JAR and scratch worlds stay with the artifact evidence, not in the
repository.

### §7.3 Error behavior

| Condition | Required behavior |
| --- | --- |
| Trials source/hash or datapack name is not supplied | Fail before reading or writing the world; no module default. |
| Datapack name contains a path separator, `.`/`..`, or invalid segment characters | Fail before creating output. |
| Source hash or datapack tree hash differs from the supplied/expected value | Fail without creating or replacing output. |
| Output path already exists or overlaps an input | Fail; do not overwrite. |
| Unknown legacy tick ID, mixed representation, or invalid priority | Fail closed; do not guess or silently drop. |
| Paper no-tick validation fails | Keep the artifact out of the release record; preserve the failure evidence for investigation. |

## §8 Compatibility and Rollback

- The existing Trials artifacts under `artifacts/` remain untouched and can be
  verified with their existing manifest/checksum evidence.
- The current migration script is untracked; retiring its implicit Trials
  defaults is an intentional pre-promotion change, not a compatibility break
  for a maintained public CLI.
- If a future implementation of the generalized CLI fails validation, revert
  only the code/tests/spec change; the external source archive, datapack, and
  artifact bundle remain unaffected.
- No production rollback procedure changes in this task. A later cutover still
  requires stopping the server, verifying a recoverable backup, swapping the
  world directory, and checking startup logs.

## §9 Acceptance Matrix

| PRD acceptance criterion | Design landing point | Mechanical falsifier |
| --- | --- | --- |
| AC1: every asset has one owner | §3.1, §3.2 | Inventory review finds no asset listed in two ownership domains or omitted. |
| AC2: tool has no Trials defaults | §4.2, §5.1, §7.1 | CLI parsing and a repository search find no hardcoded Trials path/name/hash defaults. |
| AC3: durable spec and operator guidance have stable homes | §3.1, §6.1, §6.2 | Spec exists at the declared path, is indexed, and is not only under a task directory. |
| AC4: external homes are explicit | §3.2, §6.3 | Review confirms world/ZIP/manifest/checksums/report/datapack/validator JAR are outside Git. |
| AC5: release record references rather than copies | §6.3, §7.1 | Record contains hashes/outcomes and no binary or full manifest payload. |
| AC6: boundary verifiable without production change | §7.1, §8 | Validation plan uses synthetic fixtures and disposable evidence; no `instances/trials` write. |
| AC7: no blocking open questions | §1, §2, §5, §8 | Design review reports no unresolved blocking question. |

## §10 Scope Control

This design deliberately stops at the asset boundary. It does not add a new
plugin, change launcher behavior, change backup/restore semantics, or introduce
a second migration system. The future implementation is limited to making the
existing migration mechanics generic, documenting the contract in its durable
home, and moving the release record toward references rather than artifact
duplication.
