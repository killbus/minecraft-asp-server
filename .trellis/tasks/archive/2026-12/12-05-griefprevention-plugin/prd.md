# Integrate GriefPrevention Plugin

## Goal

Add the official GriefPrevention plugin to the `paper-26-2-b135` baseline as a
pinned, declaratively configured runtime artifact. The result must boot on
Paper 26.2 build 135, enforce a small explicit claim policy on the survival
world, expose the player claim commands through CommandWhitelist, keep all
claim/player data out of the configuration bundle, and be verifiable without
hand-editing the instance.

## Background

The baseline currently ships Geyser, Floodgate, ViaVersion/ViaBackwards,
SkinsRestorer, CoreProtect, GrimAC, CommandWhitelist, LuckPerms, spark and
bStats. No land-claim plugin is present.

The repository's plugin contract is:

- `baselines/<profile-id>/runtime.lock.json` pins artifact paths, versions,
  download URLs and SHA-256 hashes. `scripts/install_runtime.py` is the only
  writer and refuses `latest` endpoints.
- `baselines/<profile-id>/config/` plus `config.lock.json` is the declarative
  configuration source. `scripts/apply_config.py` hashes the templates and
  renders them into the instance. Plugin-generated state must never be bundled.
- `docs/ASP-SOP.md` section 4 documents third-party plugins and generic
  acceptance.

Upstream facts are recorded in
`research/upstream-griefprevention.md`. The short version: version 16 is the
production-recommended line; 16.18.7 is the newest release with a downloadable
JAR; Modrinth declares support for Minecraft 26.2; the plugin stores everything
under `plugins/GriefPreventionData/` and rewrites its `config.yml` on enable.

## Requirements

| ID | Requirement |
| --- | --- |
| R1 | Pin the official GriefPrevention **16.18.7** release from Modrinth. Record `path`, `version`, `source`, the build-specific `download_url`, and a SHA-256 computed from the downloaded bytes in `baselines/paper-26-2-b135/runtime.lock.json`. Do not use `latest`, `lastStableBuild`, or a source build. |
| R2 | The pinned artifact must enable on Paper 26.2 build 135 in the repository's native single-world runtime. The boot log must show the plugin enabling, with no `Failed to load plugin`, class-loading error, or stack trace. |
| R3 | Ship an explicit **basic** claim policy for the default survival world: claim mode, block accrual, core theft/button/door/creature protections, claim PvP protection, and claim explosion protection. Values outside that set stay at upstream defaults and are not presented as deliberate policy. |
| R4 | Treat `plugins/GriefPreventionData/config.yml` as the only GriefPrevention configuration source file. Add it to `baselines/paper-26-2-b135/config/` and `config.lock.json` with the exact template SHA-256. The template must be the plugin-normalized document so boot-time rewriting does not silently discard policy. |
| R5 | Never bundle GriefPrevention runtime state: `messages.yml`, `PlayerData/`, `ClaimData/`, `_schemaVersion`, `_nextClaimID`, `softMute.txt`, `bannedWords.txt`. Harden `scripts/apply_config.py` classification so `ClaimData/`, `PlayerData/` and the path-specific generated files under `plugins/GriefPreventionData/` are instance state while `config.yml` remains source, and cover the boundary with refusal tests. |
| R6 | Align the command surface: add the GriefPrevention player commands and their aliases to the CommandWhitelist `default` group. Do not add admin commands to `default`; operators retain `commandwhitelist.bypass` (`default: op`). Review LuckPerms `default` for conflicting denials; no new permission group is introduced. |
| R7 | Keep upstream English messages. Do not ship `messages.yml`; the plugin generates its English defaults at first enable. Localization is a separate future task. |
| R8 | Update `docs/INSTANCE-SOP.md` with the plugin, pinned version/path, data directory, the basic policy, English-message decision, and verification steps. Do not modify the historical `docs/ASP-SOP.md`; current plugin guidance lives in `docs/INSTANCE-SOP.md` and `.trellis/spec/backend/plugin-integration.md`. |
| R9 | Add no new runtime dependency (no Vault/economy, no web UI, no database). Changes are limited to the baseline bundle, the classification helper and its test, and operator docs. |
| R10 | Verification must be mechanical and must use a disposable **declared** instance as required by `.trellis/spec/backend/plugin-integration.md` §6: lock verify/install, config render/check, a real boot, targeted automated tests, and a documented two-player claim smoke checklist. Record the measured post-boot `--check` behavior instead of promising cleanliness. |

## Acceptance Criteria

| ID | Observable Outcome | Requirements |
| --- | --- | --- |
| AC1 | `scripts/verify_runtime.py` and `scripts/install_runtime.py --dry-run` report `OK` for the GriefPrevention artifact after installation; the recorded SHA-256 matches the pinned Modrinth bytes. | R1 |
| AC2 | The pinned JAR enables on Paper 26.2 build 135; the log contains an enabling line for GriefPrevention and no load failure/stack trace; the plugin appears in `/plugins`. | R2 |
| AC3 | The rendered `plugins/GriefPreventionData/config.yml` contains the explicit basic-policy values in the table below; applying the committed bundle twice, without a boot between applies, produces zero `CREATE`/`UPDATE` entries under `--check`. | R3, R4 |
| AC4 | The normalized config written by the plugin after a real boot still contains every explicit basic-policy value, and the boot log contains no GriefPrevention configuration error or stack trace. The in-game two-player checks are a documented operator smoke checklist with exact commands and expected outcomes, not an automated gate. | R3 |
| AC5 | The CommandWhitelist `default` group contains the player commands and aliases from design §8 and does not contain the admin commands; `config.lock.json` excludes `messages.yml`, `PlayerData/`, `ClaimData/`, `_schemaVersion`, `softMute.txt` and `bannedWords.txt`, and `apply_config.classify` refuses those paths as source. The in-game visibility check is part of the documented operator smoke checklist. | R5, R6 |
| AC6 | A backup snapshot contains `plugins/GriefPreventionData/` (config, messages, claim and player data) while the config bundle remains limited to `plugins/GriefPreventionData/config.yml`. | R5 |
| AC7 | `python -B -m unittest discover -s tests -v` passes, including the new classification refusals for `ClaimData/`, `PlayerData/`, `messages.yml`, `_schemaVersion`, `softMute.txt` and `bannedWords.txt` under `plugins/GriefPreventionData/`. | R5, R10 |
| AC8 | `docs/INSTANCE-SOP.md` documents the plugin, pinned version/path, data directory, policy, post-boot drift behavior, and verification; `docs/ASP-SOP.md` is unchanged; the task archive records the design and review outcomes. | R8 |

### Basic policy values

Only these keys are deliberate policy. Everything else is the upstream default
produced by the plugin's own config writer.

| Config key | Value | Rationale |
| --- | --- | --- |
| `GriefPrevention.Claims.Mode.world` | `Survival` | The default world is the survival world; do not rely on name inference. |
| `GriefPrevention.Claims.InitialBlocks` | `100` | Upstream default, stated explicitly so the starting claim budget is reviewable. |
| `GriefPrevention.Claims.BlocksAccruedPerHour` | `100` | Upstream default accrual. |
| `GriefPrevention.Claims.MaxAccruedBlocks` | `80000` | Upstream default cap. |
| `GriefPrevention.Claims.MaximumNumberOfClaimsPerPlayer` | `0` | Upstream default: no per-player claim count cap. |
| `GriefPrevention.Claims.AutomaticNewPlayerClaimsRadius` | `4` | Upstream default chest-claim radius. |
| `GriefPrevention.Claims.PreventTheft` | `true` | Containers/crafting blocks are protected. |
| `GriefPrevention.Claims.PreventButtonsSwitches` | `true` | Buttons/levers are protected. |
| `GriefPrevention.Claims.LockWoodenDoors` | `false` | Doors remain usable; containers are the protected boundary. |
| `GriefPrevention.Claims.LockTrapDoors` | `false` | Same as wooden doors. |
| `GriefPrevention.Claims.LockFenceGates` | `true` | Fence gates are locked by default. |
| `GriefPrevention.Claims.ProtectCreatures` | `true` | Claimed animals cannot be injured without permission. |
| `GriefPrevention.Claims.ProtectHorses` | `true` | Horses are claim-protected. |
| `GriefPrevention.Claims.ProtectDonkeys` | `true` | Donkeys are claim-protected. |
| `GriefPrevention.Claims.ProtectLlamas` | `true` | Llamas are claim-protected. |
| `GriefPrevention.Claims.VillagerTradingRequiresPermission` | `true` | Trading with a claimed villager requires trust. |
| `GriefPrevention.Claims.EnderPearlsRequireAccessTrust` | `true` | Pearls cannot bypass access trust. |
| `GriefPrevention.Claims.RaidTriggersRequireBuildTrust` | `true` | Raids require build trust in the claim. |
| `GriefPrevention.Claims.PreventGlobalMonsterEggs` | `true` | Monster eggs cannot be placed without trust. |
| `GriefPrevention.PvP.RulesEnabledInWorld.world` | `true` | GP anti-grief PvP rules apply in the survival world. |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.PlayerOwnedClaims` | `true` | No combat inside player claims. |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeClaims` | `true` | No combat inside admin claims. |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeSubdivisions` | `true` | No combat inside admin subdivisions. |
| `GriefPrevention.BlockLandClaimExplosions` | `true` | Explosions do not destroy claimed blocks. |
| `GriefPrevention.BlockSurfaceCreeperExplosions` | `true` | Surface creeper explosions do not destroy blocks. |
| `GriefPrevention.BlockSurfaceOtherExplosions` | `true` | Other surface explosions do not destroy blocks. |

## Out of Scope

- A custom claim plugin under `extensions/`.
- GriefPrevention 17/18 (master) or building 16.18.8 from source.
- Message localization; `messages.yml` stays plugin-generated English.
- Vault/economy, `buyclaimblocks`/`sellclaimblocks` behavior, per-player economy.
- Per-world claim modes beyond the default `world` (the baseline has no
  Multiverse worlds).
- Siege, spam/chat filtering, smart-ban, piston and mob-griefing policy changes;
  these remain upstream defaults.
- Changes to the launch, backup, entry, or scene scripts.
- Live deployment to `minecraft-server.lan`.
