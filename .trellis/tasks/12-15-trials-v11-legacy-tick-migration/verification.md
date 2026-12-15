# Trials v1.1 legacy tick migration verification

Date: 2026-12-15

## Result

The clean, world-only Trials v1.1 package is ready for a later manual
production cutover. The source archive and `instances/trials` were not
modified, and no production world replacement was performed.

## Automated tests

- Focused migration tests:
  `python -m unittest tests.test_migrate_legacy_block_ticks -v`
  - Result: 11 tests passed.
- Full repository suite:
  `python -m unittest discover -s tests -v`
  - Result: 493 tests run, 1 error, 16 skipped.
  - The only error was the unrelated loopback-network test
    `tests/test_plain_website_check.py`:
    `PlainWebsiteCheckTests.test_the_whole_check_runs_against_a_mocked_tunnel`
    failed with `ConnectionResetError: [WinError 10054]`.
  - All tests added for this migration passed.

## Migration audit

- Source archive:
  `.tmp/trials-of-the-past-52637-v1.1-r9201.zip`
- Source SHA-256:
  `66cac803ba9cb450285222b70cdfca8cdf5fa59d47907dd660464aba93152074`
- Region files scanned: 164.
- Chunks scanned: 103,093.
- Chunks containing legacy tick data: 770.
- Chunks requiring tick normalization: 459.
- Tick entries found: 3,547:
  - 1,733 numeric legacy ticks were normalized.
  - 1,814 already-namespaced ticks were left unchanged.
- Explicit legacy type mapping:
  - 8 -> `minecraft:water`
  - 10 -> `minecraft:lava`
  - 12 -> `minecraft:sand`
  - 13 -> `minecraft:gravel`
  - 51 -> `minecraft:fire`
- Missing tick priority was set to `p: 0`.
- 27 numeric entries whose current target block no longer matches the
  scheduled type were preserved as pre-existing stale/no-op ticks rather than
  deleted or reclassified.
- 311 already-safe legacy chunks were not rewritten.
- All 459 changed chunks were migrated before any server tick ran.

## Paper 26.2 validation

- First no-tick Paper migration:
  - 459 chunks and 1,733 tick entries were expected.
  - Paper's migration report contained exactly the same 1,733 entries.
  - The Paper-saved world contained exactly the same 1,733 entries by chunk,
    position, target type, trigger time, and normalized priority.
  - No missing, extra, or changed entries were found.
- Second no-tick load/save round trip on a disposable copy:
  - Again produced exactly 459 chunks and 1,733 matching entries.
- Both Paper logs were scanned for `No key p`, `block_ticks` decode failures,
  and validator failures; no matches were found.

## Datapack and gameplay probes

- `trials_arrival` was preserved from
  `instances/trials/trials/datapacks/trials_arrival`.
- Its input and packaged directory-tree hashes are identical:
  `c86c222bb3bd14c1cc106fdb8eae6d72f3982b0e696d6bf5ad869188580eb5af`.
- On a disposable copy, Paper started successfully and enabled
  `file/trials_arrival`.
- The pack's `tick` and `start` functions ran without load errors.
- The `respawn_radius=0` probe passed.
- Waiting-room floor, center-air, and glass probes passed.
- Spawn feet and head air probes passed.
- No `block_ticks ... No key p`, datapack failure, or function fatal marker
  was present.

## Delivered artifact

- Directory: `artifacts/trials-v11-clean-20261215/trials/`
- Archive: `artifacts/trials-v11-clean-20261215/trials-v11-clean.zip`
- Manifest: `artifacts/trials-v11-clean-20261215/manifest.json`
- Checksums: `artifacts/trials-v11-clean-20261215/SHA256SUMS`
- Validation report:
  `artifacts/trials-v11-clean-20261215/validation-report.json`
- World files: 664 files, 1,011,510,917 bytes uncompressed.
- ZIP members: 701; the only ZIP root directory is `trials/`.
- ZIP SHA-256:
  `3a24c65cc5717140bd9b9013999d7f07296f7544045a85c6ba8d2f52ceef45ce`
- Manifest SHA-256:
  `f4ddfee6d207f2b1b75e9f95706320d22016411c3d22c68b3630dc6be28ed86a`
- `SHA256SUMS` verification: 667 entries checked, 0 failures.
- The manifest's validation-report hash matches the current validation report.
  Its migration-tool hash records the tool version that produced the packaged
  artifact; the later generalized CLI intentionally has a different hash, and
  the existing artifact and manifest were not rewritten.
- The world contains no player state, `session.lock`, `level.dat_old`, server
  configuration, plugin data, or non-approved datapacks.

## Remaining operational step

Production cutover is intentionally not performed. A later manual cutover
must stop the server, create and verify a recoverable backup, replace
`instances/trials/trials` with the packaged `trials/` directory, start the
server, and inspect the startup log for tick-codec, datapack, and function
errors.
