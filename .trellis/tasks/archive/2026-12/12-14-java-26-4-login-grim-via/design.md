# Controlled Java login comparisons

Use a disposable deployment under `.tmp/` with its own catalog, profile
bundles, control directory, Java 25 and new empty test worlds. Run one JVM
at a time on loopback only. Use direct Java entry without a PROXY header;
exclude external relays and Bedrock listeners. Use the existing local server
EULA decision only within its authorized scope. Do not copy private keys,
world data, plugin databases or production settings. Record fixture differences.

| Series | Paper | ViaVersion | ViaBackwards | Original Grim | Threshold |
| --- | --- | --- | --- | --- | --- |
| Local reproduction | 26.2-135 | 5.13.1-SNAPSHOT 1159 | 5.13.0 | 2.3.75-1299a2a | 256 |
| mc263 comparison | 26.3-273 | 5.13.0 | 5.13.0 | 2.3.75-2771209 | 256 |

The second series matches recorded production builds, not the live entry
path. The threshold is a lab setting. Take 26.3 artifact coordinates from
the local copy of the mc263 lock; no production connection is needed.

Within each series, compare the original stack, a no-Grim control and a
Grim-enabled candidate with the same client and other plugin versions.
Use separate fixture locks and matching JAR sets. A failed baseline followed
by a successful control warrants rechecking the original to rule out timing.
If the original does not fail, or the control still fails, retain client
and server evidence and report the result as inconclusive for Grim. Do not
infer a specific packet layout from a single numeric ID.

For 26.3, prefer a published Grim Bukkit build with 26.4 support. For 26.2,
verify whether the bundled fork includes [#28](research/login.md) or an
equivalent fix. Mark an unavailable fixed build as pending. Do not treat an
unfixed build as proof against that fix. Do not change Via or compression
as part of the Grim comparison. A control without Grim is diagnostic only.

Stop each fixture through Paper's console, confirm clean exit and release of
the loopback port. Preserve sanitized logs and fingerprints under the task.
Rollback is stopping the disposable deployment; no original input is replaced.
