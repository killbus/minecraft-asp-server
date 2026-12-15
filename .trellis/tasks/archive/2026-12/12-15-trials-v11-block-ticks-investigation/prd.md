# Investigate `block_ticks ... No key p` in Trials v1.1

## Goal

Determine the root cause of Paper 26.2's `Failed to read field (block_ticks=...):
No key p` messages when loading the author's Trials v1.1 save, whether the data
is malformed or the reader expects a different schema, what Paper does with the
affected scheduled ticks, and whether any map functionality depends on them.

## Requirements

1. Reproduce the message from a fresh extraction of the untouched
   `.tmp/trials-of-the-past-52637-v1.1-r9201.zip` and preserve the exact log.
2. Identify the Paper/Minecraft codec that reads `block_ticks`, find the type,
   meaning and default/requiredness of `p`, and compare the author's entries
   with current 26.2 data written by the same Paper runtime.
3. Parse the affected region/chunk NBT directly and record the exact
   `block_ticks` entries, affected block positions, block states, and nearby
   block entities/command blocks.
4. Determine what the reader does after the missing-key error: reject the
   whole list, discard individual entries, or fail the chunk; verify whether
   Paper rewrites the data on shutdown and what changes on the next boot.
5. Check whether affected chunks are force-loaded/ticking, whether their
   coordinates are reached by command blocks or teleports, and whether any
   observable map logic uses them.
6. If practical, test a disposable repaired copy with the missing field
   supplied, comparing it with the original v1.1 copy. Never modify the source
   archive or production/local `instances/trials`.
7. Produce a clear verdict: root cause, whether it is a paper/codec bug,
   schema/version mismatch or genuinely malformed map data, the concrete
   impact, and a recommendation for the production update.

## Acceptance Criteria

- [x] The exact reader and missing `p` schema are identified with code or
  primary-source evidence.
- [x] The affected NBT entries and chunk locations are documented from the
  untouched archive.
- [x] The effect of the parse failure on stored ticks and on later boots is
  demonstrated, not inferred only from location.
- [x] Affected chunks are checked for command blocks, block entities,
  force-loading/ticking status and coordinate references.
- [x] A recommendation states whether production update is safe, requires a
  data repair, or should be deferred.

## Notes

- Prior pilot evidence is archived at
  `.trellis/tasks/archive/2026-12/12-15-trials-v11-local-pilot/`.
- This task is research-first; no production cutover is in scope.
