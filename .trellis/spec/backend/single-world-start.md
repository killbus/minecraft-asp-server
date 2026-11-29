# Native save selection and startup projection

## 1. Scope / Trigger

Applies to start wrappers, native save selection, Java Properties parsing and
optional resource-pack projection. Process ownership/switch transactions belong
to [instance-lifecycle.md](instance-lifecycle.md); backup/history/migration belong
to [deployment-backup.md](deployment-backup.md). Every deployment requires
catalog2. There is no implicit no-catalog/first-boot operation, fixed global
settings discovery or old flat copier in core.

One selected Paper JVM owns one primary native save and its native dimensions.
Geyser-Spigot runs inside it. Other instances have independent mutable roots.
No save registry/import/merge, plugin configuration rewrite or Velocity process
belongs to the launchers.

## 2. Signatures

```text
scripts/start.sh [--instance ID] [--world NAME]
scripts/start.cmd [--instance ID] [--world NAME] [-pause]
python -B scripts/select_resource_pack.py [--instance ID] [--world NAME] [--check]
scripts/scenes/frpc.sh up (--config PATH | --scene FILE) [--instance ID] [--world NAME] ...
scripts/scenes/frpc-shared-tcp.sh up (--config PATH | --scene FILE) [--instance ID] [--world NAME] ...
```

Wrappers delegate to serverctl run, preserve selection and exits, and never invoke
Java or copying directly. Backup-debug CMD delegates to backup CMD. Python 3.11+
is required independently of pack policy.

## 3. Contracts

Omitted ID selects catalog default. Omitted world uses selected native level-name;
explicit NAME uses `[A-Za-z0-9_-]+`. Operational startup requires a prepared primary
save with regular level.dat on both paths, not a dimension-only artifact or
fabricated marker. Links/junctions refuse. Invalid selection fails before Java
probing, backup or sidecars. Native compatibility/whole-save preparation remains
an operator responsibility. Standalone offline pack preparation may precede
runtime/admission; it does not authorize startup.

Explicit selection reaches Paper as --world NAME. Paper persists resolved CLI
properties into its selected config; helper tests alone do not prove native
behavior. Windows captures SCRIPT_DIR before SHIFT changes `%0`, captures `%~1`
inside quoted SET and distinguishes absent/empty arguments. Preserve wrapper
metacharacter checks and -pause behavior.

Selected settings require schema1/values and optional resource_packs; backup
refuses with migration guidance. Startup validates value-reference syntax but
does not resolve unrelated credentials or apply templates. Reserved entry keys
in current settings refuse; entry generation belongs only to explicit offline
apply, as specified in config-bundle.md. The shared Properties bytes parser must
preserve file-reader escaping/continuation/encoding/last-definition semantics. Pack policy has
exactly default/worlds; each descriptor is null or exactly {url, sha1}. Missing
world override inherits default; named null disables a pack. URLs are public HTTPS
or loopback HTTP and SHA-1 is 40 hex characters. Reject unknown/duplicate keys,
invalid names/descriptors and environment/template references in pack policy.

With resource_packs, rendering clears canonical PACK_URL and startup owns active
selection. Without it, canonical native properties remain authoritative and no
projection is used. This optional section does not authorize missing catalog/
settings or unprepared operational saves. Refuse leftover settings/resource-packs.json
with migration guidance; never automatically delete/migrate it.

Explicit world selects the policy key; otherwise decode level-name using Java
Properties (default world). The shared parser handles strict UTF-8 with native
Latin-1 fallback, escapes, continuations and last-definition wins. Backslash-only
continuations cannot turn comments/blank lines into keys; non-BMP literals and
escaped surrogate pairs denote the same key. Invalid Unicode escapes refuse
instead of losing unrelated properties.

Regenerate the instance-private projection atomically from canonical
server.properties, never prior generated output. Override only native pack
URL/SHA-1/ID and clear deprecated resource-pack-hash. Clear ID so Paper derives
stable URL identity. Preserve required/prompt/unrelated keys. Native --config
points at the projection; persisted CLI/API writes there are disposable. Selected
source settings enter snapshot provenance. Shared local assets use immutable URLs
at deployment public/packs and explicit asset references; see resource-pack-assets.md.

Check lexical ancestors and file types, refusing links/junctions. --check is
read-only. A standalone mutating projection resolves exact declared v2 context,
holds the canonical offline writer lease and revalidates sources. The owner
already holds lifecycle leases when calling the internal selector. Low-level
artifact parsing may remain generic; it grants no public undeclared-root escape.
CLI exits 0 for generated selection, 3 for native fallback (or busy), 2 for
refusal; --check reports valid selection/fallback with 0 and no writes. Fallback
never reuses stale projection.

Current backups discover all top-level native saves, selected or inactive, and
preserve full native dimension/player/plugin state. Exclude session.lock,
level.dat_old, runtime JARs and known caches. Reserved config/provenance save-name
collisions refuse before copy. Lock datapacks stay scoped to their declared path;
selecting another save does not install datapacks there. Core captures selected
sources as layout5 provenance, with the full catalog, admission observations,
safe report bytes, referenced local packs and recovery prerequisites. Historical
flat/layout2/layout3/layout4 verification is standalone only.

## 4. Validation & Error Matrix

| Input/event | Result |
| --- | --- |
| Missing/v1 catalog, unknown ID, invalid settings | Refuse before effects |
| Unprepared operational save or linked marker | Refuse before Java/backup/sidecars |
| Absent pack section in valid selected settings | Native config, no projection |
| Missing named override | Inherit default |
| Named null override | Clear pack/SHA-1/ID/old hash in projection |
| Unknown/duplicate keys, invalid URL/hash/name | Refuse |
| Leftover standalone pack settings | Migration refusal |
| Unset unrelated env reference during startup | Validate syntax without resolution |
| --check | Read-only report, no lease/output/Java |
| Linked path or invalid Unicode escape | Refuse without mutation |
| Atomic replacement failure | Preserve prior output, clean own temp file |
| Undeclared/nested mutating raw root | Refuse |

## 5. Good / Base / Bad Cases

- Base: catalog root adapter, prepared world, no pack policy, native config.
- Good: default null and one named descriptor; default selection clears only the
  new projection's pack.
- Bad: reuse old generated output and retain another world's pack.
- Bad: random pack UUID on each start or fabricated level.dat.
- Bad: claim native gameplay acceptance from a helper process.

## 6. Tests Required

Resource-pack suites cover strict schema, selected settings, native fallback,
read-only checks, canonical preservation, transitions, path/atomic safety,
encoding/continuations/duplicates and unrelated unset secrets. Apply tests cover
neutral pack rendering and conflicting explicit overrides. Context/entrypoint
suites cover v2, prepared saves, shell argv/exits and CMD quoting. Scenes cover
preflight-before-sidecars, serverless/deferred composition, TLS/PROXY/shared packs.
Snapshots cover complete saves/current provenance; standalone legacy tests cover
old formats. Windows helper tests are authorized; native Java/Bedrock behavior
requires separate authorized acceptance.

## 7. Wrong vs Correct

Wrong: read fixed settings/minecraft-server.json and start server/ without catalog.
Correct: select catalog2 root/settings, validate runtime/config/save and use the owner
with canonical leases.

Wrong: rewrite canonical server.properties to switch packs at startup.
Correct: create a private projection from canonical input, change only native
pack fields and pass --config.
