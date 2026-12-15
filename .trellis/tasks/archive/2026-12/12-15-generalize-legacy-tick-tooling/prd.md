# Generalize legacy tick migration tooling

## Goal

Implement the locked Trials migration asset boundary: make the legacy tick
migration CLI generic over its inputs, keep its safety behavior, add durable
migration documentation, and leave large artifacts, map content, and production
state outside the repository.

## Confirmed Facts

- The design is locked by
  `.trellis/tasks/12-15-trials-migration-asset-boundaries/approval.md`.
- The current script has Trials-specific constants and a fixed
  `trials_arrival` destination:
  `scripts/migrate_legacy_block_ticks.py:24`,
  `scripts/migrate_legacy_block_ticks.py:996`,
  `scripts/migrate_legacy_block_ticks.py:1057`.
- The current tests cover the transformation and path-safety behavior with
  synthetic fixtures.
- The repository excludes `instances/`, `artifacts/`, `.tmp/`, and `*.jar`.

## Requirements

### R1. Explicit migration inputs

The CLI must require explicit source archive, source SHA-256, datapack path,
datapack name, output, and report inputs. It must not contain Trials-specific
archive paths, source hashes, or datapack names as defaults.

### R2. Preserve migration semantics

The generalized tool must retain the existing type mapping, priority
normalization, stale-tick preservation, strict NBT validation, world-only
packaging, path-safety checks, and atomic no-overwrite output behavior.

### R3. Update behavioral tests

The tests must use neutral fixture names and cover the new explicit-input
contract, safe datapack names, missing/mismatched hashes, output/input overlap,
and unchanged migration behavior. Unit tests must not require Paper, network,
real worlds, or production paths.

### R4. Durable spec and operator guidance

Add `.trellis/spec/backend/world-tick-migration.md`, link it from
`.trellis/spec/backend/index.md`, and add a concise operator-facing section to
`docs/SINGLE-WORLD-SOP.md`.

### R5. Repository-only release evidence

The migration task's `verification.md` may record source/tool/datapack/artifact
hashes and validation results, but the implementation must not add world
directories, ZIPs, full manifests, checksums, raw validation reports, datapacks,
JARs, or scratch worlds to Git.

### R6. Preserve deployment ownership

Do not modify `instances/trials`, the source archive, `artifacts/`, or
`trials_arrival`; do not perform a production cutover.

## Acceptance Criteria

- [ ] `scripts/migrate_legacy_block_ticks.py` has no Trials-specific default
  path, hash, or datapack name.
- [ ] `check` and `migrate` both accept explicit `--source-zip`,
  `--source-sha256`, `--datapack`, and `--datapack-name`; `migrate` requires
  explicit `--output` and `--report`.
- [ ] The existing migration/safety tests pass with neutral fixture names, and
  the new explicit-input contract tests pass.
- [ ] `.trellis/spec/backend/world-tick-migration.md` exists, is indexed, and
  captures the Paper failure mode and migration invariants.
- [ ] `docs/SINGLE-WORLD-SOP.md` documents the operator-facing boundary and
  points to the durable spec without duplicating it.
- [ ] No world, ZIP, full manifest, raw validation report, datapack, JAR, or
  production state is staged or committed.
- [ ] No production cutover is performed.

## Out of Scope

- Moving existing artifacts or changing their contents.
- Copying `trials_arrival` into the repository.
- Promoting or rebuilding the Paper validator.
- Changing runtime/backup/launcher behavior.
- Git commit or production cutover.
