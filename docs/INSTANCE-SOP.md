# Isolated Paper instances

The lifecycle controller runs one Paper game-server JVM per deployment. Each
instance owns its complete saves, player files, plugin databases, configuration
and runtime artifacts. Geyser-Spigot runs inside the selected Paper JVM. A switch
disconnects players; they reconnect through the same public Java/Bedrock entry
after the next instance becomes ready.

Prepare and adopt the instance, run normal preflight, then start through the usual
launcher. Startup checks configuration, installed runtime, Java, prepared saves,
process ownership and ports; RUNNING requires actual Paper/Geyser readiness.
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
use the interpreter you invoke. Wrappers, nested scenes, tmux panes and detached
owners preserve the selected environment. `status`/`stop` need Python but no YAML;
runtime operations require the pinned YAML reader. Genuine serverless scene
operations remain independent of Python. If a live owner needs stopping and Python
is unavailable, scene teardown refuses before removing its sidecars.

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
var/instance-control/                   private owner state and local IPC credentials
.tmp/startup/<instance>/                disposable native properties projection
```

Every instance requires a complete `profiles/<profile>/` bundle with an on-disk
`profile.json` (the historical `legacy` / `profile: "."` root adapter is
retired). No 26.3 or 1.21.x profile, unverified build, compatibility claim or
automatic data conversion is supplied.

## Prepare and adopt a catalog

1. Stop the old server using its actual console or supported scene teardown.
   Confirm process exit and make a verified offline backup before adoption.
   The controller does not adopt or kill externally launched Java processes.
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
   catalog declaration before writes, so installation can precede adoption.
   Undeclared roots refuse. Registered raw-path writers must
   match their selected bundle/settings and acquire the same offline root lease.
   Raw apply/check/dry-run requires explicit selected `--settings`; `--instance`
   instead derives it and refuses explicit raw path flags. A path inside an
   instance cannot act as a separate root. Previews create no files or leases;
   apply alone takes the existing offline lease. Installed semantics remain a
   startup check, never an implicit request to apply.
5. Prepare or copy the entire compatible native save offline into its instance.
   Catalog startup requires an existing regular `level.dat`, even when selection
   comes from `level-name`. Explicit `--world` always requires that marker.
   Copies diverge after play; switching back neither downgrades nor merges saves.
6. Bind the selected instance identity explicitly while offline:

   ```sh
   python -B scripts/serverctl.py adopt legacy
   python -B scripts/serverctl.py list
   ```

   `adopt` writes only the private identity binding. It does not move data or
   certify gameplay. It can convert this checkout's implicit legacy
   identity to the declared catalog UUID; another deployment's identity refuses.
7. Run `python -B scripts/serverctl.py --check run legacy` (substitute the actual
   instance), then use the normal launcher. Successful preflight reports its
   result and selected instance.

IDs are lowercase `[a-z0-9][a-z0-9_-]*` and exclude Windows device names. Paths
resolve from the deployment root, not caller cwd. Links/junctions, Windows path
aliases, nested data roots, shared settings and overlapping source/control/backup
paths refuse. Never remove identity or launch evidence to bypass a refusal.

## Migrate configuration and policy

Stop and take a verified offline backup with the previous release before
replacing code. Save the previous code/configuration references. New commands,
including status/stop, refuse missing/v1 catalogs; do not upgrade under a live
owner. Never automatically overwrite host files with examples.

For a no-catalog source, declare the exact root adapter with existing server/
and settings paths, stable UUID, Java executable and entry. For catalog v1,
preserve UUID/control directory/instance IDs/data paths. Reconcile all previous
per-instance targets and effective environment into one deliberate policy:

```json
{
  "backup": {
    "targets": ["backups"],
    "keep": 5,
    "require_all": false,
    "cold_start": {"enabled": true, "min_interval_minutes": 60}
  }
}
```

All fields are required. Targets are repository-relative or absolute literal
bases, first primary, others mirrors. Every instance derives its own namespace.
Keep is >=1, interval >=0, flags actual booleans. Remove backup from instance
settings and unset KEEP, BACKUP_REQUIRE_ALL, BACKUP_MIN_INTERVAL, ASP_SKIP_BACKUP,
ALLOW_ONLINE, SETTINGS_DIR, BACKUP_ROOT and BACKUP_TARGETS. Nonempty values,
including `0`, refuse mutations rather than override the catalog.

List shows declared policy/bases; status identifies the running owner's policy.
Policy is frozen for that owner's lifetime: stop/prove exit, edit, start a new
owner. Safe edits never redirect an already captured outgoing snapshot; layout/
protected-path changes refuse writes. Changed policy prevents new switch/manual
operations until restart. V2 status/stop ignores malformed backup/settings and
backup-media errors as long as catalog JSON/control fields remain intact.
Arbitrary JSON/control corruption requires existing console/process recovery.

Existing native saves are not moved. Old flat snapshots remain at their old
base/timestamps; managed histories retain namespaces and OWNER identity. New
core creates layout6 only. No automatic format conversion, historical cleanup,
restore or save upgrade/downgrade occurs. Existing layout5 backups remain intact
and can be verified with `legacy_backup.py`. No settings or native configuration
change is needed solely to remove admission from this release.

Rollback requires stop and coordinated code/configuration restore. After an
implicit root has been adopted, do not delete/restore markers or control trees
to force implicit operation. The prior release can use an explicit v1 root
adapter with the adopted identity and its admission requirements; any other
identity rollback needs separate offline review. Older code cannot read newer backup formats; leave the archives intact and
retain the matching verifier. Flat/layout2/layout3/layout4/layout5 are verified
by the standalone historical tool, without rewriting their contents.

## Migrate entry inputs

The catalog entry now generates Paper's server port, Geyser's signalling and
explicit media ports, and its advertised-address singleton. These correspond to
reserved `PAPER_SERVER_PORT`, `GEYSER_SIGNAL_PORT`, `GEYSER_MEDIA_PORT` and
`GEYSER_ADVERTISE_ADDRESS`. Duplicate settings/CLI/render-environment inputs
refuse even when equal, empty or unused. Listener binds and forwarding/trust
options remain profile-owned; an incompatible bind refuses before application.

1. Stop the owner and take/verify any required backup using the prior matching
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
   Stop/status remain usable with retired settings; they do not render.
4. Review external scene target arguments and media relay/public routing
   separately. No frpc/HAProxy/DNS/TLS configuration is generated by apply.
   Run normal preflight and verify native/network behavior after starting.

An entry-only change still requires stopped explicit apply and native/network
checks appropriate to its new coordinates, even if no lock digest changes.
Rollback restores compatible code, profile/locks, settings and native files; putting a retired settings key back under new code refuses.
This migration does not rewrite backup history: the standalone legacy verifier
checks old valid layout3 settings as captured evidence, without the new
current-settings decoder.

Generic file comparison requires explicit `--artifact --check` or
`--artifact --dry-run`. It accepts only bundles without reserved entry inputs,
never writes or makes a deployment claim, and does not depend on a
catalog. It cannot apply or silently replace failed selected validation.

## Start, inspect, switch and stop

```sh
python -B scripts/serverctl.py list
python -B scripts/serverctl.py status
python -B scripts/serverctl.py run legacy
python -B scripts/serverctl.py start legacy
python -B scripts/serverctl.py switch trials --world Adventure_A
python -B scripts/serverctl.py stop
python -B scripts/serverctl.py backup legacy
```

Choose either foreground `run` or background `start`. `run` owns a serialized
console, remains alive across successful switches and recovered failures, and
propagates the final child's exit status. Console `stop`, Ctrl+C and normal close
request graceful shutdown. Commands are refused during transitions so queued
input cannot reach a different instance. Background mode records owner output at
`<control_dir>/owner.log` and exposes lifecycle commands only.

The familiar launchers delegate to `run`:

```sh
scripts/start.sh --instance legacy --world Adventure_A
scripts\start.cmd --instance legacy --world Adventure_A -pause
```

Omitting the instance selects the catalog default; omitting the world selects
that instance's native `level-name` from prepared properties and a complete
existing save. Missing/v1/invalid catalogs refuse with migration guidance.
Automatic switch requires explicit instance identity and successful automatic preflight.

Before interrupting A, switching reserves both A and B and checks B's installed
runtime, Java, existing save, settings, entry semantics, listener ownership and
both instances' snapshot paths. It announces interruption, issues `save-all flush` and `stop`,
confirms actual exit, creates a fresh offline snapshot of A, then starts B.
Readiness requires fresh Paper/Geyser output plus live owned listeners and a
Minecraft status response with the required PROXY header. These checks do not test the external network route from each player.

Exit codes are `0` success, `1` runtime failure (including successful recovery
from a failed switch), `2` invalid or unsafe preflight, and `3` busy. Foreground
run additionally preserves final-child exit status after startup. If a command
connection is lost, inspect status before retrying.

## Entry processes and packs

Both scenes accept `--instance ID` and `--world NAME`; preflight runs before any
sidecar. The shared scene requires catalog Java/signalling targets to match its
arguments and requires `--proxy-protocol`. Catalog mode uses generated HAProxy
configuration; arbitrary custom HAProxy semantics are not validated by this
release. Keep these existing listener roles:

| Role | Existing local endpoint |
| --- | --- |
| Selected Paper target | `127.0.0.1:25565` |
| Geyser signalling/media | `127.0.0.1:19132`, TCP/UDP |
| Shared mux | `127.0.0.1:25566` |
| TLS internal stage | `127.0.0.1:25567` |
| LAN Java entry | `0.0.0.0:25564` |
| Pack HTTP | `127.0.0.1:8000` |

Switching does not down/up/reload frp, HAProxy, TLS or pack HTTP. Scene `down`
requests authenticated lifecycle stop and waits for the owner pane to finish
before teardown. If shutdown fails, the session, mux and entry state remain.
Serverless scenes and deferred server composition remain supported.

### Shared public resource packs

The Minecraft deployment owns `public/packs/`, ignored by Git and separate from
instance/private/control data. Its URL prefix is fixed `/packs/`. Publish complete
ZIPs while the lifecycle owner is stopped; the publisher copies without overwriting
a different file at an existing name:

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
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.PlayerOwnedClaims` | `true` |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeClaims` | `true` |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeSubdivisions` | `true` |
| `GriefPrevention.BlockLandClaimExplosions` | `true` |
| `GriefPrevention.BlockSurfaceCreeperExplosions` | `true` |
| `GriefPrevention.BlockSurfaceOtherExplosions` | `true` |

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

## Snapshots and restoration

Current layout6 snapshots live under `<backup-base>/<instance>/<UTC-timestamp>/`.
`OWNER.json` and the namespace lease bind retention to deployment UUID and
instance ID. An occupied unmarked namespace, another deployment's namespace or
unsafe path refuses. Adoption creates a new `legacy/` namespace; historical flat
snapshots are neither moved nor pruned automatically.

```text
snapshot.json                         layout_version: 6
data/<runtime-relative native state>
provenance/profile.json
provenance/runtime.lock.json
provenance/config.lock.json
provenance/config/<locked templates>
provenance/settings.json              exact unresolved settings
provenance/catalog.json               selected resolved mapping
provenance/deployment.json            exact complete catalog
provenance/packs.json                 complete selected-instance pack inventory
assets/packs/<sha256>.zip             deduplicated referenced local ZIPs
provenance/tooling.json               external tools/dependencies identity
provenance/recovery.json              schema3 scope/bindings/input requirements
manifest.sha256
COMPLETE                             empty, published last
```

All native saves and non-regenerable player/plugin/identity state enter `data/`.
Runtime JARs and known caches remain reinstallable exclusions. Generation
provenance contains the captured sources used at launch; later source edits do
not silently replace it. A manual backup without a captured generation is
labelled `offline-observed`, checks installed locks and records current sources.
All provenance files are hashed in both source metadata and the payload manifest.
Verification checks their semantic relations as well as file hashes.

The complete catalog preserves other declarations, default, control directory,
timeouts and shared policy. Only the selected instance's data/profile/settings
are backed up. Retired admission files and their referenced reports are not
read or included in new provenance.
Local profiles do not need public Git tracking for capture.

The archive does not embed the implementation checkout, Python, Java, runtime
JARs, environment secrets or scene/frpc/HAProxy/TLS configuration. Local ZIPs
explicitly referenced by asset are included; remote-only references remain external.
`tooling.json` inventories exactly operational `.py`, `.sh` and `.cmd` files under
`scripts/`, plus `requirements.txt`, with a digest for each and exact dependency
text. A Git revision is a locator only: `git_match: matched` proves the observed
tree matched that commit at capture; `modified` or `unavailable` requires an
independently retained matching source copy. Extra operational files also change
the identity. Stop owners before updating sources; fresh operations refuse
observed tooling drift while stop/status and frozen outgoing snapshots remain
available. The archive itself cannot prove remote Git/source availability.

`recovery.json` identifies literal and environment input requirements by name,
without reading process values or storing their hashes. Existing exact settings
and rendered native data may already contain secrets and remain private. A default
does not prove that no environment/CLI override was used. Explicit `env:NAME`
references remain required even when a later CLI override masked them. Restoring
native bytes and rerendering from declared inputs are separate operations.
Catalog-generated entry and policy-managed PACK_URL do not appear as ambient
inputs. Pack coverage includes the default and every named world in the selected
instance policy. Referenced local bytes are streamed into assets/packs; unreferenced
public files and other instances' packs are excluded. Remote-only and native-fallback
URLs remain external requirements. The latter retain canonical URL/hash strings,
including an omitted hash; backup does not infer local ownership from a URL.

A safely stopped instance can produce a current snapshot with valid selected
sources, matching installed runtime and required local pack bytes. Source drift
and unsafe required files refuse; this is not damaged-source salvage.
When an incoming source update removes a formerly tracked profile, first save
and verify that bundle outside the repository under deployment/root leases,
then restore its exact bytes to the ignored path before releasing the leases.
See [profiles/README.md](../profiles/README.md#recovery-and-previously-tracked-profiles).

The first target is primary; mirrors are independently attempted. Optional
failures warn; catalog require_all=true makes every copy required. Keep applies
only to verified complete layout6 snapshots in that owned namespace, after a
successful new copy. Flat/layout2/layout3/layout4/layout5 and unknown history is never counted/pruned and can make
total directories exceed keep. It does not satisfy cold freshness. Removing a
destination from policy never cleans it.

Cold backups use catalog enabled/interval and retain copy-failure warning-and-
continue; invalid policy/unsafe paths still fail preflight. Switch/manual always
use interval zero. Selected instance must be offline. A stopped B may be backed
up through A's live owner; every CLI/wrapper/raw root shares authenticated owner
dispatch. Truly offline copy holds deployment then root leases throughout copy/
retention. Failed or uncertain live IPC never falls back to a direct copy.
Snapshots restrict their files to the current operator because native state and
rendered configuration may contain identity keys or credentials.

There is no automatic restore command. Restore is an explicit offline operation:

1. Stop the owner/child, prove exit, preserve current state, and hold deployment
   then canonical instance root leases throughout restoration. A free lock or port
   alone does not prove exit; check durable launch evidence and actual processes.
2. Run `python -B scripts/verify_backup.py /path/to/snapshot --json`. Exit 0 means
   archive integrity and contract checks passed; exit 1 means refusal, exit 2 usage.
   Review the selected deployment/instance identity, scope and external requirements.
   This read-only command does not mount recorded disks, resolve secrets, restore,
   acquire locks, or establish readiness. Optional expected-identity assertions are
   available through `instance_backup.verify_snapshot(Path(...), deployment_id=...,
   instance_id=...)`. Preserve the snapshot and its directory timestamp unchanged.
3. Obtain external tools matching `tooling.json` and verify the exact operational
   membership and every digest before invoking that tree. With the trusted verifier
   checkout's `scripts/` on `sys.path`, the following read-only comparison includes
   extra-file rejection; it does not import code from the external candidate:

   ```python
   import json
   from pathlib import Path
   from tooling_provenance import validate_tooling, validate_tooling_current

   recorded = validate_tooling(json.loads(Path("/private/snapshot/provenance/tooling.json").read_bytes()))
   validate_tooling_current(Path("/private/recovered-tools"), recorded)
   ```

   Supply a compatible Python and the recorded dependency requirements, the profile's
   required Java major, and exact runtime artifacts from `runtime.lock.json`. Restore
   required environment secrets through the operator's existing secret source.
   Independently recover remote-only packs and external entry services as required.
   Configure the chosen Python environment before invoking recovered wrappers.
4. Keep `provenance/deployment.json` untouched as historical evidence. For a same-root
   recovery, review every declaration and backup destination before restoring a
   working catalog. When other declared instances' sources are unavailable, derive
   a separate selected-only catalog: retain UUID, selected ID, entry, backup policy
   and timeouts; set `default_instance` to the selected ID and remove other entries.
   Review its data/profile/settings/control paths and backup disks for the destination.
   The normal loader otherwise requires all declared profiles/settings. A derived
   catalog does not alter the archive or provide coverage for removed instances.
5. Restore selected descriptor/locks/templates/settings from exact provenance
   bytes. Use recorded recovery bindings to understand original locations, never
   as automatic write destinations. The root adapter uses a synthesized descriptor;
   ordinary profiles use their local profile.json. Protect restored private files.
6. Restore only `data/` into the intended stopped instance. A surviving same-root
   identity marker remains authoritative. Lost/relocated roots need explicit offline
   `serverctl.py adopt ID` and identity/path review; an existing mismatched marker
   refuses and must not be deleted to force adoption. Never restore old PID/IPC/lease
   state, automatically rebind identity, or run two copies of one deployment identity.
7. Restore local packs from assets/packs using packs.json filename/hash mappings
   into public/packs. A same-name different-content destination is a conflict, never
   an overwrite. Preserve the snapshot and independently recover external slots.
8. Validate the restored profile and pinned runtime, then run selected
   `apply_config.py --instance ID --check`. If rerendering would differ, compare
   against archived native bytes and supply missing inputs before any explicit
   apply. Run normal startup preflight before reopening service.

Old flat/layout2/layout3/layout4/layout5 snapshots are checked separately:

```sh
python -B scripts/legacy_backup.py /path/to/old/snapshot --json
```

For layout2/layout3/layout4/layout5, optional --deployment-id and --instance-id assert expected identity.
Flat history has no deployment identity or retention provenance. The script is
read-only, uses only standard-library modules and never creates locks, copies,
prunes or restores files. It rejects corruption/incomplete or unsafe trees and
unsupported formats, including current layout6. Core never calls it. Layout5 retains its frozen observation/report/local-pack
semantics; those records are historical archive contents, not live prerequisites.
Layout4 retains its frozen source/admission2/report/catalog/tooling/recovery semantics;
its packs were external and new asset syntax does not change that. Layout3
checks the historical policy, timestamp and empty COMPLETE, while old settings
and admission remain hashed captured bytes; it cannot establish the new recovery
contract. Its missing full catalog/report bytes and tooling must be recovered
separately. Flat history follows its historical MANIFEST.txt/data layout; inspect
format before manual restore. All restored servers require catalog2 and current
automated preflight before running.
No history is converted or assigned new freshness credit.

A newer engine belongs in a separate prepared copy; an older engine must not
open the upgraded copy as a rollback.

## Failure recovery

| Observed failure | Operator action |
| --- | --- |
| Target preflight fails | A keeps running; correct B's source/runtime/settings and retry. |
| Stop timeout or ambiguous identity | Inspect the actual process/console; no automatic forced kill or new launch. |
| `BACKUP_FAILED` | Deployment stays stopped; fix preservation failure and take a verified backup before explicit restart. |
| Target fails, original recovers | Caller receives exit 1 and `SWITCH_FAILED_RECOVERED`; inspect B's logs. |
| Recovery fails or source drifts | Explicit operator recovery; no restart loop or file rollback. |
| `RECOVERY_REQUIRED` after owner loss | Prove game exit using OS process evidence and its actual console before explicit start. |

Linux children inherit deployment and instance lifetime leases. Windows atomic
Job association kills the contained child when the owner is forcibly lost;
unsaved state can be lost in that crash-containment case. Normal stop timeouts
do not trigger forced killing. PID files or a free TCP port alone cannot prove
ownership or exit. Do not delete locks/state to force a second start.

## Future Velocity migration

Velocity adds performance cost and is deferred because there is no current need.
This release adds no proxy JVM, lobby or standalone Geyser process. A future
approved migration can retain instance IDs, directories, snapshot namespaces
and lifecycle commands while moving the entry to Velocity and Geyser-Velocity.
It must change both ends of forwarding together and repeat authentication,
UUID, Floodgate keys/linking, permissions, Java/Bedrock, real-IP and pack checks.
Current Paper uses `online-mode=false` and Geyser uses `auth-type: online`;
installed Floodgate does not establish active Floodgate authentication.
