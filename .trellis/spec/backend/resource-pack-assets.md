# Deployment resource-pack assets

## 1. Scope / Trigger

Applies to settings descriptors, owned HTTP serving, immutable publication,
catalog topology, preflight and selected-instance snapshot/recovery coverage.

## 2. Signatures

```text
publish_pack.py SOURCE.zip [--name BASENAME.zip]
serve-packs.sh [--bind ADDRESS] [--port PORT]
frpc-shared-tcp.sh up ... --serve-packs
resource_packs: {default: null|descriptor, worlds: {NAME: null|descriptor}}
descriptor: {url: URL, sha1: HEX40, asset?: BASENAME.zip}
```

## 3. Contracts

Deployment owns ROOT/public/packs, ignored by Git, fixed public prefix /packs/.
Reserve this root against instance/profile/settings/control/backup declarations.
Owned root validation excludes only its own exact sentinel from protected paths;
all other overlaps refuse. Optional --directory/MUX_PACKS_DIR may assert the same
canonical root, never redirect it. Owned MUX_PACKS_PREFIX must equal /packs/.
Foreign --packs HOST:PORT retains separate transport/prefix ownership.

Asset is one ASCII filename matching [A-Za-z0-9][A-Za-z0-9._-]*\.zip, <=128 bytes,
without '..', device stems, separators, percent escapes or case aliases. Its URL
path must exactly equal /packs/<asset>, no query/fragment. Existing public HTTPS
or loopback HTTP and SHA1 rules remain. Omitted asset is external even when a
matching file exists; no URL/host/basename guess or network fetch. Asset metadata
does not become a native Minecraft property.

Publisher is explicit offline maintenance under the deployment lease and proven
owner/child exit. Stream one regular unlinked source to private staging outside
HTTP root, hash/sync and publish with no clobber. Default name is <sha256>.zip;
explicit name preserves a migration URL. Same-name equal bytes are idempotent;
different bytes refuse. No overwrite/GC/extraction/build. Emit asset/SHA1/SHA256
and an operator-facing descriptor template; do not edit private settings.

HTTP GET/HEAD accepts only safe flat ZIP names. Validate ancestors and opened file
identity per request; refuse links/hardlinks/junctions/special files, encoded aliases,
traversal, listing and staging. Opening a checked descriptor must not later follow
a replacement path. Retain HTTP/1.0 for mux first-request routing. Serving and URL
identity survive instance switch independently of JVM lifetime.

provenance/packs.json schema1 has exact keys schema_version,slots,assets. Slot keys
are kind,name,mode,asset,url,sha1; kind default/world/native; name null except world;
mode disabled/local/external. Managed disabled slots have null asset/url/sha1.
External slots have null asset. Include default and every sorted world of selected
settings, not only active world. Without policy, one native slot uses captured
canonical server.properties URL/hash strings with existing Java Properties parsing
and last duplicate wins. Missing fields become empty strings; URL empty means
disabled even with residual hash. Native slots retain raw parsed strings and do
not inherit managed URL/HEX40 validation. Never infer local ownership in fallback.

Asset rows are sorted exact asset,payload,sha1,sha256,size, with payload at
assets/packs/<sha256>.zip. Hash/content deduplicates while filename relations stay
explicit. Every local slot matches its asset SHA1; every row has exact blob coverage.
No extra blobs, missing local assets or automatic external downgrade. Only selected
instance references are covered; unreferenced/other-instance files are excluded.

Freeze small asset metadata/path/hash at preparation, stream ZIPs during snapshot
and verification. Never retain ZIP bytes in CapturedProvenance. Changed/deleted
pinned bytes refuse a complete outgoing snapshot; do not recapture new settings.
Native fallback freezes pack URL/hash pair only, allowing unrelated Paper property
rewrites. Restore original names with exact content; conflicting existing target
is refusal. Restoring assets does not grant admission or restore public transport.

## 4. Validation & Error Matrix

| Input/event | Result |
| --- | --- |
| Local asset missing, SHA1 mismatch or copy drift | Refuse complete protection/preflight |
| Remote-only URL | Preserve external requirement without download |
| Inactive-world local reference | Included in selected-instance coverage |
| Same-name publication with different bytes | Refuse overwrite |
| Link planted after HTTP startup | Request refuses |
| Different owned directory/prefix override | Migration refusal before sidecars |
| Native URL with omitted hash | Preserve external strings; no managed validation |
| New unrelated immutable pack | Does not change captured generation inventory |

## 5. Good / Base / Bad Cases

- Base: no policy retains native behavior and explicit external coverage.
- Good: default A and inactive-world B are saved once per content; remote C remains external.
- Bad: move packs outside instance and claim backup without asset references.
- Bad: derive URL prefix from physical directory basename.

## 6. Tests Required

Strict asset/URL/schema/alias checks; all-world/dedup/external/native-fallback
inventory; streaming bounded memory; frozen generation races; immutable publisher
interruption/idempotence; GET/HEAD request-time links and traversal; fixed scene
root/prefix; source-loss reconstruction and hash-consistent metadata tampering.

## 7. Wrong vs Correct

Wrong: overwrite pack-a.zip while a generation or client still references it.
Correct: publish a new immutable name and select it in a later stopped deployment
configuration; retain the prior file for old generation protection.
