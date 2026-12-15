# Trials migration asset boundaries

## Goal

Establish a clean, first-principles ownership boundary for the assets produced by
the Trials v1.1 legacy-tick migration: reusable migration mechanics and durable
knowledge belong in the repository, while deployment content, mutable world
state, large binaries, and one-off validation evidence stay in operator-owned
artifact or backup storage.

This task defines and locks that boundary. It does not generalize the current
migration script, commit files, or perform a production cutover.

## Confirmed Facts

- The Trials v1.1 migration repaired 459 chunks and 1,733 legacy block-tick
  entries, preserved 27 pre-existing stale ticks, and packaged a world-only
  save with the server-added `trials_arrival` datapack.
- The delivered world is about 1 GB uncompressed and the ZIP is about 812 MB.
- The repository already excludes deployment/runtime and large-output paths:
  `instances/` (`.gitignore:3`), `*.jar` (`.gitignore:6`), `artifacts/`
  (`.gitignore:7`), and `.tmp/` (`.gitignore:11`).
- No map datapacks are tracked in this repository. `trials_arrival` currently
  lives only under the ignored production instance tree.
- The current migration script contains Trials-specific defaults and a fixed
  `trials_arrival` destination: `SOURCE_ARCHIVE` and `SOURCE_SHA256`
  (`scripts/migrate_legacy_block_ticks.py:24`) and the fixed pack prefix and
  destination (`scripts/migrate_legacy_block_ticks.py:996`,
  `scripts/migrate_legacy_block_ticks.py:1057`).
- The Paper no-tick validator was built as a disposable plugin under `.tmp/`;
  its JAR is version-specific and is not a supported repository runtime.
- Paper 26.2 drops a whole legacy `block_ticks` list when a required priority
  field is missing and can mis-map numeric legacy IDs. The migration contract
  therefore has durable, non-obvious knowledge that must survive beyond this
  one task.

## Requirements

### R1. Repository owns reusable mechanics and knowledge

The repository must contain the reviewable, versionable parts of the
migration: the migration tool, its behavioral tests, a durable spec for the
Paper tick migration invariants, operator-facing guidance where applicable, and
a small release/verification record.

### R2. The migration tool is generic over deployment inputs

The maintained migration tool must not embed Trials-specific archive paths,
source hashes, or datapack names. Source archive, expected source hash,
datapack input/name/destination, output, and report paths must be explicit
inputs or come from a caller-owned invocation record.

### R3. Durable knowledge is captured as a contract

The repository must record the non-obvious Paper behavior and the required
migration invariants: explicit legacy type classification, priority
normalization, preservation of pre-existing stale ticks, no tick execution
before migration, and world-only packaging.

### R4. Deployment content remains operator-owned

`trials_arrival` is deployment content, not generic server infrastructure. By
default it stays in an operator-owned content or artifact store and is passed
to the migration tool as explicit input with a recorded tree hash. The
infrastructure repository owns the input contract, not a copy of the pack.

### R5. Large binaries and generated evidence stay outside Git

The clean world directory, world ZIP, full `manifest.json`, `SHA256SUMS`, and
raw validation reports belong together in artifact or backup storage. They must
not be committed to Git or Git LFS. The repository may keep only a small
human-readable record of source identity, artifact hash, counts, and validation
outcome.

### R6. The Paper validator is evidence, not a supported runtime

The one-off Paper validator JAR and disposable validation worlds stay outside
the repository with the migration evidence. If no-tick Paper validation becomes
a recurring maintained operation, its source and pinned build recipe may be
promoted in a separate task; the JAR still remains a build artifact.

### R7. Repository records reference, but do not duplicate, artifacts

Any tracked record may point to an artifact identity and hashes, but must not
duplicate the artifact bytes or claim a path that is not reproducible from the
repository and declared inputs.

## Acceptance Criteria

- [ ] Every asset produced by the migration is assigned to exactly one owner:
  repository, artifact/backup store, or operator content store.
- [ ] The migration tool design has no Trials-specific defaults and names the
  explicit inputs required to reproduce a migration.
- [ ] The durable spec location and the operational guidance location are
  specified, with no reliance on an active task directory as the only home.
- [ ] `trials_arrival`, the clean world, the ZIP, the full manifest/checksums/raw
  validation report, and the Paper validator JAR have explicit external homes.
- [ ] The design says what a small in-repository release record may contain and
  what it must reference rather than copy.
- [ ] The execution plan can verify the boundary without changing production or
  committing large binaries.
- [ ] The design has no unresolved blocking open questions.

## Out of Scope

- Generalizing the migration script or changing any source code in this task.
- Committing, pushing, tagging, or creating a release.
- Moving or deleting the existing `artifacts/` or `.tmp/` outputs.
- Copying `trials_arrival` into this repository.
- Promoting the Paper validator source or building it again.
- Production cutover or changes to `instances/trials`.
