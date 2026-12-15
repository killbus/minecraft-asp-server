# Asset Inventory for Trials v1.1 Migration

Date: 2026-12-15

## Observed repository policy

- `instances/` is ignored (`.gitignore:3`).
- `*.jar` is ignored (`.gitignore:6`).
- `artifacts/` is ignored (`.gitignore:7`).
- `.tmp/` is ignored (`.gitignore:11`).
- `git ls-files` contains no `trials_arrival`, `.mcfunction`, or other map
  datapack paths.

## Assets produced by the migration

| Asset | Current location | Nature | Ownership implication |
| --- | --- | --- | --- |
| Legacy tick migration script | `scripts/migrate_legacy_block_ticks.py` | Python standard-library transformation logic | Repository candidate, but currently has Trials-specific constants and a fixed `trials_arrival` destination (`:24`, `:996`, `:1057`) that must be parameterized first. |
| Migration tests | `tests/test_migrate_legacy_block_ticks.py` | Synthetic behavioral tests | Repository candidate alongside the generalized tool. |
| Planning and verification documents | `.trellis/tasks/12-15-trials-v11-legacy-tick-migration/`, `.trellis/tasks/12-15-trials-migration-asset-boundaries/` | Task history and evidence | Task-local provenance; reusable rules must be distilled into `.trellis/spec/`. |
| Clean world directory | `artifacts/trials-v11-clean-20261215/trials/` | 664 files, about 1 GB uncompressed, mutable game state | External artifact/backup storage; not Git. |
| World ZIP | `artifacts/trials-v11-clean-20261215/trials-v11-clean.zip` | About 812 MB binary | External artifact/backup storage; not Git or Git LFS. |
| Full manifest | `artifacts/trials-v11-clean-20261215/manifest.json` | Per-file hashes and artifact metadata | Keep with the ZIP in external artifact storage. |
| Checksums | `artifacts/trials-v11-clean-20261215/SHA256SUMS` | Generated artifact checksums | Keep with the ZIP in external artifact storage. |
| Raw validation report | `artifacts/trials-v11-clean-20261215/validation-report.json` | Paper and functional validation results tied to one artifact | Keep with the ZIP in external artifact storage. |
| `trials_arrival` datapack | `instances/trials/trials/datapacks/trials_arrival/` | Server-specific map/deployment content | Operator content store/repository; migration consumes explicit path and records tree hash. |
| Paper validator source | `.tmp/trials-v11-validator-src/` | Version-specific disposable plugin source | One-off audit evidence unless a future task promotes a maintained validation tool. |
| Paper validator JAR | `.tmp/trials-v11-validator-build/trials-tick-validator.jar` | Build artifact tied to Paper internals | External build/artifact evidence; never Git. |
| Disposable Paper migration worlds and logs | `.tmp/trials-v11-clean-20261215/paper-*/` | Scratch runtime data and logs | External evidence; not repository source. |
| Source author archive | `.tmp/trials-of-the-past-52637-v1.1-r9201.zip` | Untouched third-party binary input | External input with SHA-256; not repository source. |

## First-principles separation

The repository owns behavior that can be reviewed, tested, and evolved without
the deployment: parsing, validation, mapping, atomic writing, and the normative
contract. The deployment owns the map, datapack, player world state, server
configuration, and the particular binary bundle produced from them. Evidence
that describes a binary stays with that binary; the repository only needs
enough identity and outcome information to explain and reproduce the decision.
