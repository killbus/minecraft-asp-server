# Trials v1.1 `block_ticks ... No key p` investigation

Date: 2026-12-15

## Verdict

This is a native Paper 26.2 legacy-chunk migration defect exposed by old chunks
embedded in the author's v1.1 save. It is not caused by `trials_arrival`, a
server plugin, or a corrupted modern `block_ticks` list.

Paper does not merely warn and continue with the ticks intact. For every
affected chunk it:

1. Migrates an undated legacy `Level.TileTicks` list to `block_ticks`.
2. Leaves out the required integer `p` (tick priority), and in the tested path
   also mis-maps legacy numeric block IDs.
3. Fails to decode the resulting `block_ticks` list with the modern strict codec.
4. Logs the decode errors and replaces the **entire list** with an empty list.
5. Rewrites the chunk as DataVersion `4903` with `block_ticks: []`.

That is why a second boot is silent: the bad data was removed on the first
boot.

The v1.1 save should not be used for production cutover as-is. It starts, but
459 canonical chunks contain 1,733 legacy scheduled ticks that will be silently
discarded when those chunks are first loaded. A correct migration must preserve
the intended block/fluid type and set normal priority (`p: 0`), not just add a
p default.

## Scope and isolation

- Source archive:
  `.tmp/trials-of-the-past-52637-v1.1-r9201.zip`
- SHA-256 before and after investigation:
  `66cac803ba9cb450285222b70cdfca8cdf5fa59d47907dd660464aba93152074`
- Runtime used for tests:
  Java 25.0.4, Paper 26.2 build 135, existing `trials` plugin set.
- Tests ran only in disposable `.tmp/trials-v11-*` directories.
- `instances/trials` and the source archive were not modified.
- No Java process or listener on test port `25566` remained afterward.

## Native code path

Inspected from:
`.tmp/trials-v11-pilot-20261215-r2/versions/26.2/paper-26.2.jar`

- `net.minecraft.world.ticks.SavedTick.codec(...)` serializes `i`, `x`, `y`,
  `z`, `t`, and `p`.
- `p` is read with `TickPriority.CODEC.fieldOf("p")`; it is required and has no
  schema default.
- `TickPriority` is an integer from `-3` (`EXTREMELY_HIGH`) through `3`
  (`EXTREMELY_LOW`), with `0` meaning `NORMAL`.
- `SerializableChunkData.parse` reads `block_ticks` with
  `BLOCK_TICKS_CODEC` and falls back with `Optional.orElse(List.of())`.
- `CompoundTag.read` calls `DataResult.resultOrPartial(...)`. A failed list
  decode emits the logged `Failed to read field (...) : No key p` error and
  returns no value, causing the whole list to be replaced by `List.of()`.
- The legacy converter walker in
  `ca.spottedleaf.dataconverter.minecraft.versions.V1451$1` visits
  `Level.TileTicks` and changes only `i`; it does not add `p`.
- `ca.spottedleaf.dataconverter.minecraft.versions.V2842$1` renames
  `TileTicks` to `block_ticks` without adding `p`.
- No inspected tick migration supplies a default priority.

The converter also mis-maps old numeric `i` values in this legacy path. In
controlled tests:

| Legacy `i` | Intended block | Result after Paper migration |
|---:|---|---|
| 8 | flowing water / water | `minecraft:air` |
| 10 | flowing lava / lava | `minecraft:air` |
| 12 | sand | `minecraft:air` |
| 13 | gravel | `minecraft:air` |
| 51 | fire | `minecraft:dirt` |

The modern block-tick handler in `ServerLevel.tickBlock` checks
`currentBlockState.is(tickType)` before calling the block's tick method.
Therefore a retained tick whose type became `minecraft:air` or
`minecraft:dirt` at a fire/water/lava/sand/gravel position is a no-op. Merely
adding `p: 0` avoids the log but is not a semantically correct repair.

When a test chunk was pre-normalized with both a namespaced block name
(`minecraft:water`) and `p: 0`, Paper preserved the entry as
`minecraft:water` with `p: 0`. Water/lava entries still need classification as
block ticks versus fluid ticks during any real repair; the legacy loader has no
general conversion that proves that classification is correct.

## Source archive findings

Full canonical-region scan:
`research/legacy-tick-scan.json`

- 459 canonical chunks contain a legacy `Level.TileTicks` list.
- All 459 lists are non-empty, contain 1,733 total entries, and every entry in
  those lists lacks `p`.
- All 459 chunks have no `DataVersion` and use the old root
  `Level` / `TileTicks` schema.
- Overworld: 242 chunks, 1,075 ticks:
  - 8 (water): 463
  - 10 (lava): 297
  - 12 (sand): 7
  - 13 (gravel): 73
  - 51 (fire): 235
- The Nether: 217 chunks, 658 ticks, all 51 (fire).
- The End: none.

Block and block-entity summary:
`research/legacy-tick-blocks.json`

- The affected chunks contain 33 chests and 17 mob spawners.
- The affected chunks contain zero command-block block entities.
- A scan of all 1,180 command-block commands in the 164 canonical v1.1 region
  files found:
  - zero exact matches against the 1,733 affected coordinates;
  - zero command coordinate triples or selector coordinate triples inside an
    affected chunk.

Evidence:
`research/v11-command-audit.json`

Force-loading check:
`research/force-load-intersection.json`

- The overworld ticket store has 127 `minecraft:forced` tickets, but none of
  them points at an affected chunk.
- The Nether and End have no forced-chunk tickets.
- The 459 affected chunks therefore load through normal proximity/use or
  migration, not because they are permanently force-loaded. The original
  three Nether chunks appeared at startup because Paper's native world
  migration touched them on the first boot.

This rules out a direct command-block dependency in this save. It does not make
the loss harmless: the discarded entries are pending fire, liquid, sand, and
gravel physics updates. They may already have reached a stable visual state at
save time, or they may still have been pending when the chunk was saved. The
save does not support assuming the latter is safe.

## Controlled comparisons

### Original pilot load

In the first pilot boot, the only immediately migrated legacy Nether chunks
were three chunks in `r.0.-1.mca`. The exact before/after data is in:
`research/pilot-three-nether-before-after.json`

- Source: 9 pending `TileTicks` entries, all target fire (`51:15`), all without
  `p`.
- After the first Paper boot: DataVersion `4903`, `block_ticks: []`.
- Second boot: no warnings, because the list had already been discarded.

### Adding only `p: 0`

Disposable all-Nether p-only repair:

- `research/p-only-all-nether-migrated.json`
- `research/p-only-migration-samples.json`
- `research/p-only-all-nether-console.log`

The warnings disappeared when the affected chunks were loaded, and the entries
were retained, but all tested numeric IDs turned into `minecraft:air` or
`minecraft:dirt` with `p: 0`. The retained ticks therefore no longer match the
target block and do not reproduce the original scheduled update.

### Correct string ID plus `p: 0`

`research/string-repair-sample.json`

One disposable old chunk was pre-normalized with `minecraft:water` and `p: 0`.
After Paper migration, the entry remained `minecraft:water` with `p: 0`. This
proves the required shape, while still leaving the block-versus-fluid migration
decision for liquid entries as a separate repair step.

## Production recommendation

**Do not cut over production to the untouched v1.1 save yet.**

Acceptance criteria for an update should include:

1. Normalize all 459 legacy chunks before their first production load.
2. Map every legacy tick target to the correct modern block or fluid type;
   do not infer all types from the generic DataFixer result.
3. Supply `p: 0` for old entries that had no priority.
4. Preserve the server-specific `trials_arrival` datapack after replacing the
   world, as in the prior pilot.
5. Boot a disposable copy and confirm:
   - no `block_ticks ... No key p` errors for any affected chunk;
   - retained tick types match the blocks/fluids at their coordinates;
   - migrated entries are not silently rewritten as `air`/`dirt`;
   - the waiting-room, teleport target, and `trials_arrival` probes still pass.

The previous pilot proved startup and datapack compatibility only; it did not
prove that the legacy scheduled ticks were safely migrated. Production cutover
remains a separate operation requiring an offline backup and explicit approval.
