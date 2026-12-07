# Migrate production to per-world per-instance and install GriefPrevention

## Goal

Move the production host from the retired single-instance multi-world model to
one native save per catalog v2 instance, and install GriefPrevention in the main
world as part of the same maintenance window. After the migration the operator
can start either `main` (world `world`) or `trials` (world `trials`) by catalog
instance ID, with no `--world` flag, and both instances pass offline preflight,
backup, and restore checks.

## Background

Production host `root@minecraft-server.lan`, checkout `/root/srv/minecraft-asp-server`
(`/srv` is empty). The host is stopped: no `java`/Paper process, no tmux/screen
session, no active Minecraft systemd unit.

Confirmed facts:

- Code: production `main` is `d9c4651`; `origin/main` is `0ef01c0` (one docs
  commit ahead). The migration lives on local `feat/griefprevention-plugin`
  `e083154`, 10 commits ahead of `origin/main` and not pushed. The branch is a
  clean fast-forward from `origin/main`.
- Git-ignored deployment state: `settings/*.json`, `profiles/*`, `instances/`,
  `backups/` are all ignored, so `git pull` never carries them.
- Data: `instances/main` holds three native saves — `world` (181M, current
  `level-name`), `trials` (966M), `world-fresh-backup` (6.7M) — plus
  `world.7z` (34M), `plugins` (158M), `paper-server.jar` (62M),
  `libraries` (84M), `versions` (56M), `cache` (59M), `packs` (28M).
  `du -sh instances/main` = 1.6G. Root filesystem has 3.3G free.
- Last launch: `--world trials` inside instance `main`; control state is
  `phase: FAILED`, `last_failure: "local readiness timed out"`. The live world
  is therefore `trials`; `world` is the older save.
- New code (`scripts/instance_context.py:342` `validate_single_world`) refuses
  any instance tree with more than one top-level `level.dat` and retires
  `--world` (exit 2). Startup also requires the declared save's `level.dat`
  (`scripts/instance_context.py:291` `_save_marker`).
- Catalog: `settings/instances.json` is already schema 2 with deployment UUID
  `32e6d445-44cd-439a-a9fb-f829d31d6cfa`, `control_dir var/instance-control`,
  one deployment-level `entry` (`127.0.0.1:25565`, `19132`,
  `frp-net.com:34003`), and a complete Duplicacy policy (two targets,
  `0:180/7:30/1:7`, `require_all: false`, cold start 60 min). Only `main` is
  declared.
- Backups: Duplicacy 3.3.1, repositories at `backups/duplicacy` and
  `/mnt/HD2/Documents/minecraft-asp-server/backups/duplicacy`. Old full-copy
  backups (1.2G/1.6G/1.6G) are historical and stay untouched. `/mnt/HD2` has
  560G free.
- Profile: production `profiles/paper-26-2-b135` is deployment-local and
  untracked (never tracked at `d9c4651`/`0ef01c0`/`e083154`), so an incoming
  commit cannot delete it. Its `server.properties` matches the template except
  for the three entry/settings substitutions, `bukkit.yml`/`permissions.yml`
  match the template, and `spigot.yml`/`commands.yml` already match the
  baseline. Its `config.lock.json`/`runtime.lock.json` are an older generation
  that omits CommandWhitelist, LuckPerms, and GriefPrevention.
- Baseline: the branch adds tracked `baselines/paper-26-2-b135/` with
  GriefPrevention 16.18.7, CommandWhitelist config (GP commands allowed),
  LuckPerms config + default group, `send-namespaced: false`, and the
  `mcpeachpies_multiplayer_sleeping` datapack. It is the reviewed provisioning
  source (`baselines/README.md`), not a live input.
- Baseline safety check against live state: live LuckPerms `config.yml` and
  `yaml-storage/groups/default.yml` are byte-identical to the baseline; live
  CommandWhitelist config is a strict subset of the baseline allowlist; the
  multiplayer-sleeping datapack is already installed in
  `instances/main/world/datapacks` with the same filename; live `spigot.yml`
  and `commands.yml` already equal the baseline bytes. Adopting the baseline
  therefore changes only the GP plugin, the CW allowlist, and the two lock
  files for `main`.
- Instance ports come only from the deployment-level `entry`
  (`scripts/entry_config.py`), so `main` and `trials` are mutually exclusive
  live; this migration provides switching, not two concurrent servers.

## Requirements

- R1 Preserve a rollback point before any change: verified offline Duplicacy
  snapshot plus an out-of-repo copy of `settings/`, `profiles/`,
  `instances/main/`, and the current `main` commit reference.
- R2 Publish the migration code so the production checkout fast-forwards on
  `main`; no manual cherry-pick and no `--world` compatibility shim.
- R3 Split the data with moves, not full copies, so the 3.3G root filesystem is
  not exhausted: `main` keeps `world`; `trials` becomes its own instance with
  the `trials` save and copied plugin data; `world-fresh-backup` is discarded;
  `world.7z` leaves the instance tree.
- R4 Copy plugin data (CoreProtect, LuckPerms, floodgate identity, other
  non-regenerable state) into the `trials` instance so it is independently
  operable; GriefPrevention claim data starts empty.
- R5 Declare both instances in the catalog, add `settings/trials.json`, and
  provision `profiles/paper-26-2-b135-trials` from the main profile with three
  deliberate divergences: `level-name=trials`, no GriefPrevention artifact or
  template, and no managed datapack (the trials save keeps its own unpacked
  operator datapack).
- R6 Install GriefPrevention in the main world with the reviewed baseline
  config, and keep claims state excluded from configuration application.
  `trials` must not load GriefPrevention and must not contain its JAR or
  `GriefPreventionData/`.
- R7 Validate offline before any start: `serverctl.py list`, `--check run` for
  both instances, `apply_config.py --instance <id> --dry-run` then apply.
- R8 Verify backup and restore on the new layout: `serverctl.py backup main`,
  chunk verification, and `restore --dry-run`; do not migrate or prune the
  historical full-copy backups.
- R9 Keep the migration reversible until the operator accepts the running
  result; the quarantined pre-migration copy stays until then.

## Acceptance Criteria

- [ ] `git log -1` on the host is the published migration commit and
  `scripts/serverctl.py` no longer accepts `--world`.
- [ ] `python -B scripts/serverctl.py list` reports `main` and `trials` with the
  preserved deployment UUID and the existing Duplicacy policy.
- [ ] `instances/main` contains exactly one native save (`world`) and no
  `trials`/`world-fresh-backup`; `instances/trials` contains exactly one native
  save (`trials`).
- [ ] `serverctl.py --check run main` and `--check run trials` both exit 0 while
  stopped, with `apply_config --instance <id> --dry-run` clean.
- [ ] The main instance loads GriefPrevention and `/claim` works for a
  non-op player, with CommandWhitelist still denying admin/economy commands.
- [ ] `serverctl.py backup main` produces a new Duplicacy revision, chunk
  verification passes, and `restore main --dry-run` reports the expected
  filtered set.
- [ ] `trials` starts from its own instance directory and serves the `trials`
  save with copied plugin data, without a GriefPrevention JAR or data directory,
  and with its own `datapacks/trials_arrival/` intact.
- [ ] Historical `backups/main/*` directories and the second Duplicacy mirror
  are unchanged.

## Out of Scope

- Running `main` and `trials` at the same time, per-instance entry ports, or a
  Velocity/proxy topology.
- Rewriting, pruning, or re-verifying the historical full-copy backups.
- Migrating the Windows development deployment or its `.tmp` fixtures.
- Upgrading Paper, Java, or any plugin version beyond the pinned baseline.
- Changing the advertised address, frpc/HAProxy/TLS scenes, or DNS.

## Open Questions

None. Profile content is decided: `main` uses the GriefPrevention baseline,
`trials` uses the same bundle minus GriefPrevention.
