# Design: Trials v1.1 legacy tick migration

## 1. Boundary and deliverables

This is an offline world preparation operation. The migration reads two
immutable inputs:

1. `.tmp/trials-of-the-past-52637-v1.1-r9201.zip`, pinned to SHA-256
   `66cac803ba9cb450285222b70cdfca8cdf5fa59d47907dd660464aba93152074`.
2. The existing
   `instances/trials/trials/datapacks/trials_arrival/` tree, read only.

It writes staging and validation state under `.tmp/` and a versioned package
under ignored `artifacts/`. The final package has this shape:

```text
artifacts/trials-v11-clean-<stamp>/
  trials/                      # only deliverable directory
  trials-v11-clean.zip         # ZIP root contains only trials/
  manifest.json
  SHA256SUMS
  validation-report.json
```

The deliverable is world-only. `trials/` can later replace the production world
while retaining a separate plugins/runtime environment. It has no server
configuration, profile, plugin directory, logs, credentials, or runtime files.
Cutover remains a separate, stopped-server operation outside this task.

## 2. Clean-source composition

The archive contains distribution notes outside one native save root. The tool
extracts only the single directory containing `level.dat`; it does not flatten
or package the surrounding author distribution folder.

The source save already contains empty `players/` directories. The rule is
stricter than relying on that accident:

- never import anything from production except the exact `trials_arrival`
  directory;
- refuse non-empty author `players/` content rather than silently packaging
  player state;
- do not package `session.lock` or `level.dat_old`, which describe a previous
  process or previous `level.dat` rather than portable world state;
- preserve every other source world path, including all dimensions, `data/`,
  entities, block entities, command blocks, functions, tags, and metadata.

`trials_arrival` is copied byte-for-byte into `datapacks/trials_arrival/`. If
the author save already contains that path, byte equality is required or the
run refuses with both digests. No other production datapack is inherited.

All ZIP and directory paths are validated before use. Absolute paths, `..`,
duplicates, case-fold collisions, links/junctions, and special files refuse.
The output path must not exist and must not overlap either input or
`instances/`.

## 3. Offline NBT repair

The tracked utility is `scripts/migrate_legacy_block_ticks.py`, using only the
Python 3.11 standard library, with tests in
`tests/test_migrate_legacy_block_ticks.py`.

Its command has separate read-only check and mutate modes. Mutate mode:

1. verifies the source ZIP digest before extraction and again after completion;
2. extracts into an isolated staging directory and locates exactly one primary
   save;
3. scans every region storage root, including overworld, Nether, End, and
   `dimensions/<namespace>/<path>/region`;
4. inspects every present chunk before changing any region;
5. writes a sibling staging tree, validates it, and only then atomically
   promotes it to the requested fresh output path.

The utility never edits the archive or an extracted source tree in place. It
has no overwrite/force option. A failed run leaves source and any prior output
byte-identical.

### Tick conversion

Paper 26.2 expects every scheduled tick to carry a valid priority in `p`.
The old `Level.TileTicks` list is repaired in place, preserving the legacy
container so Paper's own DataFixer performs the root-schema conversion. The
offline tool does not synthesize a modern chunk layout around an unconverted
root.

Only these legacy numeric block IDs are accepted:

| Legacy `i` | Current scheduled type | Originally intended block family |
| --- | --- | --- |
| `8` | `minecraft:water` | water |
| `10` | `minecraft:lava` | lava |
| `12` | `minecraft:sand` | sand |
| `13` | `minecraft:gravel` | gravel |
| `51` | `minecraft:fire` | fire |

For each entry, the tool validates a chunk-relative target position and the
current chunk block palette at that position, then replaces only `i` with the
namespaced value. The explicit legacy-to-modern mapping is authoritative even
when the current block differs: a stale pending tick whose block changed before
save time is part of the original saved state and becomes a Paper no-op, so
discarding or reclassifying it would change that state. The report records
whether the current target matches the originally intended family and flags
pre-existing stale/no-op entries for audit. A namespaced value already present
is accepted only when it is one of the five expected values. Unknown numeric
IDs, unknown namespaces, malformed fields, and coordinates outside the chunk
refuse the entire run when that entry requires an edit. An already
namespaced/prioritized legacy entry outside its containing chunk is left
byte-for-byte unchanged for Paper's normal per-chunk filtering; the report
records it as `in_chunk: false` rather than silently moving or deleting it.

Absent `p` becomes integer `0` (`NORMAL`). An existing `p` is preserved only
when it is an integer in the modern valid range; malformed or out-of-range
values refuse. A chunk containing both `Level.TileTicks` and modern
`block_ticks` is a mixed representation and refuses rather than risking
double migration.

Other tick fields and unknown extra tags are preserved. Multiple legitimate
ticks at one position are not collapsed. The report records each source tick's
dimension, chunk, position, old/new type, target block, time, and old/new
priority using stable identifiers, so the complete set can be compared before
and after Paper conversion.

Region files without affected chunks are copied byte-for-byte. In affected
region files, unaffected chunks retain their original compressed payload bytes
even if their sector location changes. For changed chunks, a structural NBT
comparison permits only the documented `i` and `p` edits; compression framing
is not confused with world-data change.

## 4. No-tick Paper migration and validation

Starting a normal server on every affected chunk would load the repaired ticks
and then execute them. A migrated result verified that way would no longer
contain the ticks being tested.

Paper therefore runs against disposable copies through an isolated validator
that, during server enable and before the first server tick, reads the listed
stored chunks through Paper's chunk storage map, applies Paper's native
upgrade and strict chunk codec, serializes them, records the resulting tick
set, and halts before the tick loop begins. It does not create a tickable
`LevelChunk`. The validator is validation-only, pinned to
the installed Paper 26.2 runtime, and never enters the world package. If the
runtime cannot perform this exact no-tick path, implementation stops for plan
review; a normal boot of the deliverable is not an acceptable fallback.

Three copies have distinct jobs:

1. **Migration copy:** Paper migrates the repaired legacy chunks and saves
   them. This no-tick output is the source of the final `trials/` world.
2. **Round-trip copy:** Paper loads that saved copy without ticking, saves it
   again, and verifies that all ticks remain. It must not be promoted.
3. **Functional copy:** only this copy may run the server tick loop. It proves
   that Paper loads without the warning, `trials_arrival` is enabled, its
   functions load, and its start/tick probes behave as before. The report
   records probe observations, not assumptions from file presence alone.

Each run has its own directory, minimal local properties, loopback-only
networking, no production plugins, and no credentials. The suite compares the
ordered tick multiset by dimension, chunk, position, type, trigger time, and
priority. Missing, additional, retargeted, or priority-changed entries fail
unless individually identified as a Paper rule and explicitly accepted before
packaging. The initial target is zero unexplained differences.

Paper 26.2 also performs its native `WorldFolderMigration`, which moves
canonical dimensions under `dimensions/minecraft/...`. The saved migration
candidate, including that native layout change, is the source of the packaged
`trials/` world; the pre-Paper repaired staging tree is never packaged.

Logs from both no-tick runs are scanned for `block_ticks`, decoded-entry, and
`No key p` failures. Success requires no such event, not merely a non-zero
server exit after startup.

## 5. Packaging and evidence

After validation, the saved migration world is cleaned again for portable
runtime artifacts (`session.lock`, `level.dat_old`, logs/configuration created
only by the disposable instance). Required world paths and
`datapacks/trials_arrival/` must still be present.

`manifest.json` records:

- source archive path and digest, `trials_arrival` input tree digest, tool
  policy/version, and relevant runtime identity;
- source and Paper-migrated tick counts by dimension and type, plus the complete
  per-tick mapping report;
- changed and unchanged region inventory and every permitted NBT difference;
- before/after hashes for the immutable inputs and validation result digests;
- every packaged file's normalized relative path, size, and SHA-256.

`SHA256SUMS` covers the ZIP, `manifest.json`, and every file under `trials/`.
The ZIP is created from deterministic sorted paths with the sole root
`trials/`, no links, no extra top-level entries, and no staging paths. It is
re-opened and fully verified against the manifest before it is accepted.

## 6. Failure and rollback

Refusal is the default for ambiguous data: changed input hashes, duplicate
world roots, unsupported compression/external-chunk layout on an affected
chunk, mixed tick representations, unknown block IDs or priorities, target
mismatch, count delta, unexpected NBT change, or incomplete log signature.

There is no in-place rollback because no input or production path is written.
Retry uses a new staging directory and a new versioned artifact directory.
Generated evidence stays in `.tmp/` until packaging succeeds; failed staging
is retained for diagnosis rather than silently reused.

The eventual cutover is deliberately excluded. Its contract is: stop the
server, create and verify a restorable snapshot, install the `trials/` world
while leaving plugin/runtime configuration separate, start once, and review the
same warning signatures before exposing the server.
