# Login evidence as of 2026-12-14

## Observed before this task

| Environment | Paper | ViaVersion | Grim 2.3.75 | Evidence |
| --- | --- | --- | --- | --- |
| Production mc263 | 26.3-273 | 5.13.0 | 2771209 | User reported packet ID 1149; disconnect after UUID assignment. |
| Local trials, direct | 26.2-135 | 5.13.0 | 1299a2a | User reproduced with compression threshold 256. |
| Local trials, direct | 26.2-135 | 5.13.1-SNAPSHOT build 1159 | 1299a2a | Same user report. Four disconnects at 01:55:33 to 01:56:02 in the captured local session. |

ViaBackwards was 5.13.0 in all three runs. Local trials used direct Java
connections with Paper PROXY protocol disabled after the separate timeout.
The local run loaded PacketEvents 2.14.1+addb80e-SNAPSHOT from Grim. Its
ClientVersion enum ends at V_26_3. Both [1299a2a](https://github.com/GrimAnticheat/Grim/blob/1299a2a/libs.versions.toml)
and [2771209](https://github.com/GrimAnticheat/Grim/blob/2771209/libs.versions.toml)
pin that dependency and precede [Grim 26.4 support](https://github.com/GrimAnticheat/Grim/pull/3072).
The reported number alone does not prove a framing error. Record the exact
client build, mods and client exception context during the comparison.

## Upstream observations, not local proof

- ViaVersion [#5188](https://github.com/ViaVersion/ViaVersion/pull/5188)
  addresses a session-service failure on Spigot-mapped servers; [#5189](https://github.com/ViaVersion/ViaVersion/pull/5189)
  targets servers without Paper's compression event. Neither establishes
  the cause of this client-side failure.
- In [ViaVersion #5186](https://github.com/ViaVersion/ViaVersion/issues/5186#issuecomment-7654434891)
  the reporter could join 26.3 after removing Grim. [#5192](https://github.com/ViaVersion/ViaVersion/issues/5192#issuecomment-7651860858)
  recommends isolating plugins that bundle PacketEvents.
- [Grim #3087](https://github.com/GrimAnticheat/Grim/issues/3087#issuecomment-7652565897)
  reports failures on 26.2 but successful joins on 26.3 with a newer Grim.
  [Grim's PacketEvents fork #28](https://github.com/GrimAnticheat/packetevents/pull/28)
  merged as d006ef9 on 2026-12-13 23:18 UTC. It targets pre-Via login framing
  on servers older than 26.3. [Grim b87e1eb](https://github.com/GrimAnticheat/Grim/blob/b87e1eb/libs.versions.toml)
  still pins 2.15.1+f34860d-SNAPSHOT. A 26.4 release tag does not establish
  inclusion of the fix. Check the actual dependency before selecting a build.
