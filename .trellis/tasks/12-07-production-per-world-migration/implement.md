# Implement: production per-world per-instance migration

## Execution model

The coordinator runs every host step in this session over SSH with explicit
operator approval; destructive steps are separate commands with a checkpoint
between them. No parallel sub-agent touches the production host: SSH escalation
is reviewed per command and the steps are strictly ordered.

Host: `root@minecraft-server.lan`, checkout `/root/srv/minecraft-asp-server`.
All host commands below run from that directory.

## Phase 0 — Preconditions (read-only)

```sh
cd /root/srv/minecraft-asp-server
git status --short && git log -1 --oneline
pgrep -af 'java|paper|frpc|haproxy' || echo "no server processes"
tmux ls 2>/dev/null || echo "no tmux sessions"
df -h / /mnt/HD2
du -sh instances/main
find instances/main -maxdepth 1 -name level.dat -o -maxdepth 1 -type d -name 'world*'
sha256sum instances/main/server.properties instances/main/bukkit.yml instances/main/spigot.yml \
          instances/main/commands.yml instances/main/permissions.yml
sha256sum profiles/paper-26-2-b135/config/server.properties profiles/paper-26-2-b135/config/bukkit.yml \
          profiles/paper-26-2-b135/config/spigot.yml profiles/paper-26-2-b135/config/commands.yml \
          profiles/paper-26-2-b135/config/permissions.yml
```

Expected: clean tree at `d9c4651`, no Java process, 3.3G free on `/`, 560G on
`/mnt/HD2`. Abort if a server process or tmux session is alive. The live
`server.properties` may differ from its template only at the three
entry/settings placeholders; `bukkit.yml`/`permissions.yml` must match the
template and `spigot.yml`/`commands.yml` must match the baseline bytes. Any
other difference means operator drift and must be reviewed before Phase 6.

## Phase 1 — Rollback artifacts

Checkpoint: nothing has been modified yet.

```sh
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
Q=/mnt/HD2/Documents/minecraft-asp-server/pre-migration-$STAMP
mkdir -p "$Q"
echo "$Q" > .tmp/pre-migration-quarantine.path
cd /root/srv/minecraft-asp-server
tar -cf "$Q/deployment-state.tar" settings profiles instances
git bundle create "$Q/repo-pre-migration.bundle" d9c4651
git tag -f pre-per-world-migration d9c4651
sha256sum "$Q/deployment-state.tar" > "$Q/deployment-state.sha256"
python -B scripts/serverctl.py backup main || echo "old-code snapshot refused; tar copy is the rollback source"
du -sh "$Q" && df -h /
```

Every later phase re-reads the path with
`Q=$(cat /root/srv/minecraft-asp-server/.tmp/pre-migration-quarantine.path)`.
Record `$Q` in the task notes. Do not delete `backups/main/*`.

## Phase 2 — Publish and fast-forward code

Local (this checkout, no branch switch, unrelated edits untouched):

```sh
git push origin feat/griefprevention-plugin:main
```

This is a fast-forward: `origin/main` is an ancestor of `e083154`.

Host:

```sh
cd /root/srv/minecraft-asp-server
git fetch --prune origin
git merge --ff-only origin/main
git log -1 --oneline
git status --short
python -B scripts/serverctl.py --help
```

Expected: HEAD `e083154`, clean tree, `--world` absent from usage.
Rollback point: `git switch --detach pre-per-world-migration`.

## Phase 3 — Split the instance data

Checkpoint: code is published, data untouched.

```sh
cd /root/srv/minecraft-asp-server
Q=$(cat .tmp/pre-migration-quarantine.path)
mkdir -p instances/trials
mv instances/main/trials instances/trials/trials
cd instances
for item in config plugins libraries versions cache packs .paper \
            paper-server.jar server.properties bukkit.yml spigot.yml \
            commands.yml permissions.yml eula.txt ops.json whitelist.json \
            usercache.json banned-ips.json banned-players.json; do
  [ -e "main/$item" ] && cp -a "main/$item" "trials/$item"
done
rm -rf trials/plugins/Multiverse-Core trials/plugins/PackManagerPro trials/plugins/SlimeWorldManager
mkdir -p "$Q/discard"
mv main/world-fresh-backup main/world.7z main/fourth-run.log "$Q/discard/"
cd /root/srv/minecraft-asp-server
find instances/main instances/trials -maxdepth 2 -name level.dat
du -sh instances/main instances/trials && df -h /
```

Expected: two `level.dat` lines — `instances/main/world/level.dat` and
`instances/trials/trials/level.dat`; `instances/trials` has no
`GriefPrevention-*.jar` and no `plugins/GriefPreventionData`.

Rollback: stop, remove `instances/trials`, `mv instances/trials/trials
instances/main/trials` (reverse order), restore the tar.

## Phase 4 — Build the trials profile

Local build and validation first, then transfer:

```powershell
Copy-Item -Recurse -Force baselines/paper-26-2-b135 profiles/paper-26-2-b135-trials
```

Apply the three divergences with a reviewed edit:

1. `profiles/paper-26-2-b135-trials/config/server.properties`:
   `level-name=trials`.
2. Delete `profiles/paper-26-2-b135-trials/config/plugins/GriefPreventionData/config.yml`.
3. `config.lock.json`: drop the `plugins/GriefPreventionData/config.yml` entry,
   set the `server.properties` sha256 to the new template hash.
4. `runtime.lock.json`: drop the `griefprevention` artifact, drop the
   datapack artifact, and set `datapack_directories` to `[]`. The trials save
   keeps its own unpacked `datapacks/trials_arrival/`; a declared datapack
   directory would make the verifier report it as `UNMANAGED`.

Local validation:

```powershell
python -B scripts/install_runtime.py --lock profiles/paper-26-2-b135-trials/runtime.lock.json --server-dir .tmp/trials-check/instances/trials --dry-run
python -B scripts/apply_config.py --instance trials --dry-run   # against a .tmp catalog
python -B -m unittest discover -s tests -v
```

Host:

```sh
cd /root/srv/minecraft-asp-server
rm -rf profiles/paper-26-2-b135.superseded
mv profiles/paper-26-2-b135 profiles/paper-26-2-b135.superseded
cp -a baselines/paper-26-2-b135 profiles/paper-26-2-b135
sha256sum profiles/paper-26-2-b135/config.lock.json
```

The trials profile arrives via `scp` into `profiles/paper-26-2-b135-trials`.
`profiles/paper-26-2-b135.superseded` is the immediate profile rollback (the
tar copy holds the same bytes).

## Phase 5 — Catalog and settings

Edit `settings/instances.json` in place (keep `deployment_id`, `control_dir`,
`entry`, `timeouts`, `backup` byte-identical):

```json
"trials": {
  "directory": "instances/trials",
  "java": "/root/.local/share/mise/installs/java/temurin-25.0.4+101.0.LTS/bin/java",
  "profile": "profiles/paper-26-2-b135-trials",
  "settings": "settings/trials.json"
}
```

Create `settings/trials.json` as a copy of `settings/main.json` with
`resource_packs.worlds` set to `{}`.

```sh
python -B scripts/serverctl.py list
```

Expected: `main` and `trials`, one deployment UUID, the two Duplicacy targets
and the existing retention policy.

## Phase 6 — Install runtime and apply configuration

```sh
cd /root/srv/minecraft-asp-server
python -B scripts/install_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/main
python -B scripts/install_runtime.py --lock profiles/paper-26-2-b135-trials/runtime.lock.json --server-dir instances/trials
python -B scripts/verify_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/main
python -B scripts/verify_runtime.py --lock profiles/paper-26-2-b135-trials/runtime.lock.json --server-dir instances/trials
python -B scripts/apply_config.py --instance main --dry-run
python -B scripts/apply_config.py --instance main
python -B scripts/apply_config.py --instance trials --dry-run
python -B scripts/apply_config.py --instance trials
python -B scripts/apply_config.py --instance main --check
python -B scripts/apply_config.py --instance trials --check
```

Expected: both `--check` runs exit 0 before first start; `main` gains
`plugins/GriefPrevention-16.18.7.jar` and
`plugins/GriefPreventionData/config.yml`; `trials` gains neither.

## Phase 7 — Offline preflight

```sh
python -B scripts/serverctl.py list
python -B scripts/serverctl.py --check run main
python -B scripts/serverctl.py --check run trials
```

Expected: both exit 0, each reporting its selected instance and exactly one
native save.

## Phase 8 — Start and verify main

```sh
mkdir -p /root/srv/minecraft-asp-server/.tmp
tmux new-session -d -s main 'cd /root/srv/minecraft-asp-server && scripts/start.sh --instance main'
tmux pipe-pane -o -t main 'cat >> /root/srv/minecraft-asp-server/.tmp/main-run.log'
sleep 90 && tmux capture-pane -pt main | tail -40
```

Verify in the console: Paper reaches `Done`, Geyser starts, GriefPrevention
enables, no `--world` argument, `level-name=world`.

Gameplay check (operator or two clients): a non-op player runs `/claim 5`,
trusts a second player, the trusted player can open a chest and the untrusted
one cannot; `/griefprevention:claim` resolves; admin commands stay denied.

Stop gracefully:

```sh
tmux send-keys -t main 'stop' Enter
sleep 30 && tmux capture-pane -pt main | tail -20
pgrep -af 'paper-server.jar' || echo "exited"
tmux kill-session -t main 2>/dev/null
```

## Phase 9 — Start and verify trials

```sh
mkdir -p /root/srv/minecraft-asp-server/.tmp
tmux new-session -d -s trials 'cd /root/srv/minecraft-asp-server && scripts/start.sh --instance trials'
tmux pipe-pane -o -t trials 'cat >> /root/srv/minecraft-asp-server/.tmp/trials-run.log'
sleep 90 && tmux capture-pane -pt trials | tail -40
```

Verify: `level-name=trials`, the trials save loads, no GriefPrevention
enablement, copied CoreProtect/LuckPerms data is present. Stop with `stop`.

## Phase 10 — Backup, verification and restore drill

```sh
cd /root/srv/minecraft-asp-server
python -B scripts/serverctl.py backup main
python -B scripts/verify_backup.py --instance main --chunks
python -B scripts/serverctl.py restore main --dry-run
python -B scripts/serverctl.py backup trials
python -B scripts/verify_backup.py --instance trials --chunks
python -B scripts/serverctl.py restore trials --dry-run
```

Expected: two new revisions under the existing storage namespaces, chunk
verification clean, dry-run restore listing the filtered set. Historical
`backups/main/*` untouched.

## Phase 11 — Acceptance and cleanup

- Record `apply_config --check` after the first boots; the documented
  plugin-generated rewrites are expected and must be listed in the task notes.
- Confirm the operator accepts a main-world login.
- Delete `$Q/discard/world-fresh-backup` (explicitly discarded). Keep
  `world.7z`, `fourth-run.log` and the sleeping datapack copy in the
  quarantine until the operator confirms they are no longer needed.
- Keep `$Q` and the pre-migration Duplicacy revision until the operator
  confirms rollback is no longer needed.
- Archive the task with the verification log excerpts.

## Validation summary

| Check | Command | Pass condition |
| --- | --- | --- |
| Code | `git log -1` | `e083154` |
| Catalog | `serverctl.py list` | `main` + `trials`, one UUID, unchanged policy |
| Save invariant | `find ... -name level.dat` | exactly two, one per instance |
| Runtime | `verify_runtime.py` | exit 0, no `UNMANAGED` JAR |
| Config | `apply_config --check` | exit 0 before first start |
| Preflight | `--check run <id>` | exit 0 for both |
| Main runtime | console | Paper ready, Geyser + GP enabled |
| Trials runtime | console | Paper ready, GP absent |
| Backup | `backup` + `verify_backup --chunks` | new revision, clean chunks |
| Restore | `restore --dry-run` | expected filtered set |

## Rollback points

1. After Phase 1: no changes yet, `$Q` exists.
2. After Phase 2: `git switch --detach pre-per-world-migration`.
3. After Phase 3: restore `deployment-state.tar`.
4. After Phase 4: move `profiles/paper-26-2-b135.superseded` back.
5. After Phase 5–7: restore settings + profiles + instances from `$Q`, then the
   code rollback.
6. After a first GP start: also remove the GP JAR and
   `plugins/GriefPreventionData/` before returning to `d9c4651`.
