# Single-world Paper startup

For lifecycle ownership, required catalog v2, deployment backup policy,
layout6 snapshots and migration, see [INSTANCE-SOP.md](INSTANCE-SOP.md). This
page covers native save preparation and resource packs within that model.
Every server requires catalog v2 and automatic startup checks.
Prepare or select the persistent Python environment once using
[environment setup](INSTANCE-SOP.md#requirements-and-files); wrappers need no
activation. Direct `python` commands below mean that selected interpreter.

This branch runs one Paper 26.2 build 135 process with one selected primary
native save. Stop the process, select a save, then start again. Its normal
Nether and End dimensions remain part of that game's world family.

Runtime/configuration examples below use the example catalog's instance `main`,
data directory `instances/main` and local profile `profiles/paper-26-2-b135`.
Substitute your actual catalog mapping. Older save-import examples mentioning
`server/` describe that deployment's data directory, not an implicit root adapter.
For plugin development, start with the
[Plugin Integration spec](../.trellis/spec/backend/plugin-integration.md).

## Update a stopped deployment

1. Stop the scene with `scripts/scenes/frpc-shared-tcp.sh down` (or `frpc.sh
   down` for the plain scene). For direct startup, enter `stop` in the console.
   Wait for Java to exit, then back up the selected instance using the
   [current backup procedure](INSTANCE-SOP.md#snapshots-and-restoration).
   Verify that backup before updating. During no-catalog/v1 migration, perform
   stop/backup with the previous release first.
2. Fetch the published main branch and update it without replacing local work:

   ```sh
   git fetch origin
   git switch main
   git pull --ff-only origin main
   ```

3. Explicitly review/provision the complete local profile from the updated
   baseline; Git does not synchronize `profiles/`. Review the stopped runtime:

   ```sh
   python -B scripts/verify_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/main
   ```

   Git updates do not remove ignored JARs. Move any old ASP, Multiverse-Core,
   Multiverse-Inventories, PackManagerPro, WorldLifecycle or statistics-sidebar
   JARs out of the selected instance's `plugins/` into an operator-owned
   quarantine outside the runtime. Review every other unmanaged JAR too. Preserve plugin data for
   rollback; these scripts perform no plugin migration or removal.
4. Install the pinned runtime and review/apply configuration as described below.
   Keep existing host settings; create an example copy only when no host file
   exists. Prepare the selected complete native save and start one scene or
   one direct launcher. Check the console and client behavior before admitting
   players. The repository's fixture tests do not establish gameplay safety.

For rollback, stop all processes and restore the previous complete runtime,
configuration, saves, plugin state and host settings from operator-owned
copies. Git alone cannot restore ignored binaries or data. Never overwrite a
newer save with an older snapshot without first preserving the newer state.

## Stop, select, start

1. Enter `stop` in the running server console and wait for Java to exit.
2. Choose an existing complete save directly under `server/`, for example
   `server/Adventure_A/level.dat` or `server/Puzzle-2/level.dat`.
3. Run one of these commands from the repository:

   ```sh
   scripts/start.sh --world Adventure_A
   ```

   ```bat
   scripts\start.cmd --world Adventure_A
   scripts\start.cmd --world Puzzle-2 -pause
   ```

Without `--world`, startup selects the declared instance's prepared
server.properties level-name. Both implicit and explicit save selection require
an existing native save: a missing `level.dat` refuses
startup before backup or Java. A name must contain only ASCII letters,
digits, underscores and hyphens. Paths, spaces, extra arguments and repeated
`--world` flags are refused. The explicit save directory and its `level.dat`
must not be links or junctions. `-pause` is Windows-only and may appear before
or after the world option.

The scripts pass Paper's native `--world NAME` argument. Paper itself saves
resolved properties, including this selected `level-name`, into its active
properties file. With the optional pack policy below, that file is disposable
and the canonical `server/server.properties` is unchanged. Without a policy,
Paper uses and may update the canonical file. Repeat `--world` on each start
to make the intended selection explicit. Switching requires a graceful stop.
Do not start a second process against this directory.

The root profile requires Java 25 exactly. Each catalog instance declares its
Java executable; reviewed profile JVM arguments supply heap/GC settings. Shell
JAVA/default paths do not override instance selection.

## Prepare a complete native save

Prepare the save separately while the server is stopped. Keep an untouched
source copy and put the complete compatible native save tree under its chosen
name. Preserve its `level.dat`, region/entity/POI files, `data/`, dimensions,
datapacks and player files. Minecraft versions differ in their storage layout;
copy the entire tree instead of selecting individual files. Preserve any
associated native dimension directories if the source uses sibling worlds.

The launcher's `level.dat` check prevents a misspelling from creating an empty
world. It does not validate NBT, upgrade old formats or prove that the save is
complete. A lone Multiverse dimension folder, a cropped dimension artifact,
or a Slime-format world is not automatically a complete primary save. Prepare
and validate a complete native save in a separate disposable server first.
This branch supplies no import or migration command.

### Restart Trials from the original download

The inspected `trials-of-the-past-52637.rar` from
[Trials of the Past](https://www.minecraftmaps.com/52637-trials-of-the-past)
already contains a complete native 26.2 save. Its SHA-256 is
`2b7710df040aaa37666b6d284bc24122f897317dbcdebb9bd213f62409f7f91c`.
Use that whole save, not the old
`world/dimensions/minecraft/trials` directory. Keep `world/` intact.

Upload the original RAR to `.tmp/` on the stopped host. These commands assume
7-Zip's `7z` command is installed; both the staging path and destination must
be absent. Run from the repository root:

```sh
(
  set -eu
  printf '%s  %s\n' \
    2b7710df040aaa37666b6d284bc24122f897317dbcdebb9bd213f62409f7f91c \
    .tmp/trials-of-the-past-52637.rar | sha256sum -c -
  test ! -e .tmp/trials-fresh
  test ! -L .tmp/trials-fresh
  test ! -e server/trials
  test ! -L server/trials
  7z x .tmp/trials-of-the-past-52637.rar -o.tmp/trials-fresh
  test -f '.tmp/trials-fresh/Trials of the past/level.dat'
  mv -nT -- '.tmp/trials-fresh/Trials of the past' server/trials
  test ! -e '.tmp/trials-fresh/Trials of the past'
)
```

This preserves root metadata, scoreboard/objectives, map data, and all dimensions.
No generated metadata, region trimming or staged 1.12 conversion is needed for
this particular archive. Another download revision must be inspected separately.

A disposable full copy reached `Done` on pinned Paper 26.2-135 and saved cleanly
on stop. Its six original scoreboard objectives and `keep_inventory=true`
remained. This is startup validation, not a complete gameplay test. Three old
Nether chunks `(1,-8)`, `(1,-9)`, `(0,-11)` logged missing tick-priority field
`p`; their nine old pending block updates were discarded on conversion, while
their terrain remained. The archive is preserved unchanged; do not describe
this conversion as lossless or delete those chunks to suppress the message.
The current template's default game mode/difficulty differ from the map's
adventure/peaceful metadata. Its entry command blocks include adventure-mode
setup; verify the fresh-player introduction before opening play to everyone.

Native player state, statistics, advancements, scoreboard/objectives/teams
and dimension data belong to the selected save. Server configuration,
whitelist/ban/operator lists and plugin configuration/databases are shared.
Plugins can impose their own state rules; selecting a save does not provide
per-map plugin-data isolation. There is no hot switching or Multiverse,
Multiverse-Inventories, WorldLifecycle or statistics-board integration here.

## Runtime installation

The selected local profile's `runtime.lock.json` pins Paper and the independent
plugins. The public reference lives in `baselines/paper-26-2-b135/`; explicitly
provision its complete four-piece bundle into the local profile before use.
Installation requires the exact catalog-declared offline data directory and
matching local lock. The installer downloads those exact URLs, checks SHA-256
and installs Paper as `instances/main/paper-server.jar` in this example:

```text
Paper 26.2 build 135
SHA-256: ef3dbc68b013deafdbbee3bebf1ba351671ebcda94a8f136809b7532d5ba2fe1
```

```sh
python -B scripts/install_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/main --dry-run
python -B scripts/install_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/main
python -B scripts/verify_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/main
```

The installer reports `OK`, `INSTALL`, `DRIFT`, `MANUAL` or `FAIL`. Existing
matching artifacts are unchanged; differing artifacts require an explicit
`--replace` after review. `--only paper` selects one declared artifact. A
missing pinned download fails; it never substitutes a latest build or changes
the lock hash. Installer exit `1` includes planned downloads in a dry run.

Verifier exit `0` means the declared inventory matches, `1` means missing/modified/
unmanaged artifacts and `2` means invalid metadata or an incomplete check.
The verifier is read-only. The historical default-world datapack remains
locked under `world/datapacks`; another selected save owns its own datapacks.
The verifier only inventories the explicitly listed datapack directories.

## Apply configuration and host settings

The selected local profile's `config/` and `config.lock.json` hold reviewed
templates. Application replaces only declared configuration files; native save trees, player files, databases,
plugin instance state and host settings are protected. Review host-specific
configuration changes before applying: source configuration is deliberately
replaced, so manual edits to those files must be reconciled first.

First create/review a v2 catalog declaring the selected instance as described in
the instance SOP. Then create its selected settings file only when absent:

```sh
[ -f settings/main.json ] || cp settings/minecraft-server.example.json settings/main.json
```

On Windows, use `if not exist settings\main.json copy
settings\minecraft-server.example.json settings\main.json`.
Edit catalog `entry` for the advertised address and local target ports; remove
reserved entry names from instance `values` and the rendering environment.
Configure optional global or save-specific packs in `resource_packs`, as below.
Supply `MANAGEMENT_SERVER_SECRET` through the host environment; the example
contains `env:MANAGEMENT_SERVER_SECRET`, not a credential. Keep any existing
host JSON instead of replacing it with the example during an update.

```sh
python -B scripts/apply_config.py --instance main --dry-run
python -B scripts/apply_config.py --instance main
python -B scripts/apply_config.py --instance main --check
```

For ordinary inputs, `--set NAME=VALUE` overrides `values`, then settings override environment,
then declared defaults apply. When `resource_packs` exists, it owns pack selection:
the renderer clears the canonical native pack and refuses a conflicting nonempty
`--set PACK_URL`. Required values missing from every source fail
before native replacement. `--dry-run` previews `CREATE`, `UPDATE` and `UNCHANGED`;
`--check` exits `1` for differences and writes nothing. Invalid input exits `2`.
Publication failures may leave a partially updated bundle; explicitly reapply
and check after correction. Before the entry-generation upgrade, stop/back up
with the prior valid sources; see the instance SOP migration procedure.
Host JSON is ignored by git and backed up with the server. Selected application
derives its settings path; raw application requires explicit matching --settings.
Startup reads the file selected by the catalog for its
optional pack policy without resolving unrelated env credentials. Restore
the file only to its originating host.

The default template uses `level-name=world`; applying it sets that default.
Always pass `--world NAME` for a named existing save when that is your intended
selection. There is no settings or environment world registry.

## Native resource packs and production scenes

For instance settings without `resource_packs`, `PACK_URL` renders Paper's native `resource-pack` property
for the active process. Choose `"PACK_URL": ""` explicitly to offer no pack, or set a public
`https://<entry-host>:<port>/packs/<file>.zip` URL. The key remains required;
`--set PACK_URL=` explicitly clears it for one apply. Plain HTTP is allowed
only for loopback testing (`127.0.0.1`, `localhost`, `[::1]`). The template uses
`require-resource-pack=false`; SHA-1, ID and prompt remain empty. For cached
downloads and automatic selection by startup save, use the policy below.
Java packs are not automatically converted into Bedrock resource packs.

### Global or save-specific pack policy

Add `resource_packs` alongside `values` in your existing
catalog-selected settings file (for example `settings/main.json`).
Both launchers select it through the catalog; explicit application uses
`apply_config.py --instance main`. Keep ordinary values and credential references.
The single host file stays ignored by Git and enters host-settings backups.
The new example has `default: null` and empty `worlds`, so it offers no pack
until configured.

For Painted only when starting `trials`:

```json
{
  "schema_version": 1,
  "values": {
    "MANAGEMENT_SERVER_SECRET": "env:MANAGEMENT_SERVER_SECRET"
  },
  "resource_packs": {
    "default": null,
    "worlds": {
      "trials": {
        "url": "https://<your-existing-entry-host>:<port>/packs/pack-a.zip",
        "sha1": "<40 hexadecimal characters from the served ZIP>",
        "asset": "pack-a.zip"
      }
    }
  }
}
```

Compute the digest from the exact file being served, not from a differently
repacked original download:

```sh
sha1sum public/packs/pack-a.zip
python3 -B scripts/select_resource_pack.py --world trials --check
python3 -B scripts/select_resource_pack.py --world world --check
```

Windows equivalent: `Get-FileHash -Algorithm SHA1 public/packs/pack-a.zip` and
`python -B scripts/select_resource_pack.py --world trials --check`.

With the section present, `apply_config.py` always renders an empty canonical
`resource-pack`; startup supplies the actual selection. Remove old
`values.PACK_URL` after migration: its value and environment `PACK_URL` are
ignored under this policy, while a conflicting nonempty `--set PACK_URL` fails.
Without the section, startup retains native properties and does not apply
deployment values itself. Removing a policy does not automatically clear an
older canonical pack setting, so inspect that file when returning to canonical
pack configuration. A prepared native save is required with or without pack
policy; removing resource_packs does not enable implicit deployment operation.

If you already created `settings/resource-packs.json` from the earlier version,
move its `default` and `worlds` into this section, leaving schema_version only
at the host document root. Then remove the redundant file after reviewing the
merge. Startup reports a migration error while that old file exists, avoiding
a silent fallback or two competing sources. Do not replace the host file with
the example during an update.

- `default: null`: unspecified saves offer no pack.
- A pack object in `default`: all saves inherit that pack.
- A named entry in `worlds`: that save overrides the default.
- A named entry set to `null`: that save explicitly disables even a global pack.

Names refer to the selected primary save (`--world`, otherwise `level-name`),
not dimensions within it. The selected pack covers that running game's Nether
and End too. Changing selection still requires stop/start; no additional scene
argument is needed. An invalid host document refuses Java startup. Python 3 is
required by all lifecycle launchers. The catalog and selected settings are
required; server-owning scene preflight precedes sidecar launch. Use --check
before startup to inspect the selection.

Startup projects the URL and mandatory SHA-1 into
`.tmp/startup/<instance>/server.properties`, clears legacy pack hash/ID fields, and passes
Paper `--config` for that file. Paper derives a stable ID from the URL. Native
required/prompt flags and other canonical properties remain effective. Neither
the save nor canonical properties are modified by this projection. Paper may
write to the generated file while running; property changes made through its
management API therefore do not persist across regeneration. Make durable
changes in the canonical configuration. Do not edit or delete the active
generated file while Paper is running.

### Reconnect, download and reload

On login the server offers the pack again. The Java client chooses whether to
fetch bytes or reuse its cache, then activates the resources. The Mojang reload
screen can appear on a cache hit too. In inspected 26.2 and 26.3 clients, a valid
matching SHA-1 allows a cache return before opening HTTP. An empty/invalid hash
instead downloads the bytes before deduplicating by their computed hash.
Changing the URL also changes the native default ID and can require one new
download; keep the URL stable while the content is unchanged.

To distinguish these cases, observe the packs sidecar's access log during a
reconnect. A new `GET /packs/pack-a.zip` with a full `200` transfer is download
evidence. Client `latest.log` may instead say `Returning cached file since
actual hash matches requested` followed by `Reloading ResourceManager`.
Repeated entries in the client's `downloads/log.json` alone do not prove HTTP
traffic: it records cache returns as well. These facts concern Java edition;
Geyser does not turn this ZIP into a Bedrock pack.

### Serving packs through the existing entry

Publish immutable ZIPs into deployment `public/packs/` using `publish_pack.py`.
The HTTP prefix is fixed `/packs/`, independent of physical directory names.
Settings asset references bind local files to backup coverage for the default and
all named worlds. Remote-only references remain external. See the
[instance pack procedure](INSTANCE-SOP.md#shared-public-resource-packs).
The shared scene owns it with `--serve-packs`, or forwards to an independently
managed server with `--packs 127.0.0.1:8000`. These modes are mutually exclusive.
Owned serving always uses `/packs/`. For an external backend, `MUX_PACKS_PREFIX` selects its prefix;
use the same prefix in the public URL and backend server configuration.

For production, keep frpc manifests/configs, binaries, combined certificate/key
PEMs and credentials outside the repository. `examples/scenes/` demonstrates
the manifest format. Each section owns one frpc process; relative paths resolve
beside the manifest. The official frpc binary carries the UDP media tunnel;
provider frpc can own TCP entries. Point TCP frpc at HAProxy `127.0.0.1:25566`,
not directly at Paper. A typical preview is:

```sh
scripts/scenes/frpc-shared-tcp.sh up --scene /path/to/production.scene \
  --tls-cert /path/to/entry-combined.pem --proxy-protocol \
  --serve-packs --packs-port 8000 --world Adventure_A --dry-run
```

Review the preview, then repeat without `--dry-run`, adding `--no-attach` when
desired. Optional `--world NAME` follows the same grammar, native-save and link
checks as direct startup, before orchestration begins. Plain `frpc.sh up
--scene ... --world Adventure_A` supports selection too. A plain server-less
scene cannot select a world. Omit the option to retain the existing default.

The shared scene starts frpc sidecars, then HAProxy, then its packs sidecar
when requested, and starts Paper only after prerequisites are ready. TCP traffic
enters the shared frontend: Java goes to Paper, TLS goes through termination,
and decrypted HTTP is inspected before routing `/packs/` to the pack server
or signaling to Geyser. The TLS frontend waits for decrypted HTTP bytes before
making that routing decision.
NetherNet media uses the separate UDP tunnel to Geyser `19132`.

The tracked configuration enables Paper `proxies.proxy-protocol` and Geyser
`advanced.java.use-haproxy-protocol`. Pair it with `--proxy-protocol` and frpc
TCP `transport.proxyProtocolVersion = "v2"`. The generated LAN frontend at
`0.0.0.0:25564` accepts ordinary Java connections and supplies the header to
Paper; use `MUX_LAN_JAVA` to choose another LAN bind. Direct Java clients must
use that frontend while Paper expects PROXY. Server-owning catalog scenes require
generated HAProxy configuration and reject custom --haproxy-config, whose routing
semantics cannot be validated by this release. Generic serverless entry usage
remains a separate composition concern.

`status` reports mux and certificate state; `attach` opens the scene. Use the
same `FRPC_SESSION` for non-default sessions. Certificate renewal remains an
external operation: replace the combined PEM, then run
`scripts/scenes/frpc-shared-tcp.sh reload`. Near expiry warns but does not
prevent startup; missing/unusable certificate material does. `down` gracefully
stops the owned server/sidecars and stops the owned mux. Do not start another
launcher while the scene still owns Paper.

## Backups and restore

Backup policy belongs only to the top-level backup object in catalog v2, shared
by every declared instance. Instance settings contain values/resource_packs,
not destinations. See [INSTANCE-SOP.md](INSTANCE-SOP.md) for the complete policy,
owner lifetime, namespace identity, migration and restore procedure.

```sh
python -B scripts/serverctl.py list
python -B scripts/serverctl.py backup legacy
scripts/backup.sh --instance legacy
```

CMD/debug wrappers use the same gateway. Selected instance must be stopped;
a different owned instance may run. Policy has explicit targets, keep,
require_all and cold_start enabled/min_interval_minutes. Switch/manual snapshots
are always fresh; stop alone does not snapshot. Retired environment overrides
are errors, including ASP_SKIP_BACKUP, KEEP and ALLOW_ONLINE.

Current layout6 copies contain all native saves and non-regenerable player/
plugin/identity state, with selected launch/offline provenance, the full catalog,
referenced local pack ZIPs and
explicit tooling/secret recovery prerequisites. Runtime JARs,
libraries and known caches remain reinstallable exclusions. Do not restore
control/IPC state as server data or overwrite a running instance.

Old flat/layout2/layout3/layout4/layout5 snapshots remain untouched and excluded from current retention
and freshness. Verify them using the separate read-only script:

```sh
python -B scripts/legacy_backup.py /path/to/old/snapshot --json
```

The script does not copy, delete or restore anything, and current core never
imports it. Flat snapshots have MANIFEST.txt and no deployment identity; their
historical restore layout differs from current data/provenance. Preserve current
state before any manual restore and migrate configuration to v2 before running.
