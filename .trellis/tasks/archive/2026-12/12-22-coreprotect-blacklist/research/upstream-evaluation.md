# CoreProtect-Blacklist upstream evaluation

- Date: 2026-12-22
- Task: 12-22-coreprotect-blacklist

## Upstream

- Repository: https://github.com/DereC4/CoreProtect-Blacklist
- Content at `74f0f65` (2026-12-02): `blacklist.txt` (9897 bytes), `README.md`,
  `updater.py` (README sync only), MIT license, GitHub Actions auto-update.
- Not a plugin or fork: a community `blacklist.txt` template. No tags or
  releases (created 2026-06-18, 6 stars); pin the commit instead of tracking
  `main`.
- Upstream `blacklist.txt`: 344 non-blank lines = 15 `;` comment lines + 8
  plain entries + 320 filtered `id@user` pairs (82 filter keys).
- Inspection clones live under `.tmp/CoreProtect-Blacklist/` and
  `.tmp/CoreProtect-v25/` (gitignored; not part of the change).

## CoreProtect semantics (CE 25.0)

Sources: `PlayPro/CoreProtect` tag `v25.0` (`docs/config.md` section
"Disabling Logging", `ConfigHandler.java`, `EntityKillLogger.java`,
`ReloadCommand.java`):

- `blacklist.txt` lives in the CoreProtect plugin directory; changes apply on
  restart or `/co reload`.
- Loader (`ConfigHandler.loadBlacklist`, `ConfigHandler.java:359-390`): strips
  spaces, lowercases, cuts at the first `;` (only comment syntax), then lines
  without `@` are plain blacklist entries and `object@user` lines are
  filtered entries.
- `isBlacklisted(user, object)` (`ConfigHandler.java:344-357`) matches plain
  entries on either the user or the object, otherwise checks the filtered
  pair.
- Entity kills (`EntityKillLogger`): skipped when the user is blacklisted;
  otherwise skipped by the entity entry unless the entity has a custom name
  (`data[4] != null`).
- Entities/filters require CoreProtect v24+; blocks since v23+. The baseline
  pins CE 25.0, so all entries are supported.

## Compatibility notes

- The upstream list includes newer-version entity IDs (`sulfur_cube`,
  `parched`, `nautilus`, ...); unknown IDs are inert.
- One duplicate (`minecraft:drowned@#iron_golem`); dedupe in our copy.
- Blacklist affects only new writes; existing rows remain until `/co purge`.

## Local measurement (evidence only)

`instances/main/plugins/CoreProtect/database.db` (30,457,856 bytes; local
snapshot last written by CE 24.1, production later moved to CE 25.0):

- `co_entity`: 2886 rows, dbstat 11,849,728 bytes (largest table);
  `sum(length(data))` = 7,711,318 bytes.
- `co_block`: 150,530 rows; action 3 (ENTITY_KILL) = 3341 rows.
- Top kill causes: `#lava` 586, `#fire` 356, `#fall` 354, `#dryout` 167,
  `#axolotl` 95, `#suffocation` 88, `#zombie` 79.
- Top killed entities: bat 797, zombie 430, glow_squid 290, skeleton 224,
  tropical_fish 187, spider 177, cave_spider 150, bogged 135.
- Plain-cause rows present: `#gravity` 2769 block rows, `#portal` 24,
  `#dispenser` 4 block + 103 container, `#hopper` 78 container.
- Simulated trimmed list: 1406/3341 kills skipped (42.1%), 1406 `co_entity`
  rows = 3,686,954 bytes of entity payload. Custom names were not decoded
  from the serialized blobs, so actual suppression is slightly smaller;
  named entities remain logged by design.

## Trim decisions

| Change | Reason |
| --- | --- |
| Remove plain `DerexXD`, `UT_Austin` | Upstream-server player names; a player-name entry hides that player's entire audit trail on any server |
| Remove `minecraft:iron_golem@*` (42), `minecraft:wandering_trader@*` (3), `minecraft:trader_llama@*` (4) | Grief-sensitive mobs; low volume (1 iron_golem kill in local DB) |
| Omit plain `#gravity` | 2769 rows locally, but `block-movement` underpins sand/gravel rollback fidelity |
| Omit plain `#hopper`, `#dispenser` | 78 / 103 container rows saved; dispenser/hopper traces matter for redstone and container investigation |
| Keep `#guardian`, `#cramming`, `#bonemeal` | Non-player farm/ambient noise; no current rows in local DB |
| Keep remaining 79 filter keys / 271 pairs | Farm-noise entity kills and portal/redstone block filters |
| Deduplicate the repeated `minecraft:drowned@#iron_golem` | Identical line |

Resulting kept set: 3 plain entries + 271 filtered pairs (79 keys).

## Deployment path notes

- `apply_config.classify("plugins/CoreProtect/blacklist.txt")` returns
  `source` (`scripts/apply_config.py:88`).
- `config.lock.json` must list every file under `config/`; unlisted files are
  refused (`scripts/apply_config.py:332`).
- `profiles/<id>/` is deployment-local and gitignored (`profiles/README.md`);
  a baseline change does not synchronize existing profiles. The operator
  copies the reviewed file and lock entry into the local profile, stops the
  instance, then runs `apply_config.py --instance <id> --dry-run`, applies
  without flags, and finishes with `--check`.
- The baseline currently bundles `CoreProtect/config.yml` and `language.yml`.
