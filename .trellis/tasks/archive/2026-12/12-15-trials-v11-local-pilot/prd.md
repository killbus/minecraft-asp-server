# Validate Trials v1.1 locally with trials_arrival

## Goal

Validate the author's Trials v1.1 save locally with the existing server-specific
`trials_arrival` datapack before changing the real `instances/trials` instance or
production.

## Requirements

1. Work only in a new disposable directory under `.tmp`; do not modify
   `instances/trials`, production data, or the source archive.
2. Verify the source archive identity and extract the inner save directory
   `Trials of the past 1.1/Trials of the past 1.1/` as the native save named
   `trials` (the existing `server.properties` uses `level-name=trials`).
3. Reuse the current `trials` instance's non-world runtime, configuration and
   plugins for the test copy, including the existing `trials_arrival` datapack
   from `instances/trials/trials/datapacks/trials_arrival/`.
4. Bind the test server to loopback only on a non-production Java port and a
   non-production Bedrock port; do not expose the test server publicly.
5. Boot the isolated copy with the pinned Java/Paper profile, wait for a clean
   `Done` startup, and confirm the `trials` world and `trials_arrival` datapack
   load without fatal errors.
6. Probe the `trials_arrival` coordinates in the v1.1 world (waiting room,
   world spawn and teleport target) and verify the existing datapack functions
   do not place players in void or outside loaded world geometry.
7. Stop the test server gracefully and record commands, hashes and relevant log
   lines in the task verification record.

## Acceptance Criteria

- [x] The isolated server starts with `Preparing level "trials"` and reaches
  `Done`, with no fatal startup or chunk-loading errors.
- [x] `trials_arrival` is loaded as an enabled datapack and its first-join,
  waiting-room, start and tick functions are available without parse/resource
  errors.
- [x] The v1.1 world is usable at the existing `trials_arrival` coordinates:
  `-1180 181 -135` (waiting room), `-1180 180 -135` (floor), `-1216 64 -142`
  (teleport target), and the configured world spawn coordinates are not void
  or outside the loaded save.
- [x] The original `instances/trials` world and `trials_arrival` contents have
  unchanged hashes after the pilot.
- [x] The test server is stopped cleanly before the task is finished.

## Notes

- This is an operational validation task; no repository source changes are
  expected. Evidence belongs under this task's `research/` or `verification.md`.
