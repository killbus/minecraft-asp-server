# Deployment and instance settings

Every server, including a single-server deployment, uses the ignored
`settings/instances.json` catalog. Copy `instances.example.json` only when
creating a new configuration, choose a stable deployment UUID and edit all host
paths/coordinates. The example is not installed automatically. Missing or
schema-v1 catalogs require the offline migration in
[INSTANCE-SOP.md](../docs/INSTANCE-SOP.md).

The catalog owns instance selection, shared entry coordinates, control directory
and one backup policy. Each instance references a separate settings file using
`minecraft-server.example.json` as its template:

```json
{
  "schema_version": 1,
  "values": {
    "MANAGEMENT_SERVER_SECRET": "env:MANAGEMENT_SERVER_SECRET"
  },
  "resource_packs": {
    "default": null,
    "worlds": {}
  }
}
```

`minecraft-server.json` is an ordinary selected instance-settings filename,
not an automatically discovered global settings source. Other names work when
explicitly referenced by the catalog. Settings JSON is ignored by Git except
`*.example.json`; never overwrite an existing host file with an example.
The referenced `profiles/<profile-id>/` bundle is also deployment-local and
ignored. Prepare its descriptor, locks and templates explicitly from a reviewed
baseline; pulling this repository does not synchronize an existing local profile.
See [profiles/README.md](../profiles/README.md) for provisioning and recovery.

## Python executable selection

Shell/CMD entrypoints select present `ASP_PYTHON`, then the ignored
`settings/python.path`, then the deployment `.venv` executable for the current
platform. The pointer is one literal absolute UTF-8 executable path without BOM,
with an optional final LF/CRLF. It contains no quotes, variables or shell code.
An invalid/empty explicit selection refuses; there is no PATH fallback or automatic
installation. The pointer is deployment-wide, independently of instance settings
and Java selection. Reusing an existing external venv needs no activation or copy.
See [environment setup](../docs/INSTANCE-SOP.md#requirements-and-files).

## Template values and shared entry

`values` maps ordinary template placeholder names to strings. Uppercase names
are not implicitly environment variables. Only `env:NAME` explicitly reads a
process variable from a settings reference during rendering. Credentials use
these references; missing referenced variables fail rendering. Startup/backup
do not resolve unrelated credentials or reapply templates.

`instances.json.entry` is the sole source for four reserved template inputs:

| Entry member | Generated input | Native field |
| --- | --- | --- |
| `java_target` port | `PAPER_SERVER_PORT` | Paper `server-port` |
| `signalling_target` port | `GEYSER_SIGNAL_PORT` | Geyser `bedrock.port` |
| `media_target` port | `GEYSER_MEDIA_PORT` | Geyser `bedrock.webrtc-port` |
| `geyser_advertise_address` | `GEYSER_ADVERTISE_ADDRESS` | Geyser advertised-address singleton |

Remove these names from settings, `--set` and the rendering environment. Any
presence refuses, including equal, empty and unused values. Listener binds,
authentication and relay trust remain profile-owned. Native files are checked
against entry at startup; changing entry does not implicitly rewrite them or
external scene/frpc/HAProxy/media relay inputs.

For a declared stopped instance, explicit application is:

```sh
python -B scripts/apply_config.py --instance main --dry-run
python -B scripts/apply_config.py --instance main
python -B scripts/apply_config.py --instance main --check
```

Selected mode obtains settings/profile/destination paths from catalog2; do not
combine it with raw path flags. Raw apply/check/dry-run still requires an exact
catalog declaration and explicit selected `--settings`. Apply takes the canonical
root lease. A declared root can be prepared before runtime installation.
Undeclared/nested roots refuse. Startup retains automatic checks. Previews create
no files or leases.

For a generic bundle with no reserved entry inputs, use explicit
`--artifact --check` or `--artifact --dry-run` with its raw paths. This is only
read-only byte comparison: no catalog dependency, instance consistency claim. It cannot apply or combine with `--instance`; a selected-mode error
never falls back to artifact mode.

Ordinary precedence is `--set` > settings > environment > allowed manifest
default, except resource-pack policy below. Unknown settings names and duplicate/
unknown JSON keys refuse. Settings require schema1/values and optional
resource_packs. The retired backup member also refuses; its sole location is
catalog2.

Before upgrading from duplicate entry settings, stop and back up with the prior
matching code/profile. New template hashes require a matching config-lock. Remove reserved inputs from every instance,
explicitly apply/check each stopped instance, then run normal startup preflight
and check the result. Restore a matched code/profile/settings/native set for rollback. See [the migration procedure](../docs/INSTANCE-SOP.md#migrate-entry-inputs).

## Resource packs

resource_packs contains exactly default and worlds. A descriptor is null or an
object with url and a 40-hex sha1 for the exact served ZIP, optionally asset for
a local published filename in public/packs. Unspecified saves use
default; named worlds override it, including null to disable a default pack.
Use HTTPS for public URLs; HTTP is accepted only for loopback. Pack descriptors
contain literal values, not environment references.

With this section, the renderer clears the canonical pack and startup creates
an instance-private properties projection for the selected native save. Old
values.PACK_URL and environment PACK_URL cannot override it; a nonempty CLI
PACK_URL override refuses. Without resource_packs, the template's PACK_URL
behavior remains available, and startup preserves canonical native properties.
This optional pack behavior does not enable no-catalog server operation.

If a previous release used settings/resource-packs.json, manually merge its
policy into each applicable instance settings file, then remove the redundant
file after review. A leftover standalone file refuses startup. Publish local ZIPs
in deployment public/packs. An asset filename binds the URL path /packs/<asset>
to exact local bytes; omit asset for remote-only dependencies. See the
[pack publication and backup procedure](../docs/INSTANCE-SOP.md#shared-public-resource-packs).

## Deployment backup policy

Catalog v2 requires one complete `backup` object. The current schema is
Duplicacy-native:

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

Required keys are `targets`, `retention`, `require_all` and `cold_start`.
Optional keys are `password` (`env:NAME`), `zstd` (default `true`), `binary`
(explicit `duplicacy` executable) and `exclude` (extra filter lines). `targets`
is an ordered nonempty list of local paths and/or remote Duplicacy storage URLs;
the first target is primary and later targets are bit-identical mirrors.
Instances share the same storages and isolate snapshots by catalog instance ID.
Local targets must not overlap instance data, protected paths or each other.
Legacy integer `keep` is rejected with a migration error; replace it with GFS
`retention` rules such as `["0:180", "7:30", "1:7"]`.

The Duplicacy binary must be installed as `duplicacy` on `PATH` or named by
`backup.binary`. Each instance keeps its external preference workspace under
`<control_dir>/duplicacy/<instance_id>/`; no `.duplicacy` files are written
inside the instance data directory. Snapshots exclude runtime JARs, libraries,
versions, logs, crash reports, caches and `.instance-control/`, while retaining
worlds, datapacks, plugin data, player JSON and server configuration. Backups
are strictly offline: a running instance holds its leases and `serverctl.py
backup` exits `3`. Cold-start backup is optional; failures warn and still launch
Paper. Manual backups always create a fresh revision; mirrors are required only
with `require_all: true`.

Nonempty KEEP, BACKUP_REQUIRE_ALL, BACKUP_MIN_INTERVAL, ASP_SKIP_BACKUP,
ALLOW_ONLINE, SETTINGS_DIR, BACKUP_ROOT and BACKUP_TARGETS now refuse mutation,
even when set to `0`. Remove them from launch shells/service definitions. There
is no per-instance or environment policy override.

Historical full-copy directories under `backups/` are not moved or pruned by
Duplicacy. Verify or restore them with their matching historical tooling; the
current engine only manages Duplicacy storages configured in `targets`.
See [INSTANCE-SOP.md](../docs/INSTANCE-SOP.md#snapshots-and-restoration) for
backup, verification and restore commands.
