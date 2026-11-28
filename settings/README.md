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
    "GEYSER_ADVERTISE_ADDRESS": "bedrock.example.com:34003",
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

## Template values and shared entry

`values` maps template placeholder names to strings. Uppercase names are not
implicitly environment variables. A literal such as GEYSER_ADVERTISE_ADDRESS
is inserted into the configuration; only `env:NAME` explicitly reads a process
environment variable during rendering. Credentials should use these references.
Missing referenced variables fail rendering. Startup/backup do not resolve
unrelated credentials or reapply templates.

`instances.json.entry` declares the shared endpoint contract. Instance values
supply the rendering input, and installed Paper/Geyser configuration is checked
against that contract. GEYSER_ADVERTISE_ADDRESS therefore intentionally appears
in both entry and instance values today: entry does not inject rendering values.
Keep both and the installed configuration consistent when changing the entry.
Ports in entry are likewise checked against native configuration. This backup
migration does not introduce automatic entry rendering.

For a declared stopped root instance, explicit application is:

```sh
python -B scripts/apply_config.py --settings settings/minecraft-server.json --dry-run
python -B scripts/apply_config.py --settings settings/minecraft-server.json
```

Mutating apply/install must resolve the target to a declared v2 instance and
match its selected settings/profile paths. An unmarked declared root can be
prepared before adoption or native admission. Undeclared or nested roots refuse.
Pure artifact check/dry-run remains read-only. Runtime startup and snapshot
capture retain their separate admission requirements.

`--set NAME=VALUE` overrides values, then file values override environment, then
manifest defaults apply, except the resource-pack policy below. Unknown template
names and duplicate/unknown JSON keys refuse. Instance settings require schema1
and values, with optional resource_packs. The old backup member is rejected:
move policy into the deployment catalog and remove the duplicate section.

## Resource packs

resource_packs contains exactly default and worlds. A descriptor is null or an
object with url and a 40-hex sha1 for the exact served ZIP. Unspecified saves use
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
file after review. A leftover standalone file refuses startup. Store shared
served ZIPs outside instance/source/control paths, for example public-packs/.

## Deployment backup policy

Catalog v2 requires one complete object:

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

Add this member to the complete instances.json catalog. Targets resolve from repository root;
first is primary, others mirrors. Every instance uses these bases but gets its
own `<base>/<instance-id>` namespace. Keep is positive, interval nonnegative,
and flags are JSON booleans. All fields are explicit. Target overlap, aliases,
links/junctions and unsafe paths refuse. `serverctl list` shows resolved policy.

Policy is fixed for an owner lifetime. Stop, confirm exit, edit, then start a
new owner. Switch/manual snapshots are always fresh; cold enable/interval only
controls startup preservation. Stop itself does not create a snapshot. A failed
primary fails backup; mirrors are required only with require_all=true.

Nonempty KEEP, BACKUP_REQUIRE_ALL, BACKUP_MIN_INTERVAL, ASP_SKIP_BACKUP,
ALLOW_ONLINE, SETTINGS_DIR, BACKUP_ROOT and BACKUP_TARGETS now refuse mutation,
even when set to `0`. Remove them from launch shells/service definitions. There
is no per-instance or environment policy override.

Current layout3 history alone counts toward keep/freshness. Removed targets and
historical flat/layout2 snapshots are not moved/pruned. Verify old snapshots
with the standalone `scripts/legacy_backup.py`; core does not call this tool.
See the instance SOP for migration, restore and admission limitations.
