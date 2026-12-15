# Implement: Trials v1.1 legacy tick migration

## Execution model

All work is local and uses fresh paths under `.tmp/` and `artifacts/`. Nothing
under `instances/`, the source ZIP, or a production catalog is writable by the
migration. Do not run production cutover steps from this task.

## Phase 1 — Input fixture and immutable baseline

1. Verify the source archive's size and pinned SHA-256 without extracting it
   into `instances/`.
2. Hash the complete `trials_arrival` input tree using normalized relative
   paths and file bytes. Reject linked paths.
3. Run a read-only inventory of the author save and confirm:
   - exactly one primary save root;
   - 459 affected chunks and 1,733 entries with the already documented
     dimension/type distribution;
   - no non-empty player state or conflicting `trials_arrival` directory.
4. Save the inventory, CLI version, repository revision, Paper runtime digest,
   and pre-run input digests in the new task evidence directory.

Stop on any drift. Do not reinterpret counts against a different source.

## Phase 2 — Migration utility

Implement `scripts/migrate_legacy_block_ticks.py` with no third-party imports.
Keep NBT parsing, region I/O, target-palette validation, report generation, and
path safety as separate testable units. The CLI defaults to a read-only check
and requires an explicit mutate action.

Add `tests/test_migrate_legacy_block_ticks.py` with generated miniature NBT
chunks and region files. Cover:

- all five legacy-to-modern mappings and normal priority;
- existing valid priorities, malformed priorities, unknown IDs, mixed
  representations, and target palette mismatches;
- multiple ticks at one position, chunk boundary checks, and preservation of
  unrelated NBT;
- affected and unaffected chunks in the same region, plus a region with no
  edits;
- malformed ZIP paths, duplicate/case-colliding entries, links, missing or
  multiple worlds, non-empty players, and conflicting datapacks;
- source digest checks, fresh-output enforcement, overlap refusal, atomic
  promotion, and byte-identical inputs after forced failures.

Run the focused suite, then the repository's relevant Python suites. Do not
add the large author ZIP as a tracked test fixture.

## Phase 3 — Build the repaired staging world

Run the utility's check mode against the real archive and datapack, compare the
inventory with Phase 1, then create a new staging path. The expected mutation
set is only the 1,733 documented tick entries and the imported datapack.

Independently re-open staging and verify:

- no affected entry still has a numeric type or missing `p`;
- every source coordinate, scheduled type, trigger time, extra tag, and
  current-target audit result is accounted for, including pre-existing stale
  ticks;
- every unaffected region/chunk payload is unchanged except region relocation;
- `trials_arrival` has the exact input tree digest and no other production path
  is present;
- player, session, and old-level runtime artifacts are absent.

Preserve the report and staging digest. A failure discards no diagnostic data
and never promotes the path.

## Phase 4 — No-tick Paper 26.2 migration

Create a disposable validator against the installed Paper 26.2 server bundle.
It must enumerate the affected chunk identifiers, load them synchronously
before the first server tick, request save/serialization, dump the observed
tick set and Paper error signatures, and halt without entering the tick loop.
Record the exact runtime and harness digests.

Run it only against a fresh copy of Phase 3 staging. Validate the dump against
the complete source tick report. Stop on any drop, addition, retargeting,
priority change, or codec error. The resulting saved world becomes the only
candidate input for packaging.

Repeat the no-tick load/save on a separate copy of that candidate. Compare the
tick multiset again and scan both logs. This second run is evidence only; never
promote its world.

If the installed runtime cannot load and serialize these chunks before its
first tick without patching product behavior, stop and return to design.

## Phase 5 — Functional pack validation

Make another throwaway copy, boot it normally with loopback-only networking and
no production plugins, and record:

- absence of `block_ticks ... No key p`;
- `trials_arrival` listed as an enabled file datapack;
- successful function loading with no missing-function or parse errors;
- observations from the pack's existing start and tick probes.

Do not inspect only the filesystem to claim runtime activation. Keep gameplay
changes confined to this copy. Never copy its player or runtime-created data
back into the candidate.

## Phase 6 — Clean package and independent audit

1. Remove only disposable runtime artifacts from a copy of the saved migration
   candidate and verify the world inventory again.
2. Write `manifest.json` with source/tool/runtime identity, complete tick
   equivalence, changed paths, permitted NBT deltas, validation results, and
   every world file digest.
3. Create the deterministic world-only ZIP into a fresh timestamped directory
   under `artifacts/`. Do not include logs, reports, config, plugins, or a
   manifest inside the ZIP unless the world itself requires the file.
4. Write `SHA256SUMS`, then verify the directory, ZIP member list, every member
   digest, archive digest, and manifest in a separate read-only audit process.
5. Re-hash the source archive and production datapack input. Compare them with
   Phase 1. Confirm no path under `instances/` was part of the write set.

Record exact invocation commands, output paths, digests, test counts, tick
comparison totals, warning-scan results, and pack-probe outcomes in the task's
check evidence.

## Phase 7 — Operator handoff

Report the artifact directory and checksums, describe the intentionally omitted
server/player state, and provide the stopped-server replacement and rollback
procedure without running it. Production backup, replacement, first production
boot, and plugin migration remain separate operator-approved work.
