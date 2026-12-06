# Configuration Bundle

See [instance-lifecycle.md](instance-lifecycle.md) for selected per-instance
settings and canonical-root leases. Actual apply takes an offline root lease;
selected/raw check/dry-run retain no-write behavior and require a v2
declaration. Generic read-only comparison requires explicit `--artifact`. Every
mutating raw root must match a v2 declaration and its selected bundle/settings
(no `identity.json` adoption step is required). Missing/v1 catalogs refuse
writers. Offline preparation does not require installed runtime; startup checks
`runtime.lock.json`, Java major, resource-pack selection, and backup target
safety. Paper and Geyser own their native YAML semantics (`paper_profile.py` is
retired). Rendering grammar follows.
Git-tracked public reference bundles live under `baselines/<profile-id>/` (each
containing `profile.json`, `runtime.lock.json`, `config.lock.json`, and
`config/`). Complete operational bundles under `profiles/<id>/` are ignored
deployment-local source inputs; only the profiles guide is public. Template
hashes describe exact selected bytes, independent of Git tracking. Updating a
baseline under `baselines/` does not synchronize an existing local profile.

For a new plugin, follow [plugin-integration.md](plugin-integration.md) to
identify its real config/state paths, startup rewrite behavior and permission
surface before extending the bundle. `classify()` knows specific path patterns;
new plugin state requires checking those rules rather than assuming protection.

> Executable contract for tracking `server/` configuration as source and
> applying it to a host.

---

## Scenario: Declarative server configuration is a source bundle

### 1. Scope / Trigger

This spec applies when changing:

- `baselines/<profile-id>/config/`
- `baselines/<profile-id>/config.lock.json`
- `settings/`
- `scripts/apply_config.py`
- `scripts/host_settings.py`
- `tests/test_apply_config.py`
- the backup/snapshot descriptions in `docs/SINGLE-WORLD-SOP.md`

It is triggered because the tree, the manifest, the settings file and the
tool form one contract: the manifest describes the tree, the tool refuses to
drift from the manifest, and the docs tell an operator which bytes may be
copied.

`server/` stays gitignored. It is instance state plus downloaded binaries, and
it is never a commit target.

### 2. Signatures

```sh
python -B scripts/apply_config.py \
    --config-dir profiles/<id>/config --lock profiles/<id>/config.lock.json \
    --server-dir instances/<id> --settings settings/<host>.json [--set NAME=VALUE]... \
    [--dry-run | --check]
python -B scripts/apply_config.py --instance ID [--dry-run | --check]
python -B scripts/apply_config.py --artifact (--check | --dry-run) [raw paths]
```

Ordinary values resolve as: `--set` first, then the settings file, then the process
environment, then the manifest default, then refuse. When `resource_packs` is
present it owns pack selection: canonical PACK_URL renders empty and a nonempty
explicit PACK_URL override is refused. `--dry-run` and
`--check` are mutually exclusive in effect; neither writes.

### 3. Contracts

Manifest shape:

```json
{
  "schema_version": 1,
  "files": [{
    "path": "server.properties",
    "class": "source",
    "sha256": "<sha256 of the selected template bytes>",
    "placeholders": [{ "name": "PACK_URL", "default": null }]
  }]
}
```

`path` is server-relative POSIX. `sha256` describes the exact selected template
bytes, placeholders and all, whether publicly tracked or deployment-local.
`default` is optional.

Instance settings shape (required by catalog instances; optional for generic read-only rendering):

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

Each instance declares its settings path. `--instance ID` obtains all paths
from the selected catalog and refuses explicit raw `--server-dir`, `--config-dir`,
`--lock` or `--settings`. Raw apply/check/dry-run requires the exact declared
settings path explicitly via `declared_context` (no `identity.json` registration
is required). No invalid catalog/declaration falls back to artifact comparison.

`host_settings.py` owns strict raw settings decoding without resolving secrets.
Values names are template placeholders, not implicit environment variables;
`env:NAME` explicitly resolves a reference during rendering only. Catalog entry
is the sole source of these reserved generated values:

| Source | Name | Effective native slot |
| --- | --- | --- |
| java_target.port | PAPER_SERVER_PORT | server.properties server-port |
| signalling_target.port | GEYSER_SIGNAL_PORT | Geyser bedrock.port |
| media_target.port | GEYSER_MEDIA_PORT | Geyser bedrock.webrtc-port |
| geyser_advertise_address | GEYSER_ADVERTISE_ADDRESS | Geyser bedrock.signaling.advertise-addresses singleton |

`apply_config.py` validates template SHA-256 checksums against `config.lock.json`,
injects catalog `project_entry(context.entry)` values into the reserved entry
placeholders, rejects duplicate entry overrides in settings/CLI/environment,
and renders into `context.data_dir` without running a secondary PyYAML semantic
whitelist (`paper_profile.py` is retired). Listener binds, authentication and
relay trust remain profile-owned.
Generate explicit media port; installed zero shorthand remains semantically
valid when its effective port matches entry. This does not test a new game version or external IPv6 route. External scene/frpc/HAProxy/relay inputs remain separately configured.

Reserved names in settings, CLI or render environment refuse by presence,
including equal/empty/unused names, before credential resolution. Source/key
migration diagnostics must not echo values or secret-bearing YAML excerpts.
Settings refusal applies to full current consumers; render-environment refusal
is not added to startup/status/stop. Narrow stop/status ignores those settings.

`--artifact` accepts only check/dry-run, cannot combine with instance selection,
and refuses all reserved declarations/tokens/default references/inputs. It is
catalog-independent byte comparison under existing path/native-state protections,
not instance consistency; it need not prove target non-membership
in a catalog. It never applies. Both preview kinds create no files or leases.

Backup policy belongs only to catalog2. The shared settings decoder rejects
the retired backup member for every consumer. Settings decoding does not probe
backup disks; operational writers validate the complete declared deployment.
Host coordinates live outside `config/`, because `config/` mirrors native
configuration and a settings file has no destination path.

Git tracks `settings/<host>.example.json` only. `settings/<host>.json` is
gitignored, so `git pull` on a host never has to merge a coordinate the
repository cannot know, and the example cannot silently become a second, stale
deployment. These files are operator-supplied host settings; Git tracking does
not determine their class. Current snapshots capture the selected settings in
provenance as described in `docs/INSTANCE-SOP.md`; review the captured values
when re-provisioning the same deployment.

The file requires `schema_version` and `values`, with optional `resource_packs`.
The old `backup` member is rejected with migration guidance.
No other keys are accepted. `resource_packs` has exactly `default` and `worlds`;
each descriptor is null or `{url, sha1}` with optional `asset`, a valid public
HTTPS or loopback HTTP URL and 40-hex SHA-1. A local `asset` is a ZIP path relative
to the deployment publication store `public/packs`; see the resource-pack and
startup specs for validation and selection semantics.
`values` keys
are placeholder names, not paths. A key no template declares is refused, so a
typo cannot sit silent. New credentials should use `env:VARIABLE`, resolved
from the process environment at render time and refused when unset. Existing
literal values are accepted by the decoder and preserved privately in backups;
recovery does not silently convert them to references. A blank value other than exact empty `PACK_URL`, a value
containing `${`, a wrong schema, an
unknown top-level key, or an `env:` target that is not a variable name is
refused.

Class rule - would two hosts running the same world legitimately have
different bytes?

- no -> source: copied into `config/`, applied by the tool
- yes, the operator supplies it -> secret: a `${NAME}` placeholder
- yes, the host produced it by running -> instance: never bundled,
  never applied

The tool enforces `class == "source"` and independently re-derives the class
from the path via `apply_config.classify`. A manifest edit cannot smuggle
`worlds.yml`, `key.pem`, `*.db`, `playerdata`, caches, `logs/`, `nethernet/`,
`ops.json`, `whitelist.json`, `banned-*.json`, `usercache.json` or `eula.txt`
past it.

Instance-state comparisons are case-insensitive on every platform so a bundle
cannot overwrite Windows state through a differently cased path. Preserve the
original native path for rendering and keep source-root admission unchanged.
New plugin protections need both case-variant classification and selected
profile/manifest refusal tests; see [plugin-integration.md](plugin-integration.md).

Only the known root files (`server.properties`, `bukkit.yml`, `spigot.yml`,
`commands.yml`, `permissions.yml`) and the `config/` and `plugins/` trees can
be source. Arbitrary named-save paths are always instance state, even when
no save is currently present. Existing native `level.dat` under a destination
root also refuses configuration application. Resolved destinations inside any
native save are refused, including configuration links into save subdirectories.
Historical plugin player/profile
state remains protected even though its plugin is not distributed.

Without `resource_packs`, legacy `PACK_URL` is required and renders native
`server.properties` `resource-pack`.
An exact empty string from settings, `--set PACK_URL=` or environment means no
pack. A nonempty value must parse as HTTPS with a host, or HTTP on loopback
(`127.0.0.1`, `localhost`, `[::1]`). Reject whitespace, controls, credentials and
malformed hosts/ports. No Multiverse or PackManagerPro configuration is shipped.
Properties interpolation escapes backslashes and rejects control characters
so values cannot create an extra property or continuation line.

With `resource_packs`, keep native canonical `resource-pack` empty independently
of values/environment PACK_URL; the startup projection owns the active pack.
PACK_URL can be omitted from values. A legacy PACK_URL reference is not resolved
under this policy; no unused environment secret should be required for it.
Nonempty explicit `--set PACK_URL=...` fails as conflicting, exact empty remains
valid. Never make apply_config choose a startup world, write policy files or
generate the startup projection. The existing template/manifest placeholder is
an internal compatibility slot, not a second policy owner.

Apply contract:

1. every manifest entry's packed template must hash to `sha256` (else exit 2)
2. every `${NAME}` in a template must be declared for that file (else exit 2)
3. every declared placeholder must resolve a value (else exit 2)
4. no rendered value may contain `${` (else exit 2 sanity check)
5. destination = `safe_path(server_dir, path)` from `verify_runtime`
6. status is `CREATE`, `UPDATE`, or `UNCHANGED` from a byte comparison
7. exclusively create `<name>.tmp.<pid>` with `xb`, write and `os.replace`;
   never truncate/remove a pre-existing temporary path; cleanup only a file
   created by this operation
8. any file in the tree absent from the manifest makes the run refuse
9. any settings key no manifest entry declares makes the run refuse

A `default` in the manifest is permitted only for a plugin-generated
telemetry identity (`FLOODGATE_METRICS_UUID`, `BSTATS_SERVER_UUID`): the value
carries no behaviour, so a fresh host may share it and an existing host is
not churned. A credential never gets a default.

Exit codes: `0` = applied (or `--check` clean), `1` = `--check` found a
difference, `2` = refusal or publication failure. Invalid planning inputs cause
no native replacement; an offline writer may create lease control files. A later
publication failure may leave partial output and requires explicit reapply/check.
Errors go to stderr as `ERROR: ...`, without tracebacks or secret values.

### Source capture and publication

`capture_sources(context)` establishes an immutable catalog/settings/profile/
runtime-lock/config-lock/template snapshot before acquiring the write lease.
Hash and render identical captured bytes; compare template membership too.
Profile descriptors likewise decode and hash one captured byte string; separate
file reads can bind old parsed fields to a new digest and must not be used.
`build_selected_plan(context, sources, values, environment)` is a no-write
internal builder; freeze environment for a plan, separate generated inputs from
ordinary precedence and recheck captured sources at completion. Compare the
fresh context and every captured source after lease acquisition; identity or
`validate_sources` alone does not cover lock/template changes. Refuse observed
drift without refreshing the baseline. Keep the existing canonical root lease
through all replacements; stopped B may be prepared while known owned A runs.
Recheck sources and destination safety before each replacement. Per-file
`os.replace` is not a bundle transaction or a lock on external source editors.

Stop and back up with prior valid sources before upgrading templates/locks.
Offline apply can precede runtime and prepared saves; startup retains automatic
runtime/semantic checks and never renders. Rollback restores matched
code/profile/settings/native inputs. Layout6 preserves captured entry, full
deployment catalog and unresolved settings; archived documents do not use current operational decoding. Recovery metadata
records input names/kinds/env references and whether all defaults are complete,
never resolved values or secret hashes. It excludes catalog-generated entry and
policy-managed PACK_URL. Literal settings/native bytes remain private. Explicit
env references remain requirements because rendering resolves them eagerly.
External secret sources, tooling, runtime and host services still need operator
recovery; see deployment-backup.md. Original CLI/environment overrides are not
reconstructible from unresolved settings alone; compare any rerender with captured
native bytes before apply.

### 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Host matches the bundle | `UNCHANGED` per file, exit 0 |
| Destination absent | `CREATE`, exit 0 |
| Destination differs | `UPDATE`, exit 0 |
| Server dir absent | every entry `CREATE`, exit 0; `apply` creates the tree |
| Server path is a file | `ERROR: server directory is not a directory`, exit 2 |
| `--check` and anything differs | statuses printed, exit 1, no write |
| `--dry-run` | statuses printed, exit 0, no write |
| Template byte changed after the lock | `ERROR: ... drifted from the manifest`, exit 2 |
| Manifest path resolves to an instance path | `ERROR: ... is instance state`, exit 2 |
| `class` is not `source` | `ERROR: ... only source may be applied`, exit 2 |
| Template holds an undeclared `${NAME}` | `ERROR: ... which the manifest does not declare`, exit 2 |
| No value for a declared placeholder | `ERROR: no value for ${NAME}`, exit 2 |
| A value still holds `${` | `ERROR: ... still contains a placeholder`, exit 2 |
| Settings file absent or unreadable | `ERROR: cannot read settings ...`, exit 2 |
| Settings JSON is malformed or a key repeats | `ERROR: settings are not valid JSON ...`, exit 2 |
| Settings lack `schema_version: 1` or a `values` object | `ERROR: settings must ...`, exit 2 |
| Settings hold a key other than `schema_version`/`values`/`resource_packs` | `ERROR: settings hold an unknown key ...`, exit 2 |
| Invalid resource_packs section | Refuse before rendering/writing |
| Any instance-settings backup section | Refuse; move complete policy to catalog2 |
| Missing/v1 catalog or undeclared mutating root | Refuse before writes |
| Exact declared unmarked root, runtime not yet installed | Offline preparation allowed under canonical lease |
| resource_packs exists, PACK_URL omitted or set by host/environment | Render empty canonical native pack |
| resource_packs exists, nonempty explicit --set PACK_URL | Refuse conflicting ownership |
| Settings value is blank other than exact empty `PACK_URL`, or holds `${` | `ERROR: settings value ...`, exit 2 |
| Settings value is `env:NAME` and `NAME` is unset | `ERROR: ... needs NAME in the environment`, exit 2 |
| Settings value is `env:` with no valid name | `ERROR: ... must be env:NAME`, exit 2 |
| Settings key no template declares | `ERROR: settings names ..., which no template declares`, exit 2 |
| File in the tree, absent from the manifest | `ERROR: ... not in the manifest`, exit 2 |
| Manifest entry, absent from the tree | `ERROR: ... missing from`, exit 2 |
| `..`, absolute path, or symlink escape | `ERROR`, exit 2 |
| Duplicate JSON key | `ERROR: duplicate JSON key`, exit 2 |
| Reserved key in settings/CLI/render environment | Migration refusal, including equal/empty/unused inputs |
| Missing/misplaced/defaulted reserved token or invalid native result | Refuse before native replacement |
| Source changes after capture, including during lease acquisition | Refuse without refreshing captured input |
| Explicit artifact with reserved inputs or mutation | Refuse; no operational fallback |
| Later publication failure | Report possible partial apply; explicit reapply/check |

### 5. Good / Base / Bad Cases

- Good: `--check` on an applied fixture exits 0 with every template `UNCHANGED`.
- Base: a fresh host copies `settings/<host>.example.json` to
  `settings/<host>.json`, edits catalog entry, and gets every template as `CREATE`;
  all four entry values come from the catalog, the credential from environment,
  and resource_packs selects no pack until configured.
- Good: `--instance legacy` resolves its exact settings/profile and renders
  from entry plus an exported MANAGEMENT_SERVER_SECRET reference; the settings
  file itself holds no credential.
- Bad: adding `plugins/Multiverse-Core/worlds.yml` to `config/` so "the host
  gets the same worlds". Multiverse writes that file from the worlds it
  finds; a copied one declares worlds the host does not have and
  `join-destination: world` sends players to a missing destination.
- Bad: giving `PACK_URL` a default so the tool "just works". The default
  would point every host at one host's address.
- Bad: a public `http://` pack URL. The frp entry serves no plaintext http,
  so a non-loopback `PACK_URL` must be `https://`; loopback
  (`127.0.0.1`/`localhost`/`::1`) stays allowed for local testing. `resolve()`
  enforces this after the placeholder check, so a value that still holds a
  `${...}` is refused for the more fundamental reason first.
- Bad: putting a credential literal in `settings/<host>.json`. The file is
  copied with the world into every snapshot, so the credential leaks there.
- Bad: committing the production `settings/<host>.json`. Coordinates are host
  state, not source: a tracked copy turns every pull into a merge and hands a
  new host another host's answer.
- Bad: putting the settings file in `config/`. Every file there needs a
  `server/` destination, and `plan()` refuses one that no manifest declares.

### 6. Tests Required

- render, second-run `UNCHANGED`, `UPDATE` over a differing destination
- value from the environment; `--set` wins over the environment
- settings supply a value; `--set` wins over settings; settings win over the
  environment
- settings `env:NAME` resolves; an unset `env:` target is refused
- settings blank value, `${` value, wrong schema, absent file, and a key no
  template declares are each refused; an unknown top-level key is refused
- missing value, malformed `--set`, undeclared placeholder, value holding `${`
- `class: instance` refused; instance path refused even when class says source
- template hash drift refused before any write
- `--dry-run` and `--check` write nothing; `--check` exit 1 vs 0
- tree file absent from the manifest, and manifest entry absent from the tree
- `..` path never reaches the server dir; duplicate JSON key
- CRLF template keeps CRLF (server.properties is CRLF on this host)
- full bundle round-trip and repeated apply against an isolated fixture, preserving
  native saves, player data, host settings and existing plugin instance state
- empty pack selection from settings/CLI/environment; missing and malformed URL
  refusals on legacy documents; properties escaping and control rejection
- one shared document accepted by both consumers; unrelated env references are
  validated without resolution at startup, but resolved when rendering values
- policy clears native PACK_URL even if omitted or populated in values/env;
  unused legacy env reference is not resolved; conflicting CLI override refused
- unknown/malformed resource_packs fields refused consistently by both consumers
- retired instance-settings backup rejected consistently by every consumer
- raw mutations require exact v2 declaration/settings/profile under lease; no
  registration required for preparation, no unmarked-root escape
- named-save manifest injection and native save/configuration root collision refusal
- current snapshots capture selected settings plus catalog policy as hashed
  layout6 provenance, independent of environment credential resolution

- selected/raw parity, explicit artifact boundary, no preview writes/control leases
- all reserved conflicts before secrets, exact token mapping and rendered semantics
- deterministic pre/post-lease lock/template/source changes and partial publication
- preparation before runtime installation and historical standalone verification
  without applying current settings rules

### 7. Wrong vs Correct

Wrong:

```text
copy server/plugins/Multiverse-Core server/plugins/PackManagerPro ...
```

Wrong:

```text
git add settings/minecraft-server.json
```

Correct:

```text
# Stop and back up with the prior release before a catalog migration.
# Prepare catalog2 with exact declared root/settings first; see INSTANCE-SOP.
git pull
[ -f settings/minecraft-server.json ] || cp settings/minecraft-server.example.json settings/minecraft-server.json
# edit catalog entry and ordinary instance values; remove reserved duplicates
python -B scripts/apply_config.py --instance legacy --dry-run
python -B scripts/apply_config.py --instance legacy
python -B scripts/apply_config.py --instance legacy --check
```

Wrong:

```python
destination.write_bytes(rendered)
```

Correct:

```python
temporary = destination.with_name(f"{destination.name}.tmp.{os.getpid()}")
with temporary.open("xb") as stream:
    stream.write(payload)
os.replace(temporary, destination)
```

The first leaves a truncated config immediately after a crash or a full
disk; the second keeps the old file. Never "fix" a hash mismatch by
editing `config.lock.json` - the mismatch means the template changed under
the manifest, so re-derive the lock from the reviewed template.
