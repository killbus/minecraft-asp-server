# Technical Design: Generalized Legacy Tick Migration Tooling

## §1 Inherited Design and Scope

This task implements the design locked in
`.trellis/tasks/12-15-trials-migration-asset-boundaries/design.md`
(SHA-256 `da77e18ce6993132db47436a9aef87687750aebb0e66c3262ee1592a026513d2`,
approval round 2).

The implementation changes only repository-owned source, tests, and durable
documentation. It does not move artifacts, import `trials_arrival`, promote the
Paper validator, commit, or touch `instances/trials`.

## §2 Modules and Responsibilities

| Module | Responsibility |
| --- | --- |
| `scripts/migrate_legacy_block_ticks.py` | Generic offline migration of legacy `Level.TileTicks` into a new world-only output. It validates explicit source and datapack inputs and writes an audit report. |
| `tests/test_migrate_legacy_block_ticks.py` | Pin the generic CLI contract, transformation semantics, stale-tick behavior, path safety, and world-only packaging with synthetic fixtures. |
| `.trellis/spec/backend/world-tick-migration.md` | Normative migration contract and Paper failure-mode knowledge. |
| `.trellis/spec/backend/index.md` | Discoverability entry for the new spec. |
| `docs/SINGLE-WORLD-SOP.md` | Operator-facing offline preparation instructions and external-storage boundary. |
| `.trellis/tasks/12-15-trials-v11-legacy-tick-migration/verification.md` | Historical migration record; clarify that its tool hash identifies the tool version used to produce the existing artifact, not the later generalized CLI. |

## §3 CLI Contract

### §3.1 Required arguments

Both subcommands require:

```text
--source-zip PATH
--source-sha256 HEX
--datapack PATH
--datapack-name NAME
```

`migrate` additionally requires:

```text
--output PATH
--report PATH
```

`check` is read-only. It may write a report only when `--report` is supplied.
`migrate` is the only command that may stage and rename a new world output.

### §3.2 Datapack name normalization and validation

Add a small pure helper in the migration module that validates
`--datapack-name` as exactly one safe path segment:

- non-empty;
- no forward or backward path separators;
- not `.` or `..`;
- no NUL or control characters;
- no absolute path or platform drive prefix;
- no leading/trailing whitespace.

The helper returns the validated segment. It is called before any output or
report write. The destination is `datapacks/<datapack-name>/` in the output
world and in the audit report. No Trials-specific pack name is retained.

## §4 Dependency Direction and Data Flow

The CLI depends only on the Python standard library and explicit caller inputs.
Tests depend on the CLI and temporary fixtures. The durable spec and SOP
depend on the CLI contract and observed Paper behavior. No module reads a
release record, production instance, or artifact directory to infer inputs.

```text
explicit source archive + explicit source hash
  + explicit datapack tree + explicit datapack name
  -> validation and world-only transform
  -> new output tree + audit report
```

The existing `SOURCE_ARCHIVE` and `SOURCE_SHA256` module constants are removed.
The fixed `"trials_arrival"` prefix and destination are replaced by the
validated `datapack_name` parameter threaded through:

- `process_source(...)`
- `report_document(...)`
- `run(...)`
- `main(...)` as needed

## §5 File-Level Changes

### §5.1 `scripts/migrate_legacy_block_ticks.py`

1. Remove `SOURCE_ARCHIVE` and `SOURCE_SHA256` and any Trials-specific
   `trials_arrival` literal.
2. Make `--source-sha256` and `--datapack-name` required in `common_parser`.
3. Add the datapack-name validator and call it before path/output validation
   and before reading the source archive.
4. Pass the validated name into `process_source`, `report_document`, and the
   audit `datapack.destination` field.
5. Replace the fixed source-pack prefix check and fixed destination with the
   explicit name while preserving the existing tree-digest conflict checks.
6. Preserve the existing exit-code behavior, error messages’ intent, atomic
   staging, no-overwrite rule, and NBT/anvil behavior.

### §5.2 `tests/test_migrate_legacy_block_ticks.py`

1. Rename the temporary datapack fixture from `trials_arrival` to a neutral
   name such as `example_pack`; pass `--datapack-name example_pack` in the
   helper.
2. Update assertions and conflict fixtures to use the explicit name.
3. Add parser tests that missing `--source-sha256` or `--datapack-name` is
   refused.
4. Add validation tests for empty, `.`, `..`, separator, absolute, and
   control-character datapack names; ensure no output is created.
5. Keep or extend tests for source-hash mismatch, existing output refusal,
   output/input overlap, conflicting source datapack, zero-length regions,
   stale ticks, unknown IDs, mixed tick representations, and priority bounds.
6. Do not add tests requiring Paper, network, a real world, or production
   paths.

### §5.3 Durable spec and index

Create `.trellis/spec/backend/world-tick-migration.md` with the repository's
spec structure:

- scope/trigger and CLI signatures;
- Paper failure mode and why missing `p` drops the entire tick list;
- explicit legacy ID mapping and fail-closed unknown IDs;
- priority normalization/preservation, stale-tick retention, no-tick
  preparation, and world-only packaging;
- ownership boundary: repository mechanics, operator content, external
  artifacts, and validator evidence;
- validation matrix, required tests, and wrong/right examples.

Add an active index row in `.trellis/spec/backend/index.md`.

### §5.4 Operator SOP

Add a concise subsection under the save-preparation guidance in
`docs/SINGLE-WORLD-SOP.md` explaining:

- migration is offline and uses a disposable/artifact output;
- source archive and datapack are explicit external inputs;
- `check` before `migrate`;
- Paper validation uses disposable copies;
- world ZIP, manifest, checksums, raw reports, datapack, and validator JAR stay
  outside Git.

Do not duplicate the complete NBT contract in the SOP; link to the durable
spec or state the contract summary.

### §5.5 Historical verification record

Update only the one statement in
`.trellis/tasks/12-15-trials-v11-legacy-tick-migration/verification.md` that
claims the manifest’s migration-tool hash matches the current file. Clarify
that the manifest records the tool version that produced the artifact at
packaging time; the later generalized CLI intentionally has a different hash
and the artifact is not rewritten.

## §6 Validation and Error Behavior

| Condition | Required behavior |
| --- | --- |
| Missing explicit source/datapack policy argument | argparse refusal; no output |
| Invalid datapack name | `MigrationError` before source read or output staging |
| Source hash missing/mismatched | refuse before output |
| Datapack tree conflicts with source ZIP | refuse before output |
| Output exists or overlaps an input | refuse before staging |
| Unknown tick ID / mixed tick representation / invalid priority | fail closed |
| Valid migration | identical transformation and stale-tick reporting as the locked design |

## §7 Acceptance Mapping

| PRD criterion | Design landing point |
| --- | --- |
| No Trials defaults | §3, §5.1 |
| Explicit CLI inputs | §3.1, §5.1 |
| Neutral tests and new policy coverage | §5.2 |
| Durable spec and index | §5.3 |
| SOP boundary guidance | §5.4 |
| Historical record correctness | §5.5 |
| No binaries/content/production changes | §1, §2, §7 |

## §8 Non-Goals and Rollback

The existing artifact bundle is not rebuilt or moved. The source archive and
`trials_arrival` are not copied into Git. The Paper validator remains external.
If implementation fails, revert only the generalized CLI/tests/spec/docs
changes; the existing artifact and production world remain unchanged.
