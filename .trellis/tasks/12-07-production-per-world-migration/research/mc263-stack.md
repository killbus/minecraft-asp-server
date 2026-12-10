# Research: Paper 26.3 preview stack

- Query: Which exact artifacts can be pinned for a Paper 26.3 preview, and do they declare 26.3 support?
- Scope: external (vendor APIs) + mixed (production inventory via SSH)
- Date: 2026-12-10

## Verification method

Every artifact below was downloaded and hashed locally with SHA-256 on 2026-12-10.
Paper's checksum comes from the official v3 API; GriefPrevention's SHA-512 was
cross-checked against Modrinth; all other Modrinth artifacts were resolved by
version id and downloaded from `cdn.modrinth.com`. Production jar hashes were
read over SSH from `instances/main/plugins` and `instances/trials/plugins`.

## Pinned artifacts

| id | version | build | download_url | sha256 | 26.3 evidence |
|---|---|---|---|---|---|
| paper | 26.3 | 273 (STABLE) | https://fill-data.papermc.io/v1/objects/2279e4e07120679c8847eee24565b37494b8189b7fd9f33767a3757f2f041364/paper-26.3-273.jar | `2279e4e07120679c8847eee24565b37494b8189b7fd9f33767a3757f2f041364` | Paper v3 API: `support.status=SUPPORTED`, `java.minimum=25`; build time `2026-12-01T09:41:35Z` |
| griefprevention | 16.18.8 | - | https://cdn.modrinth.com/data/O4o4mKaq/versions/MtwPHMAS/GriefPrevention.jar | `83d199575808ddbab49de36990b99ed1e5549a8c4e844a9906ac30e90fe51701` | Modrinth `game_versions=["26.3"]`; changelog "Compatible with ... 26.3+"; jar `plugin.yml` has `api-version: '26.3'` |
| coreprotect | 25.0 | - | https://cdn.modrinth.com/data/Lu3KuzdV/versions/PTDli43x/CoreProtect-CE-25.0.jar | `830ae2ed497dd9859444bc7ac675b1c23f064bfdb5edeae19a5d319279c06fed` | Modrinth release note "Added support for Minecraft 26.3." |
| geyser-spigot | 2.12.1-SNAPSHOT | 1321 | https://download.geysermc.org/v2/projects/geyser/versions/2.12.1/builds/1321/downloads/spigot | `9d8ac8dee2bbf20b4d49a0d469df590f8bad1c9e36e1c0bc29c2c01dd4bb8fe9` | Builds 1283/1293 in the same 2.12.1 line contain explicit "26.3 servers" fixes; 1321 is newer |
| floodgate | 2.2.5-SNAPSHOT | 141 | https://download.geysermc.org/v2/projects/floodgate/versions/2.2.5/builds/141/downloads/spigot | `21570aff9ce17d6983928e8552777760e1ede5050026b04c686b0ae112e6fd7e` | Build 141 change log: "Update to 26.3 (#686)"; jar version `2.2.5-SNAPSHOT (b141-81b65cc)` |
| grimac | 2.3.75-2771209 | 2771209 | https://cdn.modrinth.com/data/LJNGWSvH/versions/nAoFOL89/grimac-bukkit-2.3.75-2771209.jar | `f7d704998d7f0dbc1562f66dc081f34deb888a471a3283c461d8d9352fc1653e` | Modrinth `game_versions` includes `26.3`; published `2026-12-06` |
| grimac (newer option) | 2.3.75-078259b | 078259b | https://cdn.modrinth.com/data/LJNGWSvH/versions/5juNo6BJ/grimac-bukkit-2.3.75-078259b.jar | `8c8b09e519f42180583665b7b95bc3d1c8974b07b04cdec6ab468027e4fe760e` | 8 commits newer than 2771209 (GitHub compare `ahead_by=8`); Modrinth `game_versions` includes `26.3` |
| viaversion | 5.12.4-SNAPSHOT | Jenkins 1517 | https://ci.viaversion.com/job/ViaVersion/1517/artifact/build/libs/ViaVersion-5.12.4-SNAPSHOT.jar | `59bdd2d67c84124252c832423a606f45a24b75f406894d46f77cc9ef81374162` | Release 5.12.0 "Added 26.3 client support!"; jar contains `protocols/v26_2to26_3/*` and `mappings-26.2to26.3.nbt` |
| viabackwards | 5.12.4-SNAPSHOT | Jenkins 831 | https://ci.viaversion.com/job/ViaBackwards/831/artifact/build/libs/ViaBackwards-5.12.4-SNAPSHOT.jar | `ac76a968acc492ec75c0f7ed6a35bfa9210dc9728db0efa989c5a2125df45897` | Jar contains `protocol/v26_3to26_2/*` and `mappings-26.3to26.2.nbt` |
| luckperms | 5.5.71 | - | https://cdn.modrinth.com/data/Vebnzrzj/versions/b0mk8uS6/LuckPerms-Bukkit-5.5.71.jar | `49cecb66fa1fd22a133039a490e9c1e5095a238e7cd66eb9d2a16fe6c897550d` | Modrinth `game_versions` includes `26.3` |
| skinsrestorer | 15.12.6 | - | https://cdn.modrinth.com/data/TsLS8Py5/versions/ziIzW16f/SkinsRestorer.jar | `a85b4a370f988741c9a38f4d0498262edacbf3220314790ac1c127461996359c` | Modrinth `game_versions` includes `26.3` |
| commandwhitelist | 2.13.1 | - | https://cdn.modrinth.com/data/NnzdhiPb/versions/mPWa8xK1/CommandWhitelist-Bukkit-2.13.1.jar | `2dd0cf4387ba451540261257d2bc8d55bca38974488b403a3ffea24f4ecff67f` | Modrinth `game_versions` includes `26.3` |
| mcpeachpies-multiplayer-sleeping | 1.2.9-MC26.3 | - | https://cdn.modrinth.com/data/x5Uvuum0/versions/fl4DTORF/mcpeachpies_multiplayer_sleeping-1.2.9-MC26.3.zip | `d92af3348c3cc7a7f83fd5ba35d54d62dc60bceb3a8581a1f165d1ffdaeb989c` | Modrinth `game_versions=["26.3"]`; changelog "26.3 Compatibility"; `pack.mcmeta` `min_format=max_format=121` |

## Production baseline (read-only SSH inventory)

- checkout `/root/srv/minecraft-asp-server`, HEAD `e083154`, no tracked changes shown by `git status --porcelain`.
- Java: Temurin `25.0.4.1` at `/root/.local/share/mise/installs/java/temurin-25.0.4+101.0.LTS/bin/java`.
- Disk: `/` 2.4G free, `/mnt/HD2` 558G free.
- `instances/main` 365M; `world` 181M; `plugins` 171M.
- `instances/main/world/datapacks` currently contains only `mcpeachpies_multiplayer_sleeping-1.2.8-MC26.1.zip`.
- Profiles: `paper-26-2-b135`, `paper-26-2-b135-trials`, `paper-26-2-b135.superseded`. No 26.3 profile exists.
- Catalog is schema v2; `main` and `trials` share one deployment-wide `entry`, so any third instance is mutually exclusive live.

Current production jar hashes match the tracked baseline for CoreProtect 25.0,
CommandWhitelist 2.13.1, Floodgate b141, LuckPerms 5.5.71, SkinsRestorer 15.12.6:

| jar | production sha256 |
|---|---|
| `CoreProtect-CE-25.0.jar` | `830ae2ed497dd9859444bc7ac675b1c23f064bfdb5edeae19a5d319279c06fed` |
| `CommandWhitelist-Bukkit-2.13.1.jar` | `2dd0cf4387ba451540261257d2bc8d55bca38974488b403a3ffea24f4ecff67f` |
| `Floodgate-Spigot.jar` | `21570aff9ce17d6983928e8552777760e1ede5050026b04c686b0ae112e6fd7e` |
| `LuckPerms-Bukkit-5.5.71.jar` | `49cecb66fa1fd22a133039a490e9c1e5095a238e7cd66eb9d2a16fe6c897550d` |
| `SkinsRestorer.jar` | `a85b4a370f988741c9a38f4d0498262edacbf3220314790ac1c127461996359c` |
| `GriefPrevention-16.18.7.jar` (old) | `45e9907c61222e559ed2e099ffee0ede706a21243a31d7db549baf678708fdf0` |
| `Geyser-Spigot.jar` b1302 (old) | `e13592d8ef907657eb9bae6f778dcb6ccb7f4a5b4641baeeb298ff5d13ccc92f` |
| `grimac-bukkit-2.3.75-1299a2a.jar` (old) | `080e01c5545695b7e755f705d73da49c5eae9b86d67f1425f88f2c7b414f8da9` |
| `ViaVersion.jar` 5.12.2 (old) | `5b76329e2c832746dac7cae47a8b688bcba8d31254b6872134e98ae7d5c561d4` |
| `ViaBackwards.jar` 5.12.2 (old) | `a88617fa001469c3be0c8ba7f24a5bb2593294d176c1f81041d6bf4482c5d726` |

## Preview recommendation

### Must upgrade for `mc263`

- Paper `26.3` build `273`.
- GriefPrevention `16.18.8` (only for 26.3; its `api-version` is `26.3`).
- Geyser-Spigot build `1321`.
- GrimAC `2.3.75-2771209` (or `078259b` if we want the newest alpha).
- ViaVersion Jenkins `1517`, ViaBackwards Jenkins `831`.
- Multiplayer-sleep datapack `1.2.9-MC26.3`; remove the copied `1.2.8` zip.

### Can stay unchanged

- CoreProtect CE `25.0` (SQLite).
- LuckPerms Bukkit `5.5.71`.
- SkinsRestorer `15.12.6`.
- CommandWhitelist `2.13.1`.
- Floodgate build `141`.

### Do not install / do not carry over

- Do not put GriefPrevention `16.18.8` into the 26.2 profiles; it targets 26.3 only.
- Do not copy any `*.jar` from `instances/main/plugins` into `instances/mc263`.
- Do not keep `mcpeachpies_multiplayer_sleeping-1.2.8-MC26.1.zip` alongside 1.2.9.
- Do not move `instances/main/world`; copy it, because 26.3 may upgrade the save.

### Minimal sequence

1. Derive `profiles/paper-26-3-b273` from `baselines/paper-26-2-b135` (not from the live profile).
2. Set `profile.json` `minecraft_version` to `26.3`; keep `java_major=25` and the existing JVM args.
3. In `runtime.lock.json` replace Paper, GriefPrevention, Geyser, GrimAC, ViaVersion, ViaBackwards and the datapack; keep CoreProtect, LuckPerms, SkinsRestorer, CommandWhitelist and Floodgate.
4. Create `instances/mc263` with a copy of `world/` plus plugin data directories only; exclude all JARs, logs and `world.old`.
5. Add the `mc263` catalog entry pointing at the new profile, `instances/mc263`, `settings/mc263.json` and the Temurin 25 path.
6. `install_runtime.py --dry-run`, then install; `verify_runtime.py` must report no `UNMANAGED` entries.
7. `apply_config.py --instance mc263 --dry-run`, apply, then `serverctl.py --check run mc263`.
8. Boot once, confirm Paper 26.3, CoreProtect SQLite, GP 16.18.8, Geyser/Floodgate and Grim; stop and inspect `apply_config --check` drift.

## Risks / caveats

1. **Duplicate plugin JARs** — `install_runtime.py` only writes declared files and never deletes undeclared ones; `verify_runtime.py` reports them as `UNMANAGED`. Copying `instances/main/plugins` wholesale would load both old and new versions (especially GP 16.18.7 + 16.18.8).
2. **GriefPrevention 16.18.8 is 26.3-only** — `plugin.yml` `api-version: '26.3'` and Modrinth `game_versions=["26.3"]`. Keep `16.18.7` in both 26.2 profiles.
3. **Save-format upgrade is one-way** — 26.3 may bump the world DataVersion. The preview must run on a copy; do not point `mc263` back at `instances/main/world`.
4. **Root disk is tight** — 2.4G free; world copy 181M + plugin data + Paper 26.3 libraries/cache must fit. Keep the copy on the same filesystem and monitor `df` during the first boot.
5. **Config drift after first boot** — Paper 26.3 may add keys to `paper-global.yml` / `paper-world-defaults.yml`; expect a non-zero `apply_config --check` and refresh the baseline deliberately.
6. **JVM flag allowlist** — `scripts/instance_context.py:129-150` only permits heap, one GC and `-Dpaper.disableStartupVersionCheck`. Paper's recommended 26.3 flags (`-XX:+UseCompactObjectHeaders`, G1 tuning, etc.) cannot be added without changing the validator.
7. **Jenkins artifacts can be pruned** — ViaVersion 1517 / ViaBackwards 831 are pinned by SHA-256, but the URLs may disappear; keep local copies if the preview must be reproducible.
8. **CoreProtect stays SQLite** — CE 25.0 does not include the Patreon `migrate-db` extension; no DuckDB migration is part of this preview.
9. **One live instance** — the deployment-wide `entry` means `main`, `trials` and `mc263` cannot run concurrently; switching is a stop/start operation.
10. **Datapack cleanup** — the copied world carries the 1.2.8 zip; if it is left in place, `verify_runtime.py` flags it and both packs may load.
11. **Repository state** — production is at `e083154`; the local checkout is two commits ahead (`964273f`) and the CoreProtect baseline changes are still uncommitted. The preview needs those changes committed/pulled first.

## Not verified / not found

- No live 26.3 boot was performed; all compatibility claims above are vendor metadata plus JAR inspection.
- The earlier `5.12.4-SNAPSHOT+1146` / `+683` suffixes were not present in the downloaded artifacts. The Jenkins builds are `1517` (ViaVersion) and `831` (ViaBackwards), both reporting `5.12.4-SNAPSHOT` in `plugin.yml`.
- Geyser build `1325` exists (2026-12-08) and is newer than the pinned `1321`; `1321` was kept because its bytes were already verified.
- GrimAC `078259b` is newer than `2771209`; both declare 26.3, so the choice is a stability/recency trade-off rather than a compatibility gap.
- `grim.ac` and `ci.grim.ac` timed out from this network; Grim metadata was taken from Modrinth and GitHub's compare API.
