# World tick migration

## 1. Scope / Trigger

Applies to offline migration of legacy Java `Level.TileTicks` in a Minecraft
world ZIP before Paper 26.2 first loads the save. The maintained entry point is
`scripts/migrate_legacy_block_ticks.py`; its behavioral contract is pinned by
`tests/test_migrate_legacy_block_ticks.py`.

This contract does not cover live-world edits, plugin state, runtime upgrades,
or production cutover. It also defines the repository boundary for migration
artifacts: repository-owned mechanics and knowledge stay in Git; map content,
world archives, generated reports, and validator binaries remain external or
operator-owned.

## 2. Signatures

```text
python scripts/migrate_legacy_block_ticks.py check \
  --source-zip PATH --source-sha256 HEX \
  --datapack PATH --datapack-name NAME [--report PATH]

python scripts/migrate_legacy_block_ticks.py migrate \
  --source-zip PATH --source-sha256 HEX \
  --datapack PATH --datapack-name NAME \
  --output PATH --report PATH
```

- `--source-zip` is the untouched author archive containing one save root and
  exactly one `level.dat`.
- `--source-sha256` is the required expected SHA-256 of that archive. There is
  no map-specific default.
- `--datapack` is the required real directory for one operator-owned datapack.
- `--datapack-name` is required and must be one safe path segment. It names the
  destination `datapacks/<name>/`; there is no hardcoded map pack name.
- `check` writes no world output; it may write a report only when `--report` is
  supplied.
- `migrate` requires a new `--output` and a `--report` outside inputs and output.
- Exit `0` means success, exit `1` means a `MigrationError`, and argparse
  validation failures exit `2`.

## 3. Contracts

**Paper failure mode and no-tick rule.** Paper 26.2 expects scheduled tick
entries in `block_ticks` to carry a namespaced string `i` and an integer
priority `p`. Older chunks can still have `Level.TileTicks` with numeric block
IDs and no `p`. On conversion, Paper logs `No key p` for such a chunk and
discards that chunk's entire pending `block_ticks` list; terrain remains. Do not
rely on first startup to discover or repair this loss. Migrate the archive
offline, before any server tick runs, and validate the result on a disposable
copy.

**Explicit type mapping and fail-closed behavior.** Only these legacy numeric
IDs are recognized and converted to namespaced scheduled-tick types:

| Legacy ID | Normalized type |
| --- | --- |
| `8` | `minecraft:water` |
| `10` | `minecraft:lava` |
| `12` | `minecraft:sand` |
| `13` | `minecraft:gravel` |
| `51` | `minecraft:fire` |

Already-namespaced tick types are accepted only when they are one of those same
five types. Unknown numeric or namespaced types, malformed types, missing
required tick fields, and chunks mixing `Level.TileTicks` with modern
`block_ticks` or `fluid_ticks` are refused. Do not guess a replacement or
silently drop an entry.

**Priority normalization.** A missing `p` becomes integer `p: 0`. An existing
integer `p` in Paper's valid range `-3..3` is preserved, re-encoded as `TAG_INT`
if necessary. Non-integer or out-of-range priorities fail closed.

**Surgical NBT mutation.** Migration changes only `Level.TileTicks[*].i` and
`Level.TileTicks[*].p`. All other NBT must remain unchanged; any unexpected
diff aborts the migration. An entry that needs repair but lies outside its
owning chunk fails closed. An already-safe pre-existing out-of-chunk entry is
retained and reported as outside the chunk for Paper to filter.

**Stale ticks.** If the block currently at a tick's coordinates does not match
the scheduled type, the entry is preserved and reported as `stale: true`. Never
delete or reclassify stale ticks during migration.

**World-only packaging and immutability.** The source archive is never modified;
its hash is checked before and after the run. `migrate` writes to a private
staging directory beside the target and renames it only after successful
completion. Existing output is never overwritten. Output must not be under
`instances/` or overlap an input, and a report must be outside the output and
inputs and must not already exist.

**World content rules.** Preserve the complete save tree under its single
`level.dat` root, except that `session.lock` and `level.dat_old` are excluded.
Any non-directory path under `players/` is refused. The explicit datapack is
copied to `datapacks/<name>/`; if the source archive already contains that
datapack, its file set and every file must match the explicit input. Refuse
links, junctions, special files, duplicate or case-colliding ZIP members, path
traversal, drive-qualified or non-portable names, and unsafe datapack names.
Zero-length region files are preserved.

**Ownership boundary.** The repository owns the generic CLI, synthetic tests,
this spec, operator guidance, and a small verification record containing
hashes and outcomes. The operator or external artifact store owns the author
archive, datapack bytes, clean world directory, world ZIP, full manifest,
checksums, raw validation report/logs, Paper validator source/JAR, scratch
copies, and production `instances/` data. No world, ZIP, full manifest,
checksum bundle, raw report, datapack, or validator JAR belongs in Git.

**Paper validation evidence.** Validation runs on disposable copies using the
pinned Paper version. Record the validator identity or build hash,
before/after tick counts, and the absence of `block_ticks ... No key p` and
validator-failure markers. Production cutover remains a separate operation:
stop the server, verify a recoverable backup, replace the world, then inspect
startup logs.

## 4. Validation & Error Matrix

| Condition | Required behavior |
| --- | --- |
| Missing required CLI argument | Argparse refusal, exit `2`; no output or report |
| Unsafe datapack name | Refuse before reading the source archive or staging output |
| Malformed or mismatched `--source-sha256` | Refuse before output; source archive remains unchanged |
| Missing/invalid ZIP, wrong save root, unsafe member, or player state | Refuse without creating output |
| Datapack missing, linked, or containing special files | Refuse without creating output |
| Source archive contains a different datapack file set or bytes | Refuse in both `check` and `migrate` |
| Output exists, is under `instances/`, or overlaps an input | Refuse before staging |
| Report exists or lies inside output/input | Refuse before staging |
| Unknown tick type, missing tick field, mixed tick representation, or invalid priority | Fail closed |
| Tick needing repair lies outside its owning chunk | Fail closed |
| Already-safe out-of-chunk tick | Preserve and report it for Paper filtering |
| Valid `check` | Scan only; write no world, and write a report only if `--report` was supplied |
| Valid `migrate` | Atomically publish a new world-only tree, then write report |
| Zero-length region file | Preserve it unchanged |

## 5. Good / Base / Bad Cases

- Base: an author ZIP and an explicitly supplied datapack are checked with
  their known source hash, then migrated to a new artifact path outside Git.
- Good: missing priority becomes `p: 0`, an existing valid priority is
  preserved, stale ticks remain present and are reported, and the datapack is
  copied to `datapacks/<explicit-name>/`.
- Good: the migrated world is loaded and saved on a disposable no-tick Paper
  copy, compared with the migration report, then archived with its manifest and
  checksums outside Git.
- Bad: starting Paper on the legacy save first and relying on conversion while
  its `block_ticks` list is discarded.
- Bad: deleting or reclassifying stale ticks, guessing an unknown type ID, or
  dropping a whole chunk to silence `No key p`.
- Bad: writing migration output under `instances/`, overwriting an existing
  output, or storing a world, ZIP, datapack, raw report, or validator JAR in Git.

## 6. Tests Required

`tests/test_migrate_legacy_block_ticks.py` must use synthetic fixtures with
neutral names and no Paper, network, real world, or production paths. Coverage
must include:

- complete legacy numeric and namespaced conversion, unaffected chunk payload
  preservation, and source-archive immutability;
- stale-tick preservation/reporting and namespaced ticks that need only `p`;
- unknown type, mixed tick representation, malformed NBT, and priority bounds;
- safe out-of-chunk retention, zero-length regions, empty NBT lists, and
  conflicting source datapacks in `check` mode;
- missing required arguments, unsafe datapack names, hash mismatch, existing
  output, output/input overlap, report-inside-input, ZIP traversal, and player
  state;
- absence of Trials-specific defaults in the maintained CLI and tests.

## 7. Wrong vs Correct

Wrong: launch the legacy world in Paper and assume its converter repairs the
tick list. Correct: run `check`, then `migrate` offline before the first tick,
and verify the result on a disposable Paper copy.

Wrong: make migration "lossless" by erasing stale, unknown, or out-of-chunk
entries. Correct: preserve and report stale or already-safe entries, and fail
closed when an entry's meaning or placement cannot be proven.

Wrong: carry map archives, `trials_arrival`, full manifests, or the validator
JAR in the repository so a migration can be reproduced. Correct: keep those
external or operator-owned and retain only generic tooling, durable contracts,
and a small hash-based verification record in Git.
