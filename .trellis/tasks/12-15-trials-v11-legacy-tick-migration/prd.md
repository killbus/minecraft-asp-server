# Migrate Trials v1.1 legacy ticks into a clean save copy

## Goal

Produce a repaired, migrated, world-only Trials v1.1 package that can later
replace the production world without the native Paper migration silently
discarding legacy scheduled ticks. Preparing and validating the package must
not execute the migrated ticks or change production data.

## Confirmed facts

- Untouched source:
  `.tmp/trials-of-the-past-52637-v1.1-r9201.zip`
  (SHA-256 `66cac803ba9cb450285222b70cdfca8cdf5fa59d47907dd660464aba93152074`).
- Paper 26.2 drops the whole `block_ticks` list for 459 canonical legacy chunks:
  1,733 `Level.TileTicks` entries across the overworld and Nether.
- Merely adding `p: 0` retains the entries but mis-maps numeric block IDs to
  `minecraft:air` or `minecraft:dirt`; these no longer match their target block.
- Pre-normalizing `i` to a correct namespaced value and adding `p: 0` survives
  Paper migration in a disposable sample.
- The affected chunks contain no command blocks and no force-load tickets; the
  v1.1 command audit found no coordinate/selector dependency on them.
- The author archive does not contain `trials_arrival`. The server-added pack
  currently lives at `instances/trials/trials/datapacks/trials_arrival` and must
  be imported into the repaired world without taking any other production world
  data.
- The research report is at
  `.trellis/tasks/archive/2026-12/12-15-trials-v11-block-ticks-investigation/verification.md`.

## Decisions

- Artifact shape is **world-only**, named `trials/` for direct compatibility
  with the production `level-name`.
- The package contains world state and `trials_arrival`, but no server files,
  plugins, profiles, logs, runtime JARs, credentials, or other production
  datapacks.
- The deliverable is produced by a no-tick Paper migration and is never used as
  a boot/play test world. Validation boots operate on disposable copies.

## Requirements

- Create a reproducible migration utility that consumes the untouched author
  archive, an explicit `trials_arrival` input tree, and writes to a new
  separate output path.
- Normalize all affected legacy ticks before Paper first loads them:
  preserve the legacy scheduled type through an explicit mapping, record
  whether the current target block still matches, and set normal priority
  `p: 0` for entries whose legacy priority is absent.
- Preserve pre-existing stale scheduled ticks instead of deleting or
  reclassifying them from the current block. Paper will make a tick whose
  current block no longer matches its scheduled type a no-op.
- Preserve all other world data and the server-specific `trials_arrival`
  datapack.
- Load and save every affected chunk with Paper 26.2 before the server's first
  tick, so Paper performs its native schema migration without running scheduled
  updates.
- Run a second no-tick load/save on a disposable copy to prove the migrated
  ticks survive a real serialization round trip.
- Run gameplay-facing checks, including the `trials_arrival` probes, only on
  other disposable copies.
- Record source, output, input/output hashes, migration counts, and validation
  results.
- Never modify the source archive or `instances/trials`.
- Package only `trials/` at the root of the ZIP, with a manifest and SHA-256
  checksums outside the world directory.

## Acceptance Criteria

- [x] All 459 source chunks are found and transformed; the delivered Paper-saved
  world has no legacy `TileTicks` left in those chunks.
- [x] All 1,733 tick entries are accounted for or explicitly explained by a
  documented block-to-fluid/block classification.
- [x] First and second boots produce no `block_ticks ... No key p` warning.
- [x] Before any server tick runs, the first migration preserves every source
  tick by position, target type, trigger time, and normalized priority; the
  second load preserves the same set after serialization.
- [x] Every retained tick keeps its explicit legacy-scheduled type; no
  accidental `minecraft:air` or `minecraft:dirt` substitution. Entries whose
  current target block no longer matches are retained and recorded as
  pre-existing stale/no-op ticks.
- [x] `trials_arrival` is enabled and its existing start/tick probes still run.
- [x] A standalone `trials/` directory and ZIP whose only root entry is
  `trials/` are written outside `instances/trials` and verify against the
  manifest.
- [x] The world contains no production player state, `session.lock`,
  `level.dat_old`, server configuration, plugin data, or non-approved
  production datapacks.
- [x] Original archive and production hashes remain unchanged.

## Out of scope

- Production cutover, production backup/restore, or changing a running instance.
- Changing `trials_arrival` behavior.
- Updating unrelated maps or server plugins.
