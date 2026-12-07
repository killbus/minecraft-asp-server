# Design: production per-world per-instance migration

## 1. Boundaries

This is a deployment operation, not a feature change. The application code is
already written and tested on `feat/griefprevention-plugin`; the repository
deliverable is publishing that commit to `main`. Every other change happens on
the host inside Git-ignored paths:

- `settings/instances.json`, `settings/main.json`, `settings/trials.json`
- `profiles/paper-26-2-b135/`, `profiles/paper-26-2-b135-trials/`
- `instances/main/`, `instances/trials/`
- `var/instance-control/` (preserved, not rewritten by hand)

One deployment keeps one UUID (`32e6d445-44cd-439a-a9fb-f829d31d6cfa`), one
`control_dir`, one deployment-level `entry`, and one Duplicacy policy. The
`entry` contract is deployment-wide (`scripts/entry_config.py`), so `main` and
`trials` are mutually exclusive live. This migration provides instance
switching, not two concurrent servers.

## 2. Target layout

```text
/root/srv/minecraft-asp-server/
  settings/instances.json           # + trials, everything else preserved
  settings/main.json                # unchanged
  settings/trials.json              # new, same shape as main.json
  profiles/paper-26-2-b135/         # baseline bundle incl. GriefPrevention
  profiles/paper-26-2-b135-trials/  # baseline minus GriefPrevention
  instances/main/                   # world/ only, no trials, no backups
  instances/trials/                 # trials/ only, copied plugin data
  var/instance-control/             # preserved
  backups/                          # preserved; historical copies untouched
```

`instances/main` keeps: `world/`, `plugins/`, `config/`, `libraries/`,
`versions/`, `cache/`, `packs/`, `.paper/`, `.instance-control/`, `logs/`,
`paper-server.jar`, `server.properties`, `bukkit.yml`, `spigot.yml`,
`commands.yml`, `permissions.yml`, `eula.txt`, `ops.json`, `whitelist.json`,
`banned-*.json`, `usercache.json`.

Removed from the instance tree and parked in the quarantine directory:
`trials/` (moved to the new instance), `world-fresh-backup/`, `world.7z`,
`fourth-run.log`.

## 3. Data split

The root filesystem has 3.3G free and `instances/main` is 1.6G, so the split
must not duplicate the saves:

1. `mv instances/main/trials instances/trials/trials` — same filesystem, instant,
   no extra space.
2. Copy only non-save scaffolding into `instances/trials`: `config/`,
   `plugins/`, `libraries/`, `versions/`, `cache/`, `packs/`, `.paper/`,
   `paper-server.jar`, and the root server files listed above. Roughly 450M.
3. Do not copy `logs/`, `crash-reports/`, `.instance-control/`, `world.7z`,
   `fourth-run.log`, or the stale plugin data directories whose JARs are no
   longer installed (`Multiverse-Core`, `PackManagerPro`, `SlimeWorldManager`).
   They remain in the quarantine copy only.
4. Copy `plugins/CoreProtect`, `plugins/LuckPerms`, `plugins/floodgate`
   (identity key), `plugins/Geyser-Spigot`, `plugins/GrimAC`,
   `plugins/SkinsRestorer`, `plugins/ViaVersion`, `plugins/ViaBackwards`,
   `plugins/bStats`, `plugins/spark`, and `plugins/CommandWhitelist` data as
   they exist. CoreProtect's database is deployment-global today; copying it
   gives both instances the full history rather than silently truncating it.
5. The trials instance never receives `GriefPrevention-16.18.7.jar` or
   `plugins/GriefPreventionData/`.

After the copy, `instances/trials` has exactly one top-level `level.dat`
(`trials/level.dat`) and `instances/main` has exactly one (`world/level.dat`).

## 4. Profiles

The tracked baseline is the reviewed source of truth. The deployment-local
profile is replaced, not hand-merged:

```sh
cp -r baselines/paper-26-2-b135 profiles/paper-26-2-b135.new
mv profiles/paper-26-2-b135 profiles/paper-26-2-b135.pre-migration
mv profiles/paper-26-2-b135.new profiles/paper-26-2-b135
```

`profiles/paper-26-2-b135-trials` starts as a copy of the main profile with
exactly three divergences:

1. `config/server.properties`: `level-name=trials`.
2. Delete `config/plugins/GriefPreventionData/config.yml`.
3. Lock edits:
   - `config.lock.json`: drop the `plugins/GriefPreventionData/config.yml`
     entry; replace the `server.properties` sha256 with the hash of the trials
     template. All other hashes are unchanged because the bytes are unchanged.
   - `runtime.lock.json`: drop the `griefprevention` artifact, drop the
     datapack artifact, and set `datapack_directories` to `[]`. The trials save
     already carries an operator-authored unpacked datapack
     (`trials/datapacks/trials_arrival/`), which is world content rather than a
     locked runtime artifact; leaving a datapack directory declared would make
     `verify_runtime.py` report that pack as `UNMANAGED` and block startup.
   - `profile.json`: unchanged.

No lock hash is invented: every remaining file keeps the baseline hash, and the
only new hash is computed from the reviewed `level-name=trials` template. The
locks are validated by `install_runtime.py --dry-run` (structure and scope) and
by `apply_config.py --instance trials --dry-run` (template hash and rendering)
before any start.

Decision: the trials variant stays deployment-local under the ignored
`profiles/` tree and is not added as a second tracked baseline. `baselines/` is
the public reference set; a per-deployment variant belongs to the deployment.
The accepted cost is that nothing keeps the two local bundles in sync when the
baseline changes, so the derivation is recorded here and in `implement.md`.
Adding another world later should introduce a reviewed derive/provision tool
rather than a third hand-copied bundle.

Local derivation verified on 2026-12-07: `install_runtime.py --dry-run` listed
10 INSTALL entries with no structural error; `apply_config.py --instance
trials` and a following `--check` both exited 0 against a throwaway `.tmp`
deployment; the rendered `server.properties` shows `level-name=trials`,
`server-port=25565` and an empty `resource-pack`; `tests.test_apply_config`,
`tests.test_install_runtime`, `tests.test_instance_context` and
`tests.test_verify_runtime` ran 115 tests, all OK.

Baseline deltas that are deliberately accepted, with evidence:

- GriefPrevention 16.18.7 JAR + `GriefPreventionData/config.yml` (requested).
- CommandWhitelist allowlist grows from the live 49-line subset to the baseline
  superset; no existing entry is removed.
- The production profile's `spigot.yml` and `commands.yml` already equal the
  baseline bytes (`send-namespaced: false`, no `icanhasbukkit` alias), so those
  two files are no-ops for `main` and only define the trials copy.
- LuckPerms `config.yml` and `yaml-storage/groups/default.yml` are byte-identical
  to the live files, so applying them is a no-op.
- The multiplayer-sleeping datapack is already installed in the live
  `world/datapacks` under the same filename, so the lock match is a no-op for
  `main`; it stays main-only because the trials save has its own datapack.
- Live root config files have no operator-only keys: `server.properties` differs
  from the template only at `server-port`, `resource-pack` and
  `management-server-secret`, which are exactly the entry/settings
  substitutions. `bukkit.yml` and `permissions.yml` already match the template
  hashes; `spigot.yml` and `commands.yml` match the baseline hashes.

## 5. Catalog and settings

`settings/instances.json` gains one instance and keeps every other value:

```json
"trials": {
  "directory": "instances/trials",
  "java": "/root/.local/share/mise/installs/java/temurin-25.0.4+101.0.LTS/bin/java",
  "profile": "profiles/paper-26-2-b135-trials",
  "settings": "settings/trials.json"
}
```

`settings/trials.json` copies `main.json` verbatim (`MANAGEMENT_SERVER_SECRET`
literal, `resource_packs.default: null`, `worlds: {}`). The literal secret stays
as-is to keep this migration behaviour-neutral; converting it to `env:` is a
separate hardening change because it requires an operator-managed environment.

`main.json` drops the stale `worlds: {"trials": null}` entry and uses
`worlds: {}`. The pack key is decoded from the instance's own `level-name`
(`world`), so the old entry could never be selected; removing it is
behaviour-neutral and was confirmed with `apply_config.py --instance main
--check` (`server.properties` stayed `UNCHANGED`).

## 6. GriefPrevention lifecycle

- `install_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json
  --server-dir instances/main` downloads and hash-verifies the GP JAR.
- `apply_config.py --instance main` writes `GriefPreventionData/config.yml` and
  the CommandWhitelist/`spigot.yml`/`commands.yml` changes.
- First start generates the claims database, messages and schema files inside
  `plugins/GriefPreventionData/`; `apply_config.classify` already treats
  `messages.yml`, `_schemaversion`, `softmute.txt`, `bannedwords.txt` and the
  `claimdata/` tree as instance state, so later applies cannot overwrite them.
- Post-boot `apply_config --check` is expected to report the documented
  plugin-generated rewrites (`server.properties`, CommandWhitelist formatting,
  `paper-global.yml` line endings). That is a known observation, not a
  migration failure; record the output.

## 7. Control state compatibility

- `var/instance-control/state.json` records `phase: FAILED`, `world: trials`
  from the retired launcher. New code reads the catalog, not that `world`
  field, and creates a new generation on the next run.
- `deployment.lock` and `instances/main/.instance-control/lease.lock` are
  zero-byte flock files with no holder; the stopped host can acquire them.
- `instances/main/.instance-control/identity.json` is legacy and unread by the
  new code; keep it for rollback.
- The deployment UUID and `backup_policy_fingerprint` are unchanged, so
  `validate_policy_binding` sees the same policy.

## 8. Rollback

Rollback points, in order of preference:

1. Quarantine directory on `/mnt/HD2` holding `settings/`, `profiles/`,
   `instances/`, plus a `git bundle`/commit ref of `d9c4651`.
2. Pre-migration Duplicacy revision created with the old code while stopped
   (deduplicated; the tar copy is the space-independent fallback).
3. Code rollback with `git switch --detach d9c4651` (production tree is clean).

Rollback steps: stop the instance, restore the quarantined `settings/`,
`profiles/`, `instances/`, remove any GP JAR/`GriefPreventionData/` created by
the migration, check out `d9c4651`, then start with the old `--world` launcher.
The quarantine and the pre-migration snapshot are deleted only after the
operator accepts the running result.

## 9. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Root filesystem exhaustion | `mv` the 966M save; copy ~450M of scaffolding; verify `df` before and after |
| Hand-edited trials locks | only remove entries and recompute one sha256; validate with install dry-run + apply dry-run + repo tests |
| Profile replacement overwrites live plugin policy | LuckPerms files verified byte-identical; CommandWhitelist verified a strict subset; profile backed up first |
| Stale `--world` in old launch state | new launcher ignores it; `--world` is refused with exit 2 |
| GP first start rewrites its own config | claims/messages are instance state by `classify`; post-boot check recorded as known |
| Two instances started at once | deployment-level `entry` ports collide; start one at a time and stop before switching |
| Historical full-copy backups confused with new snapshots | never move/prune `backups/main/*`; new revisions go to the Duplicacy repositories only |
