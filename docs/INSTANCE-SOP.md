# Isolated Paper instances

The lifecycle runs one Paper game-server JVM per deployment. Each catalog v2
instance owns exactly one native save plus its player files, plugin databases,
configuration and runtime artifacts (`per-world per-instance`). Geyser-Spigot
runs inside the selected Paper JVM. To change worlds, stop the current instance
and start the target instance; players reconnect through the same public
Java/Bedrock entry.

Run `serverctl.py list` to inspect declared instances, `--check run <id>` to
validate one, then start it through the usual launcher. Startup checks
configuration, installed runtime, Java, the prepared save and backup targets.
Every server requires catalog v2 and an explicit `profiles/<profile-id>` bundle
(the historical `server/` root adapter is retired). There is no admission file,
approval step or acceptance report to maintain.

## Requirements and files

Use Python 3.11+ on Linux or supported Windows 10/11. Prepare the deployment
environment once with a suitable installed Python:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

On Windows CMD:

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Launchers select a present `ASP_PYTHON`, otherwise `settings/python.path` if it
exists, otherwise the deployment `.venv` executable shown above. They refuse an
invalid selection rather than searching PATH, and never install dependencies.
No activation is required. To reuse an existing external venv, write its absolute
Python executable path once into the ignored `settings/python.path`, as plain
UTF-8 without BOM, with at most one final newline. For example on Linux:

```sh
printf '%s\n' '/absolute/existing/venv/bin/python' > settings/python.path
```

Review an existing pointer before replacing it. Do not put shell commands, quotes
or environment-variable expressions in that file. An explicit `ASP_PYTHON` is a
literal absolute executable path too; an empty value is an error. Use `unset
ASP_PYTHON` to return to pointer/default selection in Bash. Python and dependencies
are external recovery prerequisites; the pointer does not package an environment.

Commands below written as `python -B scripts/...` mean an explicit invocation
using that same prepared interpreter: substitute `.venv/bin/python`,
`.venv\Scripts\python.exe`, or the external executable path. Direct `.py` calls
use the interpreter you invoke. Launchers, nested scenes and tmux panes preserve
the selected environment. Python is required for preflight, backup, restore and
scene teardown; runtime operations use only the standard library. Genuine
serverless scene operations remain independent of Python. If a running scene
must be stopped and Python is unavailable, teardown refuses before removing its
sidecars.

Process ownership supports Linux and Windows; macOS refuses safely. Java is
selected per instance and must match its declared major. The public reference
baseline is `baselines/paper-26-2-b135/` (Paper 26.2 build 135 and Java 25).

The layout separates reviewed profile inputs from mutable state. Actual
`profiles/<profile>/` bundles, like host settings, are deployment-local and
ignored by Git. Only `profiles/README.md` is public under that directory.
Git-tracked reference bundles live under `baselines/<profile>/`; operators
explicitly provision and update complete local profiles (for example
`cp -r baselines/paper-26-2-b135 profiles/paper-26-2-b135`). A Git pull never
synchronizes existing local profiles.

For adding or upgrading a plugin, start with the
[Plugin Integration spec](../.trellis/spec/backend/plugin-integration.md).
It connects baseline artifact/config changes, LuckPerms and CommandWhitelist,
and the required checks. Stop and back up with the prior valid sources before
updating a local profile, then explicitly install/apply the reviewed inputs.
`ASP-SOP.md` is historical and does not define the current plugin inventory.

```text
baselines/<profile>/                    Git-tracked reference profile bundle (4-piece template)
profiles/<profile>/profile.json         local engine/release/Java/JVM declaration
profiles/<profile>/runtime.lock.json    exact artifacts/builds/checksums
profiles/<profile>/config.lock.json     template checksums and placeholders
profiles/<profile>/config/              complete template bundle
settings/instances.json                 ignored v2 catalog and shared backup policy
settings/<instance>.json                ignored host settings for that instance
settings/python.path                    optional ignored external Python pointer
.venv/                                  optional ignored deployment Python environment
public/packs/                           ignored immutable shared resource-pack ZIPs
instances/<instance>/                   ignored complete runtime and mutable state
var/instance-control/                   private control/lease and backup state
.tmp/startup/<instance>/                disposable native properties projection
```

Every instance requires a complete `profiles/<profile>/` bundle with an on-disk
`profile.json` (the historical `legacy` / `profile: "."` root adapter is
retired). No 26.3 or 1.21.x profile, unverified build, compatibility claim or
automatic data conversion is supplied.

## Prepare a catalog

1. Stop the old server using its actual console or supported scene teardown.
   Confirm process exit and make a verified offline backup before migration.
   The tooling does not take over or kill externally launched Java processes.
2. Copy the v2 `settings/instances.example.json` to ignored `settings/instances.json`
   only if it does not already exist. Set an operator-created deployment UUID,
   real Java executable, public advertised address and per-instance paths.
   Related checkouts share that UUID and the absolute control directory. An
   unrelated deployment must receive a new UUID and separate backup bases.
3. Prepare one host settings file per instance using the existing schema. Keep
   credentials as `env:NAME`; explicit configuration application resolves them.
   Entry ports and the advertised address belong only to catalog entry; remove
   all four reserved entry names from settings and the rendering environment.
   Remove any old settings `backup` section; configure one complete top-level
   backup policy in the catalog (below). Resource-pack policies keep
   their `default`/`worlds` behavior. Catalog startup does not resolve unrelated
   secrets, install artifacts or apply templates.
4. Install and apply a complete profile explicitly while its instance is stopped.
   Select its ID for application so the catalog provides all profile/settings
   paths. For an ordinary profile with a prepared declaration:

   ```sh
   python -B scripts/install_runtime.py --lock profiles/baseline/runtime.lock.json --server-dir instances/trials
   python -B scripts/apply_config.py --instance trials --dry-run
   python -B scripts/apply_config.py --instance trials
   ```

   These paths require a prepared v2 declaration/profile; this repository does
   not create `profiles/baseline` for you. Unmarked roots resolve to an exact
   catalog declaration before writes, so installation can precede the first start.
   Undeclared roots refuse. Registered raw-path writers must
   match their selected bundle/settings and acquire the same offline root lease.
   Raw apply/check/dry-run requires explicit selected `--settings`; `--instance`
   instead derives it and refuses explicit raw path flags. A path inside an
   instance cannot act as a separate root. Previews create no files or leases;
   apply alone takes the existing offline lease. Installed semantics remain a
   startup check, never an implicit request to apply.
5. Prepare or copy the entire compatible native save offline into its instance.
   Catalog startup requires an existing regular `level.dat`. Every instance owns
   exactly one native save, named by its `server.properties` `level-name`
   (default `world`); the retired `--world` option is refused. A second world
   requires a separate catalog v2 instance. Copies diverge after play; switching
   instances neither downgrades nor merges saves.
6. Run `python -B scripts/serverctl.py list` and
   `python -B scripts/serverctl.py --check run <id>` (substitute the actual
   instance), then use the normal launcher. Successful preflight reports its
   result and selected instance.

IDs are lowercase `[a-z0-9][a-z0-9_-]*` and exclude Windows device names. Paths
resolve from the deployment root, not caller cwd. Links/junctions, Windows path
aliases, nested data roots, shared settings and overlapping source/control/backup
paths refuse. Never remove leases or control state to bypass a refusal.

## Migrate configuration and policy

Stop the server and take a verified offline backup with the previous release
before replacing code. Save the previous code/configuration references. Missing
or v1 catalogs refuse with migration guidance; do not upgrade under a running
instance. Never automatically overwrite host files with examples.

For a no-catalog source, declare the existing `server/` directory as a catalog
v2 instance. For catalog v1, preserve UUID/control directory/instance IDs/data
paths. Reconcile all previous per-instance targets into one deliberate
Duplicacy policy:

```json
{
  "backup": {
    "targets": ["backups/duplicacy"],
    "retention": ["0:180", "7:30", "1:7"],
    "require_all": false,
    "cold_start": {"enabled": true, "min_interval_minutes": 60}
  }
}
```

`targets`, `retention`, `require_all` and `cold_start` are required. Optional
`password` (`env:NAME`), `zstd`, `binary` and `exclude` keys are documented in
[settings/README.md](../settings/README.md#deployment-backup-policy). Targets
are repository-relative or absolute local paths and/or remote Duplicacy storage
URLs; the first is primary and later targets are bit-identical mirrors. All
instances share the storage list and isolate snapshots by instance ID. Legacy
integer `keep` refuses with a migration error.

Remove any `backup` member from instance settings and unset KEEP,
BACKUP_REQUIRE_ALL, BACKUP_MIN_INTERVAL, ASP_SKIP_BACKUP, ALLOW_ONLINE,
SETTINGS_DIR, BACKUP_ROOT and BACKUP_TARGETS. Nonempty values, including `0`,
refuse mutations rather than override the catalog.

`serverctl.py list` shows the declared policy and resolved targets. Backup is
strictly offline: stop the instance, prove exit, then run
`serverctl.py backup <id>`. A running instance holds its leases and backup exits
`3`. Manual backups always create a fresh revision; cold-start backup is
optional and non-fatal. Historical full-copy directories under `backups/` are
not moved or pruned; verify or restore them with their matching historical
tooling.

Rollback requires stopping the server and restoring compatible code,
configuration and native state. Older code cannot read newer snapshot formats;
leave archives intact and retain the matching verifier.

## Migrate entry inputs

The catalog entry now generates Paper's server port, Geyser's signalling and
explicit media ports, and its advertised-address singleton. These correspond to
reserved `PAPER_SERVER_PORT`, `GEYSER_SIGNAL_PORT`, `GEYSER_MEDIA_PORT` and
`GEYSER_ADVERTISE_ADDRESS`. Duplicate settings/CLI/render-environment inputs
refuse even when equal, empty or unused. Listener binds and forwarding/trust
options remain profile-owned; an incompatible bind refuses before application.

1. Stop the instance and take/verify any required backup using the prior matching
   code, settings and templates/locks. Preserve those sources and native files
   before upgrading.
2. Update code and every affected profile's complete templates/lock. Keep
   catalog2, deployment/instance identities, paths and backup policy. Remove the
   four reserved names from every instance settings file, CLI snippets and
   render-command environment; configure their values only in entry.
3. Run selected dry-run, apply and check for each affected stopped instance.
   The full rendered semantic contract is checked before native replacement.
   Each file replacement is atomic, but a later write failure/source edit may
   leave partial application. Correct the cause, explicitly reapply and check.
   A stopped instance remains configurable with retired settings; rendering
   refuses them.
4. Review external scene target arguments and media relay/public routing
   separately. No frpc/HAProxy/DNS/TLS configuration is generated by apply.
   Run normal preflight and verify native/network behavior after starting.

An entry-only change still requires stopped explicit apply and native/network
checks appropriate to its new coordinates, even if no lock digest changes.
Rollback restores compatible code, profile/locks, settings and native files; putting a retired settings key back under new code refuses.
This migration does not rewrite backup history; historical full-copy directories
remain untouched.

Generic file comparison requires explicit `--artifact --check` or
`--artifact --dry-run`. It accepts only bundles without reserved entry inputs,
never writes or makes a deployment claim, and does not depend on a
catalog. It cannot apply or silently replace failed selected validation.

## Start, inspect, back up and stop

```sh
python -B scripts/serverctl.py list
python -B scripts/serverctl.py --check run main
python -B scripts/serverctl.py run main
python -B scripts/serverctl.py backup main
python -B scripts/serverctl.py restore main --dry-run
```

`run` performs preflight and then hands the foreground TTY directly to Paper;
there is no resident supervisor or background lifecycle owner. Paper's console
`stop`, Ctrl+C and normal close request graceful shutdown. Omitting the instance
selects the catalog default. The retired verbs `adopt`, `start`, `switch`,
`status`, `stop` and `_owner`, and the retired `--world` option, are refused with
exit code 2.

The familiar launchers delegate to `run`:

```sh
scripts/start.sh --instance main
scripts\start.cmd --instance main -pause
```

Each instance owns exactly one native save, named by its `server.properties`
`level-name` (default `world`). To switch worlds, stop the current instance,
prove Java exit, optionally back it up, and start the target instance. There is
no automatic stop/snapshot/start transaction. Independent frp, HAProxy, TLS and
pack HTTP processes may keep running; players reconnect after the target starts.
Missing/v1/invalid catalogs refuse with migration guidance.

Exit codes are `0` success, `1` runtime/backup/restore failure, `2` invalid or
unsafe preflight/usage, and `3` busy. `run` preserves Paper's exit status.

## Entry processes and packs

Both scenes accept optional `--instance ID` and refuse the retired `--world`
option with exit code 2; preflight runs before any sidecar. The shared scene
requires catalog Java/signalling targets to match its arguments and requires
`--proxy-protocol`. Catalog mode uses generated HAProxy configuration;
arbitrary custom HAProxy semantics are not validated by this release. Keep
these existing listener roles:

| Role | Existing local endpoint |
| --- | --- |
| Selected Paper target | `127.0.0.1:25565` |
| Geyser signalling/media | `127.0.0.1:19132`, TCP/UDP |
| Shared mux | `127.0.0.1:25566` |
| TLS internal stage | `127.0.0.1:25567` |
| LAN Java entry | `0.0.0.0:25564` |
| Pack HTTP | `127.0.0.1:8000` |

Starting another instance does not down/up/reload frp, HAProxy, TLS or pack
HTTP. Scene `down` sends the server pane a normal stop and waits for it to exit
before teardown. If shutdown fails, the session, mux and entry state remain.
Serverless scenes and deferred server composition remain supported.

### Shared public resource packs

The Minecraft deployment owns `public/packs/`, ignored by Git and separate from
instance/private/control data. Its URL prefix is fixed `/packs/`. Publish complete
ZIPs while the instance is stopped; the publisher copies without overwriting a
different file at an existing name:

```sh
python -B scripts/publish_pack.py /path/to/pack.zip
python -B scripts/publish_pack.py /path/to/pack-a.zip --name pack-a.zip
```

The default name is the content SHA-256 plus `.zip`. Explicit names preserve an
existing URL during migration. The result supplies SHA-1/SHA-256 and a descriptor
template; review its public host before putting it into instance settings:

```json
{"url":"https://bedrock.example.com:34003/packs/pack-a.zip","sha1":"<40 hex from publication>","asset":"pack-a.zip"}
```

`asset` means the file is locally owned and required for complete backup. Omit it
for remote-only packs; backup records those as external and does not download them.
Names are flat portable ZIP filenames, and local URLs must have exactly the matching
`/packs/<asset>` path without query/fragment. Direct serving:

```sh
scripts/serve-packs.sh --bind 127.0.0.1 --port 8000
```

Shared scenes use `--serve-packs` with the same default root and prefix; no
`MUX_PACKS_DIR` is needed. A differing owned directory or prefix refuses; an equal
override is only an assertion. `--packs HOST:PORT` remains an external backend.
GET/HEAD serve checked ZIP files only, without listings, traversal or links, including
files replaced after service startup. Startup projection remains instance-private.

To migrate existing instance packs, copy/publish exact bytes using the old filename,
verify the existing URL path and SHA-1, then add asset to each applicable default/world
slot. Retain the old copy until HTTP and recovery verification pass. Adding only
asset with unchanged URL/SHA-1 does not require apply_config. A different old URL
prefix requires an explicit URL/configuration transition; directory copying alone
cannot preserve it. This command does not build packs or collect old versions.

## GriefPrevention claims plugin

The `paper-26-2-b135` baseline ships GriefPrevention 16.18.7. The pinned artifact
is declared as `griefprevention` in `baselines/paper-26-2-b135/runtime.lock.json`
with its download URL and SHA-256; `install_runtime.py` installs it to
`plugins/GriefPrevention-16.18.7.jar` and `verify_runtime.py` checks those exact
bytes. Do not add 17/18 builds or a second claim plugin. LuckPerms is unchanged:
GriefPrevention player permissions default to `true`, admin permissions to `op`,
and ops keep `commandwhitelist.bypass`.

The ordinary-player CommandWhitelist entries include each selected GP command
and alias both as a bare label and with the `griefprevention:` namespace.
CommandWhitelist 2.13.1 matches the complete label; allowing `claim` alone does
not allow `griefprevention:claim`. Admin and economy commands remain outside
that list in both forms. The underlying GP permission checks still apply.

### Policy and data layout

The only GriefPrevention entry in `config.lock.json` is the template
`config/plugins/GriefPreventionData/config.yml`. The plugin owns the data
directory `plugins/GriefPreventionData/` and rewrites `config.yml` there at every
enable. Deliberate policy values in that template:

| Key | Value |
| --- | --- |
| `GriefPrevention.Claims.Mode.world` | `Survival` |
| `GriefPrevention.Claims.InitialBlocks` | `100` |
| `GriefPrevention.Claims.Claim Blocks Accrued Per Hour.Default` | `100` |
| `GriefPrevention.Claims.Max Accrued Claim Blocks.Default` | `80000` |
| `GriefPrevention.Claims.MaximumNumberOfClaimsPerPlayer` | `0` |
| `GriefPrevention.Claims.AutomaticNewPlayerClaimsRadius` | `4` |
| `GriefPrevention.Claims.PreventTheft` | `true` |
| `GriefPrevention.Claims.PreventButtonsSwitches` | `true` |
| `GriefPrevention.Claims.LockWoodenDoors` | `false` |
| `GriefPrevention.Claims.LockTrapDoors` | `false` |
| `GriefPrevention.Claims.LockFenceGates` | `true` |
| `GriefPrevention.Claims.ProtectCreatures` | `true` |
| `GriefPrevention.Claims.ProtectHorses` | `true` |
| `GriefPrevention.Claims.ProtectDonkeys` | `true` |
| `GriefPrevention.Claims.ProtectLlamas` | `true` |
| `GriefPrevention.Claims.VillagerTradingRequiresPermission` | `true` |
| `GriefPrevention.Claims.EnderPearlsRequireAccessTrust` | `true` |
| `GriefPrevention.Claims.RaidTriggersRequireBuildTrust` | `true` |
| `GriefPrevention.Claims.PreventGlobalMonsterEggs` | `true` |
| `GriefPrevention.PvP.RulesEnabledInWorld.world` | `true` |
| `GriefPrevention.PvP.PunishLogout` | `false` |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.PlayerOwnedClaims` | `true` |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeClaims` | `true` |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeSubdivisions` | `true` |
| `GriefPrevention.BlockLandClaimExplosions` | `true` |
| `GriefPrevention.BlockSurfaceCreeperExplosions` | `true` |
| `GriefPrevention.BlockSurfaceOtherExplosions` | `true` |

Combat logout punishment is disabled, so leaving during PvP does not trigger
GriefPrevention's death penalty.

Everything else in the template is upstream defaults, not policy.

Directory layout and file ownership:

```text
plugins/GriefPreventionData/config.yml       applied source template; plugin-normalized at enable
plugins/GriefPreventionData/messages.yml     generated English messages; never shipped or localized
plugins/GriefPreventionData/PlayerData/      per-player claim blocks and state
plugins/GriefPreventionData/ClaimData/       claim records and _nextClaimID
plugins/GriefPreventionData/_schemaVersion   plugin schema marker
plugins/GriefPreventionData/softMute.txt     plugin-managed mute list
plugins/GriefPreventionData/bannedWords.txt  plugin-managed word list
```

Only `config.yml` is source configuration. The other paths are generated
instance state even when their extension is `.yml`: never copy them into the
profile `config/` bundle and never list them in `config.lock.json`. The renderer
refuses a manifest that labels them source (the rule is path-specific, so
`plugins/GrimAC/messages.yml` remains a legitimate shipped template). State
matching also rejects case variants on every host: `claimdata` and `ClaimData`
can address the same directory on Windows. The
existing backup target captures `plugins/GriefPreventionData/` as instance
state; no backup filter change is needed.

### Install, apply and post-boot drift

Apply configuration to a stopped instance, then verify:

```sh
python -B scripts/install_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/trials
python -B scripts/apply_config.py --instance trials --dry-run
python -B scripts/apply_config.py --instance trials
python -B scripts/verify_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/trials
```

Measured post-boot drift in the original `world` smoke instance: GriefPrevention 16.18.7
rewrites `plugins/GriefPreventionData/config.yml` at enable, and the rewrite is
byte-identical to the applied template, so `--check` stays `UNCHANGED` for it.
Java rewrites the `#<date>` header comment on line 2 of `server.properties` at
every boot, so after a boot `--check` reports `UPDATE server.properties` for the
header comment only; property values are unchanged. CommandWhitelist
re-serializes `plugins/CommandWhitelist/config.yml` at enable (message scalars
lose their quotes, long lines wrap, two header comments are dropped, and the
`groups:` command values remain unchanged), so after a boot `--check` also
reports `UPDATE` for that file. The 2026-12-06 restored-world test confirmed
these rewrites with the namespaced entries: the new namespace comment was also
removed, while command labels were preserved. That Windows fixture additionally
reported `UPDATE config/paper-global.yml` for line-ending normalization with
identical text. GP's template remained `UNCHANGED`. A different selected save
can also change GP's generated world entries.
For any new drift, inspect the exact differences and confirm intended values
before deciding whether to reapply or update the reviewed template. Do not
assume every `UPDATE` is harmless normalization. Pre-boot rendering is the only
writer the bundle owns.

### Two-player smoke checklist

The [2026-12-06 runtime validation](GRIEFPREVENTION-VALIDATION.md) records an
isolated generated world, protocol clients, actual gameplay controls and a real
backup/restore. It lists the retained local evidence and exact coverage limits.

Run in a disposable declared instance with the reviewed local profile and a
prepared survival `world`. Use two fresh accounts, referred to as `A` and `B`
below; replace these placeholders with their actual player names. Both must
remain non-op with no inherited GP admin or CommandWhitelist bypass grants.
Keep an operator available separately for setup. Record results; this checklist
is not evidence that gameplay or restoration has already been verified.

After both accounts have joined, run in the disposable server console (no `/`):

```text
minecraft:deop A
minecraft:deop B
minecraft:gamemode survival A
minecraft:gamemode survival B
minecraft:give A minecraft:golden_shovel
minecraft:give B minecraft:golden_shovel
griefprevention:adjustbonusclaimblocks A 1000
griefprevention:adjustbonusclaimblocks B 1000
```

The bonus is test setup only; the baseline's initial budget stays 100. With
`MinimumArea: 100`, `/claim` requires a radius of at least 5, which creates an
11 x 11 claim costing 121 blocks. Bare `/claim` displays usage. Use `/claimslist`
to confirm enough remaining blocks. Choose empty ground well outside the
16-block vanilla spawn-protection radius, with no overlapping claims; confirm
both players can place/break a test block there before starting. Do not place a
chest until after creating the test claim, to avoid automatic chest claiming.

1. A holds the GOLDEN_SHOVEL and runs `/claim 5`. Expect a successful creation.
   Record the world and claim coordinates. Run `/claimslist` to see the claim,
   then `/trustlist` while inside it to inspect permissions. Place a chest and
   a disposable block inside the boundary.
2. B cannot break that block or open that chest. From inside the claim, A runs
   `/trust B`; B can now break/replace the block and open the chest. A runs
   `/untrust B`; both actions must be denied again. Check `/trustlist` after
   each change. Stay inside the claim when issuing trust commands so the test
   does not change permissions across all of A's claims.
3. At a separate empty site at least 30 blocks away, B holds the shovel and
   runs `/griefprevention:claim 5`. Expect creation, then verify with
   `/griefprevention:claimslist`. Inside B's claim, run
   `/griefprevention:trust A`, `/griefprevention:trustlist` and
   `/griefprevention:untrust A`. Run `/griefprevention:abandonclaim` and verify
   removal; recreate with `/claim 5` and remove with `/abandonclaim` to exercise
   both forms. `/trapped` and `/griefprevention:trapped` outside a claim should
   return GP's own response, not CommandWhitelist's unknown-command message.
4. More than 10 seconds after spawning, have both accounts select an empty
   hand and pick up a dropped item to end fresh-spawn PvP immunity. On unclaimed
   ground confirm an ordinary hit causes damage with `pvp=true`; wait more than
   15 seconds for combat to expire. Inside A's claim, repeat
   the hit and confirm no damage. This prevents spawn immunity or disabled PvP
   from making a broken claim protection test appear to pass.
5. Test explosions underground, with all target blocks below GP's effective
   sea level minus 7 (below Y=56 in the default normal world). Surface blocks
   are protected even without a claim, so a surface-only test is inconclusive.
   At a separate empty underground site, A holds the shovel and runs `/claim 5`
   at Y=40. Place disposable dirt blocks inside this additional claim and at
   an unclaimed control site at the same depth, at least 30 blocks away. Use
   dry spaces with the same block arrangement. First confirm B cannot break
   the claimed dirt but can break/replace the control dirt; this also checks
   claim coverage at that depth.
   From the disposable console, use `minecraft:summon minecraft:tnt X Y Z`
   immediately above each set of dirt blocks. Stand clear.
   Keep both test chunks loaded until their TNT has exploded. The unclaimed
   control must lose blocks while the claimed set stays intact. If both sets
   survive, the test has not demonstrated claim explosion protection. Keep
   claim explosions disabled and record both locations and results.
6. Both non-op accounts must be denied `/adminclaims` and
   `/griefprevention:adminclaims`. A separate operator can enter `/adminclaims`,
   create a throwaway admin claim with the shovel at a separate site, and
   delete that claim with `/deleteclaim`. Return to `/basicclaims` afterward.
7. A grants B trust again inside A's claim. Stop the instance gracefully;
   confirm nonempty `ClaimData/<id>.yml` and `PlayerData/<uuid>` records exist
   (16.18.7 player records have no `.yml` suffix), and record their hashes plus
   `ClaimData/_nextClaimID`. Apply the same profile twice while stopped and
   check it: configuration must be `UNCHANGED`, and these state bytes must
   retain their hashes. Restart, then confirm A's claim and B's chest access
   survived. Finally `/untrust B` must restore denial.
8. Stop and back up this populated instance with the selected-instance backup
   tools. Verify the resulting revision, check that its inventory contains the
   actual claim and player records, and restore into a separate disposable
   deployment using the matching profile/runtime. Compare restored state
   hashes before startup, then repeat the ownership and access checks. An
   empty `ClaimData/` or `PlayerData/` directory does not demonstrate recovery
   of real claims.

Record instance/profile revision, each expected/actual result, post-boot config
differences and the backup revision used. Mark unperformed two-player or restore
checks as pending; successful JAR enablement and unit tests do not replace them.

## CoreProtect logging blacklist

The `paper-26-2-b135` baseline vendors a CoreProtect `blacklist.txt` at
`config/plugins/CoreProtect/blacklist.txt`, derived from the community template
[CoreProtect-Blacklist](https://github.com/DereC4/CoreProtect-Blacklist)
(commit `74f0f65`, 2026-12-02, MIT license). Upstream is a `blacklist.txt`
template, not a plugin or fork; it is pinned to that commit instead of tracked
on `main`. The file is registered in `config.lock.json` as `source` with the
exact SHA-256 of its bytes, and
`tests/test_coreprotect_blacklist.py` guards the trim policy below.

The vendored copy trims upstream entries: the player-name entries (`DerexXD`,
`UT_Austin`) are removed — a player-name entry would hide that player's entire
audit trail; the `minecraft:iron_golem@*`, `minecraft:wandering_trader@*` and
`minecraft:trader_llama@*` filters are removed as grief-sensitive mobs; the
plain `#gravity`, `#hopper` and `#dispenser` entries are omitted because those
traces matter for movement/rollback and container investigation; `#guardian`,
`#cramming` and `#bonemeal` plus all remaining `minecraft:<entity|block>@#<cause>`
filters are kept. Only `;` starts a comment; a leading `#` is a live blacklist
entry and must never be used to write comments.

The blacklist suppresses only future writes; existing rows remain until an
explicit `/co purge` (a purge is a separate operator decision, not part of
applying this file). Renamed (custom-named) entities remain logged regardless
of the list. CoreProtect loads the file at enablement and on `/co reload` or
restart; no `config.yml` logging toggle changes with it.

To apply the change to an existing deployment-local profile, stop the instance,
take/verify the offline backup, then copy the reviewed file and its
`config.lock.json` entry from `baselines/paper-26-2-b135/` into
`profiles/<profile-id>/` — a Git pull never synchronizes existing local
profiles — and verify:

```sh
python -B scripts/apply_config.py --instance <id> --dry-run
python -B scripts/apply_config.py --instance <id>
python -B scripts/apply_config.py --instance <id> --check
```

At every CoreProtect upgrade or re-vendor, review the upstream list against the
trim policy again: refresh the vendored file and its provenance header, update
the `config.lock.json` SHA-256, re-run `tests/test_coreprotect_blacklist.py`,
and record the review. Upstream tracking and automatic refresh remain outside
this baseline's scope.

## Snapshots and restoration

Duplicacy 3.x snapshots are stored in the ordered catalog `backup.targets`
(local paths and/or remote storage URLs). The first target is primary; later
targets are bit-identical mirrors. Instances share the storage list and isolate
snapshots by snapshot ID equal to the catalog instance ID. Each instance keeps
its preference workspace under `<control_dir>/duplicacy/<instance_id>/`; no
`.duplicacy` files are written inside the instance data directory.

Removing a target is a catalog edit only: on the next snapshot attempt the
engine drops retired `mirror_<i>` entries from the instance preferences
workspace (keeping `default`, current mirrors and any non-managed entries) and
never deletes storage data. Duplicacy has no storage-removal command; delete a
retired storage directory manually only after confirming no catalog target or
preference entry references it. When a matching preference entry exists but
`duplicacy info <storage>` reports the storage is not initialized, the affected
target fails with an explicit error naming the storage, the preferences file
and the remediation — restore the storage or remove the stale preference entry
to re-initialize. The engine never auto re-initializes a matched storage: a
fresh primary would restart revision numbering against surviving mirrors, and
an encrypted storage would generate new keys.

Managed `.duplicacy/filters` exclude `.instance-control/`, `.tmp/`, `.duplicacy/`,
logs, crash reports, caches, `libraries/`, `versions/`, `paper-server.jar` and
top-level `plugins/*.jar`. Worlds, datapacks, plugin data, player JSON and server
configuration remain in scope. Before invoking Duplicacy, the engine enforces
the single-world invariant and refuses symlinks, junctions, hardlinked regular
files or special files in non-excluded source trees.

`duplicacy backup` creates a revision and `duplicacy prune -keep <rule>` applies
the GFS `retention` list. Primary failure fails the snapshot and aborts before
mirrors. Mirror failures warn unless `require_all` is true. Cold-start backups
honor `cold_start.enabled`/`min_interval_minutes` and degrade to a warning;
manual backups always create a fresh revision. A running instance holds its
leases, so manual backup exits `3` rather than falling back to a live copy.

Snapshots do not embed the implementation checkout, Python/Java, runtime JARs,
environment secrets or scene/frpc/HAProxy/TLS configuration. Referenced local
pack ZIPs are included; remote-only packs remain external. Historical full-copy
directories under `backups/` are not moved or pruned and are not Duplicacy
snapshots; verify or restore them with their matching historical tooling.

Snapshots may contain identity keys or credentials; restrict their files to the
current operator.

Restore is an explicit offline operation backed by Duplicacy 3.x and
`serverctl.py restore`. Every world lives in its own catalog v2 instance
(per-world per-instance): never merge two instances' saves into one directory,
and expect the tooling to refuse any data directory holding more than one
native save (dimension companions `<save>_nether` / `<save>_the_end` aside).

1. Stop the server, prove exit, preserve current state. A free lock or port
   alone does not prove exit; check the actual process and console.
   Restore holds the deployment lease and the canonical instance root lease for
   the entire transaction.
2. Verify the storage and pick the target read-only first:

   ```sh
   python -B scripts/verify_backup.py --instance <id> [--target N] [--revision R] [--chunks] --json
   python -B scripts/serverctl.py restore <id> --dry-run
   ```

   `--dry-run` resolves the latest revision (or `--revision R`), verifies the
   selected target with `verify_storage`, and prints the restore plan as JSON.
   It takes no lease and writes nothing. Exit codes: 0 planned, 1 verification
   or snapshot failure, 2 usage/unknown instance, 3 lease busy.
3. Extract into a scratch directory before touching the instance:

   ```sh
   python -B scripts/serverctl.py restore <id> --to <empty_dir> --chunks
   ```

   The target must be an empty (or absent) directory that does not overlap the
   instance data, control, settings or any backup target. The engine stages the
   snapshot through a disposable external `.duplicacy` workspace (zero
   `.duplicacy` bytes land in the target), validates the staged tree — no links
   or junctions, no hard-linked files, one readable native save whose
   `level.dat` decompresses as gzip, and the per-world per-instance invariant —
   and only then places the state in the target. The instance itself is
   untouched.
4. In-place restore (after a reviewed dry run/extraction):

   ```sh
   python -B scripts/serverctl.py restore <id> [--revision R] [--target N] [--chunks]
   ```

   Both leases are taken in the canonical order (deployment, then root); a busy
   lock exits 3. The engine re-validates the catalog and policy binding under
   the leases, restores `-hash -overwrite -delete` into a same-volume staging
   directory next to the instance, runs the same four staging validations, then
   swaps state: `.instance-control/`, `.tmp/`, `logs/`, `crash-reports/`,
   `cache/`, `libraries/`, `versions/`, `paper-server.jar` and top-level
   `plugins/*.jar` stay in place untouched; everything else moves to a
   same-volume stash directory (`.restore-stash-<instance>-<ts>-<pid>`) before
   the staged state moves in. A swap failure rolls the moved state back and
   names the stash path; a successful swap keeps the stash for operator review
   and reports it in the JSON result. No `.duplicacy` workspace is ever created
   inside the instance directory.
5. After an in-place restore, re-verify the normal contract before reopening
   service: `python -B scripts/verify_runtime.py` (or the startup preflight),
   `python -B scripts/apply_config.py --instance <id> --check`, and
   `python -B scripts/serverctl.py run <id> --check`. Compare the reported
   stash against the pre-restore state, then take a fresh snapshot.

A newer engine belongs in a separate prepared copy; an older engine must not
open the upgraded copy as a rollback.

## Failure recovery

| Observed failure | Operator action |
| --- | --- |
| `--check` or preflight fails | Correct the reported catalog/profile/runtime/save/settings/target; no JVM was started. |
| Lease busy (exit 3) | Another process owns the deployment or instance. Prove exit before retrying; never delete lock files. |
| Manual backup fails | Keep the instance stopped; fix the primary/mirror failure and take a verified revision before reopening service. |
| Backup reports storage is not initialized | A matching preference points at a storage without config (wiped directory, unmounted volume). Restore the storage, or remove the stale preference entry so the next snapshot re-initializes; never re-init an existing encrypted storage. |
| Cold-start backup fails | Paper still launches; the warning identifies primary versus optional mirror. Investigate before relying on that revision. |
| Restore fails or rolls back | The instance remains at its previous state (or reports the stash path); fix the failure and retry the reviewed plan. |
| Ambiguous process exit | Inspect the actual process and console; a free port or PID file alone proves nothing. |

On Linux the Java process inherits the deployment and instance leases until
kernel process exit. On Windows the launcher holds both leases for the duration
of the foreground `subprocess.run` and releases them in `finally`. A free TCP
port or stale PID file cannot prove ownership or exit. Do not delete locks or
control state to force a second start.

## Future Velocity migration

Velocity adds performance cost and is deferred because there is no current need.
This release adds no proxy JVM, lobby or standalone Geyser process. A future
approved migration can retain instance IDs, directories, Duplicacy snapshot IDs
and lifecycle commands while moving the entry to Velocity and Geyser-Velocity.
It must change both ends of forwarding together and repeat authentication,
UUID, Floodgate keys/linking, permissions, Java/Bedrock, real-IP and pack checks.
Current Paper uses `online-mode=false` and Geyser uses `auth-type: online`;
installed Floodgate does not establish active Floodgate authentication.
