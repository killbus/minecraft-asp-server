# Verification record (production)

Date: 2026-12-07, host `root@minecraft-server.lan`,
checkout `/root/srv/minecraft-asp-server`.

## Preconditions

- `git log -1` before migration: `d9c4651`; clean tree.
- No `paper-server.jar` process, no tmux session.
- `/` 3.3G free; `/mnt/HD2` 560G free; `instances/main` 1.6G.

## Rollback artifacts

- Quarantine: `/mnt/HD2/Documents/minecraft-asp-server/pre-migration-20261207T052726Z`
  - `deployment-state.tar` 1.7G, sha256
    `74e87bbf35da5ddaeb731a28692cb859117d2ffe3f2ea450832e7233e27f2878`
  - `repo-pre-migration.bundle` (created from `HEAD`; a bare SHA is not a valid
    bundle revision)
  - tag `pre-per-world-migration` -> `d9c4651`
- Pre-migration Duplicacy revision `main@r7` on both targets.

## Code

- Local push `feat/griefprevention-plugin:main` updated `origin/main`
  `0ef01c0..e083154` (fast-forward).
- Production `git merge --ff-only origin/main` -> `e083154`, clean tree.

## Data split

- `instances/main/trials` moved to `instances/trials/trials` (same filesystem).
- Non-save scaffolding copied to `instances/trials` (~450M); stale
  `Multiverse-Core`, `PackManagerPro`, `SlimeWorldManager` plugin data not copied.
- `world-fresh-backup`, `world.7z`, `fourth-run.log` moved to the quarantine;
  `world-fresh-backup` deleted on request.
- `find ... -name level.dat`: `instances/main/world/level.dat` and
  `instances/trials/trials/level.dat` only.
- Disk after split: 2.9G free; after snapshots: 2.7G free.

## Profiles and catalog

- `profiles/paper-26-2-b135` replaced from `baselines/paper-26-2-b135`
  (`config.lock.json` `846dd656...`, `runtime.lock.json` `122507fa...`).
  Previous bundle kept as `profiles/paper-26-2-b135.superseded`.
- `profiles/paper-26-2-b135-trials` uploaded from the locally validated bundle
  (`config.lock.json` `21743d32...`, `runtime.lock.json` `c5ac1ae4...`,
  `server.properties` `7a9b1579...`); no `GriefPreventionData/`.
- `settings/instances.json` gained `trials`; deployment UUID, `control_dir`,
  `entry`, timeouts and Duplicacy policy unchanged.
- `settings/trials.json` created from `main.json` with `worlds: {}`.
- `settings/main.json` corrected from `worlds: {"trials": null}` to
  `worlds: {}`; the key is decoded from the instance's own `level-name`
  (`world`), so the old entry was unreachable. Re-running
  `apply_config.py --instance main --check` kept `server.properties`
  `UNCHANGED` and `--check run main` still exited 0.

## Offline checks

- `install_runtime.py --dry-run` for the trials lock: 10 INSTALL, exit 1
  (dry-run signal). Runtime install + verify: main 1 INSTALL + 11 OK, trials
  1 INSTALL + 10 OK.
- `apply_config.py --instance main --dry-run/apply/--check`: exit 0, final
  `--check` all UNCHANGED.
- `apply_config.py --instance trials --dry-run/apply/--check`: exit 0, final
  `--check` all UNCHANGED; `server.properties` now `level-name=trials`,
  `server-port=25565`.
- `serverctl.py list`: `main` and `trials`, policy preserved.
- `serverctl.py --check run main` and `--check run trials`: exit 0.

## Runtime checks

- main: `Preparing level "world"`, `GriefPrevention v16.18.7` loaded and
  enabled, `0 total claims loaded`, Paper `Done (33.031s)`, Geyser done,
  graceful `stop`, no exceptions.
- trials: `Preparing level "trials"`, zero GriefPrevention log lines,
  Paper `Done (30.638s)`, Geyser done, graceful `stop`.
- `trials/trials/datapacks/` contains only the operator pack `trials_arrival/`.

## Snapshots

- `serverctl.py backup main` -> `main@r8` on both targets;
  `verify_backup --instance main --chunks` -> 8 revisions verified;
  `restore main --dry-run` -> code 0.
- `serverctl.py backup trials` -> `trials@r2` on both targets;
  `verify_backup --instance trials --chunks` -> 2 revisions verified;
  `restore trials --dry-run` -> code 0.
- Historical `backups/main/{20261129-163426-349565,20261130-102832-375901,20261130-113309-875421}`
  and `OWNER.json` unchanged.

## Known observations / remaining manual check

- Post-boot `apply_config --check` reports `UPDATE` for `paper-global.yml`,
  `paper-world-defaults.yml`, `plugins/CommandWhitelist/config.yml` and
  `plugins/GriefPreventionData/config.yml`. This is the documented
  plugin/Paper rewrite drift; do not treat it as a failed migration.
- Gameplay `/claim` with two real clients was not run in this session. The GP
  integration behaviour is covered by `docs/GRIEFPREVENTION-VALIDATION.md`;
  CommandWhitelist contains the full `griefprevention:*` player allowlist.
- An unpacked operator datapack (`trials_arrival/`) is world content, so the
  trials runtime lock declares `datapack_directories: []`. A declared datapack
  directory would make the verifier report the pack as `UNMANAGED`.

## 2026-12-10 follow-up: CoreProtect 25.0, 26.3 preview, Geyser 2.12.2

### CoreProtect 25.0 (SQLite, plan A)

- Both 26.2 instances upgraded from CE 24.1 to CE 25.0 (Modrinth `PTDli43x`,
  SHA-256 `830ae2ed...c06fed`); the old 24.1 JAR was removed so only one
  CoreProtect JAR loads.
- `config.yml` now pins `database-type: sqlite`. The plugin upgraded
  `database.db` in place (`Initial DB: 24.1`) and pre-upgrade history remained
  readable (`co lookup u:yinyue111 t:30d` returned 2026-12-06 records).
- CE 25.0 has no `/co migrate-db`; the migration extension ships only in
  Patreon builds. No DuckDB migration was performed. Details:
  `research/coreprotect-duckdb-migration.md`.
- Backup: `/mnt/HD2/Documents/minecraft-asp-server/cp25-20261210T062751Z`.

### mc263 Paper 26.3 preview

- Deployment-local `profiles/paper-26-3-b273`; `instances/mc263` was created
  from a copy of `instances/main/world` and plugin data, excluding all JARs.
- Paper 26.3-273, GriefPrevention 16.18.8, Geyser 2.12.2-b1332,
  GrimAC 2.3.75-2771209, ViaVersion/ViaBackwards 5.12.4 (1517/831),
  CoreProtect 25.0 and the 1.2.9-MC26.3 sleeping datapack.
- Boot `Done (33.097s)`, zero `ERROR`/`Exception` lines, CoreProtect old
  history readable. Details: `research/mc263-stack.md`.

### Geyser 2.12.2-b1332

- Applied to `main`, `trials` and `mc263`; `/geyser version` reports
  `Bedrock: 26.40 - 26.70` and `No updates available`.
- Verified on Paper 26.2 (`main`) and 26.3 (`mc263`); no Geyser config drift.
- Backup: `/mnt/HD2/Documents/minecraft-asp-server/geyser-20261210T085024Z`.

### State

- All instances stopped after verification; root filesystem 1.5G free.
- Remaining post-boot drift is the documented CommandWhitelist/GP rewrite;
  Paper line-ending rewrites were synced into the preview profile.
