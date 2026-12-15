# Trials v1.1 local pilot verification

Date: 2026-12-15

## Scope

Isolated local validation of the author's Trials v1.1 archive with the existing
`trials_arrival` datapack. No production host or existing `instances/trials`
files were changed.

Source archive:

- `.tmp/trials-of-the-past-52637-v1.1-r9201.zip`
- SHA-256: `66cac803ba9cb450285222b70cdfca8cdf5fa59d47907dd660464aba93152074`
- Inner save: `Trials of the past 1.1/Trials of the past 1.1/`
- World DataVersion: `4903` (Minecraft 26.2)

## Isolation

Two disposable copies were created under `.tmp`:

- `.tmp/trials-v11-pilot-20261215` (first discovery run)
- `.tmp/trials-v11-pilot-20261215-r2` (clean confirmation run and ground probe)

Each copy reused the current `trials` instance's non-world runtime, plugins and
configuration, replaced the world with the inner v1.1 save renamed to
`trials/`, and copied the existing
`instances/trials/trials/datapacks/trials_arrival/` into the new world.

Test-only network changes:

- Java: `server-ip=127.0.0.1`, `server-port=25566`
- Geyser Bedrock listener: `127.0.0.1:19142`
- Query port: `25566`

The test server used Java 25.0.4 and the profile JVM arguments
`-Xms2G -Xmx4G -XX:+UseG1GC -Dpaper.disableStartupVersionCheck=true`.

## Results

The main r2 run (`pilot-r2-console.log`, `pilot-r2-result.json`) passed:

- Paper reported `Preparing level "trials"` and reached `Done (75.610s)!`.
- `datapack list enabled` showed `file/trials_arrival` enabled alongside
  `vanilla` and `paper`.
- `function trials_arrival:start` ran successfully.
- `gamerule respawn_radius` was `0`.
- Waiting-room probes passed:
  - `-1180 180 -135` is the `sea_lantern` floor created by `trials_arrival`.
  - `-1180 181 -135` is air.
  - `-1183 183 -135` is glass.
- Spawn probes passed:
  - `-1216 64 -142` (feet) is air.
  - `-1216 65 -142` (head) is air.
- The ground probe (`ground-probe-console.log`) with `forceload` showed the
  summoned armor stand resting at `[-1215.5d, 64.0d, -141.5d]`; the block below
  the teleport target is non-air and is not water.
- After shutdown, `level.dat` contained:
  - `spawn.pos = [-1180, 181, -135]`
  - `paperSpawnDimension = minecraft:overworld`
  - Enabled data packs: `vanilla`, `file/trials_arrival`, `paper`
- Netstat showed the Python-launched Java process listening only on
  `127.0.0.1:25566`; there were no public listeners. The process exited with
  code `0`.
- Both test server runs stopped via `stop`; no Java process or listener on port
  `25566` remained afterward.

Original-state guard:

- `instances/trials/trials` tree digest before and after matched:
  `4a714d6e6accb70cce2b11d24875b1c9e129590de525d633080b2c8c3e1058ce`
- `trials_arrival` tree digest before and after matched:
  `44d22f4f1b8e9bf219988ba35e849306d3185d47ee7426fc8ad0d4f09a82fb2d`
- Original `level.dat` SHA-256 before and after matched:
  `f48762391fe4250bfca76353be7ab462710d46f562cd2c69fcc1406134a16589`

## Findings and caveats

1. On the **first** load of the author's v1.1 archive, Paper logged three
   non-fatal `Failed to read field (block_ticks=...) : No key p` errors for
   scheduled dirt ticks around `x=25..30`, `z=-119..-162`, outside the map's
   documented Trials progression. On a second boot of the same copy, the count
   of these errors was `0`. They did not prevent startup, world loading,
   datapack loading or the coordinate probes.
2. Geyser logged a loopback refusal because the test intentionally bound
   `127.0.0.1:19142` while the production config uses NetherNet PROXY relays.
   This is a test-network artifact, not a map or datapack error; the test made
   no public Bedrock listener. Bedrock connectivity was not part of this pilot.
3. No interactive player client was connected, so the first-join `tellraw` and
   gamemode transition were not observed visually. The datapack compiled and
   loaded cleanly and its console-invoked `tick` and `start` functions ran
   without datapack/function errors.

## Conclusion

The isolated Java/Paper pilot is accepted for the Trials v1.1 save together
with the existing `trials_arrival` datapack. Production update is still a
separate operation requiring an offline backup and explicit cutover approval.
