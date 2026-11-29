# Research: Deployment-owned resource-pack publication and recovery

- Query: Define the smallest complete pack ownership, serving, references, backup, and migration contract after the operator rejected tunnel-owned `~/asp-frpcs/packs`.
- Scope: internal; planning only, no production access or product changes.
- Date: 2026-11-29

## Findings

### Files and observed contracts

| File / anchor | Evidence and implication |
| --- | --- |
| `scripts/host_settings.py:50` | A policy has exactly `default` and `worlds`. A non-null descriptor has exactly `url` and `sha1`. There is currently no declaration connecting a URL to local bytes. |
| `scripts/host_settings.py:23` | URLs must use HTTPS, or loopback HTTP; credentials/control characters/placeholders refuse. SHA-1 is normalized to lowercase. These are client download coordinates, not trustworthy filesystem paths. |
| `scripts/select_resource_pack.py:182`, `:202` | Selected settings supply the policy. The named world overrides the default, including explicit null. Without policy, canonical native properties remain authoritative. |
| `scripts/select_resource_pack.py:203` | Only projected resource-pack URL/SHA-1/ID/deprecated hash change. Canonical properties are preserved. A local-asset annotation must not become a native Minecraft property. |
| `scripts/serve_packs.py:26` | Serving requires an explicit directory outside every declared instance, source/control root and backup base. It scans paths initially but `checked_path` alone does not refuse all hardlinks/special files. |
| `scripts/serve_packs.py:46`, `:53` | `SimpleHTTPRequestHandler` strips the URL prefix and then serves current filesystem paths. Startup validation alone cannot prevent a later symlink replacement. Root directory listing is currently allowed. |
| `scripts/scenes/frpc-shared-tcp.sh:172`, `:226` | Owned serving defaults to `server/packs`, repository-relative. This conflicts with the later instance-directory prohibition. |
| `scripts/scenes/frpc-shared-tcp.sh:1424` | Owned mode derives URL prefix from the directory basename. Moving a storage directory can therefore change URLs unnecessarily. |
| `scripts/scenes/frpc-shared-tcp.sh:1478`, `scripts/check_scene.py:45` | Scene preflight validates the owned directory before tmux/sidecars, but does not prove that a selected URL maps to a present local ZIP with its declared SHA-1. |
| `scripts/instance_context.py:413`, `:450` | Catalog2 owns instance coordinates and backup destinations. `protected_paths` does not currently reserve a deployment publication directory; backup targets therefore need a new overlap check against that directory. |
| `scripts/instance_backup.py:378` | Native data inventory captures top-level saves, named root files, config and plugin data. A top-level `packs/` folder is not captured unless it is itself a native save, which is unrelated to its intended role. |
| `scripts/instance_backup.py:137`, `:205` | Provenance is frozen as in-memory bytes at prepare/capture time. Putting large ZIPs into `CapturedProvenance.files` would retain their full size for the owner lifetime. |
| `scripts/instance_backup.py:459`, `:503`, `:579` | Layout4 has an exact envelope and current-only validation. Payload copying is hashed, completion-last, source-rechecked and private. A new asset tree is a schema change. |
| `scripts/backup_recovery.py:26`, `:304`, `:317` | Resource packs are always `conditional-external`, referencing settings. Recovery scope is selected-instance even though full catalog declarations are saved. |
| `scripts/backup_recovery.py:394` | Current summary counts non-null declarations only; it has no byte inventory or proof of asset availability. |
| `scripts/safe_paths.py:13`, `:40` | Existing lexical ancestor and tree validators can be reused, including links/junctions/hardlinks/special-file refusal. |
| `.gitignore:1`, `:15` | Instance and settings data are ignored; publication content has no current ignore rule. |
| `tests/test_resource_pack_selection.py:245` | Strict settings tests already cover inactive-world malformed policy, duplicates, null overrides, URL syntax and hash errors. |
| `tests/test_serve_packs.py:44` | HTTP prefix, root refusal, traversal and HEAD tests are available; one test currently requires listing and will deliberately change. |
| `tests/test_frpc_shared_tcp_scene.py:443` | Scene tests assert the shared ACL/backend and owned server use one prefix and port, with packs before JVM. |
| `tests/test_backup_recovery.py:36`, `:100` | Synthetic ordinary-profile fixture and source-loss reconstruction are the right seams for selected-only pack restoration. |
| `docs/SINGLE-WORLD-SOP.md:241`, `:338` | Current docs recommend `public-packs`, prefix-by-basename and separately retained pack sources/hashes; these must converge with the new contract. |
| `docs/ASP-SOP.md:1429`, `docs/INSTANCE-SOP.md:520` | Documentation still mixes old `server/packs` behavior and new prohibition. All operator docs must be updated together. |

### One recommendation

Keep one small deployment publication store, not a separate asset platform:

1. Owned local serving always reads `<repository>/public/packs` at `/packs/`.
2. Instance settings select a URL and SHA-1 exactly as today; an optional `asset` filename explicitly says the bytes are deployment-owned and must be protected.
3. Each selected-instance snapshot saves all local assets referenced by that instance's entire pack policy, including inactive worlds and the default, once per unique content. It records all remote-only declarations truthfully as external requirements.
4. Published names are immutable. A small publisher copies complete ZIPs into the publication store without overwriting an existing different file. No packaging/build engine, downloads, garbage collection, CDN abstraction, automatic restore, or pack conversion is introduced.

The fixed directory is appropriate because the currently approved requirement has one deployment-owned store. Retire `MUX_PACKS_DIR` as an alternate source for owned serving: either reject a nonempty value with migration guidance, or accept only a canonical-equal value during a documented transition. The implementation must choose one of these exact behaviors; rejecting all nonempty values is simplest. `serve_packs.py --directory` may be retained only as an equality assertion in declared-deployment mode, not an independently authoritative location. Default invocation must not need it.

`--packs HOST:PORT` continues to describe an externally managed HTTP backend and retains `MUX_PACKS_PREFIX`. That route is not evidence that this tool owns or has backed up its files. With `--serve-packs`, prefix is fixed `/packs/`; a conflicting `MUX_PACKS_PREFIX` refuses. A future genuine alternate owned directory requirement should add one catalog field used by serving, publishing, startup and backup, never an environment-only override.

Reserve the canonical publication directory in catalog layout validation, backup-target overlap checks, evidence exclusions and candidate isolation checks. It remains outside all instance, profile/settings, control and backup trees. Ignore `/public/packs/` in Git; track only examples and the contract outside the live asset folder. Do not create the directory as a side effect of read-only check/startup. Publisher or explicit deployment preparation creates it.

### Minimal local-reference grammar and URL relation

Proposed descriptor forms:

```json
{"url":"https://assets.example.com/packs/pack-a.zip","sha1":"<40 hex>","asset":"pack-a.zip"}
```

```json
{"url":"https://cdn.example.com/remote.zip","sha1":"<40 hex>"}
```

`asset` is optional but, if present, is one flat filename, not a path or URL. Require a nonempty ASCII portable ZIP basename, for example `[A-Za-z0-9][A-Za-z0-9._-]*\.zip`, with a bounded length (recommend 128 bytes), no `..` substring, no Windows device stem, no casefold aliases and no trailing dots/spaces. Do not accept separators, `%` escapes, query/fragment delimiters, environment references or absolute paths. Reuse shared path safety in addition to syntax validation. One level is enough for current packs and avoids URL decoding/path normalization ambiguities.

For an `asset` descriptor, parsed URL path must be exactly `/packs/` plus that literal filename, with no query or fragment. Keep existing HTTPS/loopback-HTTP and no-credentials restrictions. URL host/port remain operator-owned coordinates; multiple entry names may point to the same file. A matching path is not proof that DNS/TLS/frp is functional: native acceptance still supplies that evidence.

For a descriptor without `asset`, preserve current URL behavior and classify it as external, even if its URL happens to have `/packs/a.zip` and a same-named local file exists. Do not guess by hostname, basename or content. No implicit network request occurs during backup or validation.

Settings `schema_version: 1` can accept this additive optional descriptor key without changing catalog2. The *archive* version must nevertheless change because layout4 explicitly imports the old settings grammar and fixes all packs as external. Old archive semantics must be frozen independently of the new operational decoder.

### Inventory and lifetime

Build a pure, deterministic inventory from the selected settings bytes:

- Keep one entry for `default` and each sorted `worlds.<name>` slot, including `none`, `local` and `external` classifications. The selected active world is recorded separately; it is not the backup coverage limit.
- Local entries retain the declared URL and SHA-1, asset basename, actual byte length, SHA-256, and archive payload reference. These may be private metadata; CLI summary shows counts/status only, not URLs.
- A single asset may serve several worlds or instances. Deduplicate content within a snapshot by SHA-256; preserve each filename-to-content and policy-slot relation. Every local slot must match its actual SHA-1, size and SHA-256.
- Conflicting declarations for the same local filename refuse. A local declared asset that is missing, linked, unreadable, changed or has a wrong SHA-1 must not silently become external or absent.
- Without `resource_packs`, inventory the effective canonical native pack URL/hash from captured `data/server.properties` as `native-external` (or `none` if empty), keeping existing native fallback behavior. An unresolved settings environment reference is not a license to read secret values. Native bytes are already private snapshot data. No local ownership can be inferred in this fallback; operators migrate to policy plus `asset` for managed protection.
- Full `deployment.json` describes other instances, but only selected settings/profile/native data and selected policy assets are captured. Other instances' private settings are not read merely to populate this snapshot. Restore instructions must not claim the full deployment is covered.

Prefer selective asset capture over copying the entire published directory. This keeps an instance backup scoped to its complete recoverable configuration, avoids repeatedly copying unrelated retained releases, and avoids claiming coverage of another instance solely because its ZIP happens to be present. Unreferenced publication files remain outside this selected-instance backup; retention/GC is deliberately absent, and operators may retain another snapshot that references them. This exclusion must be explicit.

Freeze the local inventory at generation preparation, including expected hashes and safe source observations. Stream ZIPs to an `assets/` archive tree; do not store complete ZIP bytes in `CapturedProvenance.files`. At backup, copy the pinned content and verify before/after file identity, size, digest and membership. Do not silently recapture changed files from the current policy during an outgoing generation backup. Different/unavailable pinned bytes cause incomplete snapshot refusal. Supported publication is append-only, so normal new names do not invalidate a generation. Mutation/removal of a pinned published asset is an operator error, not a new permission to read different bytes. A bounded implementation can spool frozen assets privately if the broader design requires surviving arbitrary out-of-band deletion, but it must account for disk cost and lifecycle explicitly; this is not needed to deliver append-only publication.

Missing/invalid admission should no longer prevent native-data protection, but that change must not turn missing explicitly owned asset bytes into a falsely complete recovery claim. Under the recommended contract a complete pack-containing snapshot still requires its declared local bytes. If the parent wants partial protection despite missing assets, it needs a separate explicit incomplete-recovery state and verifier semantics; silently degrading is not acceptable.

### Publication and HTTP safety

A minimal `publish_pack.py SOURCE [--name BASENAME]` can use a content-hash ZIP name by default, and permit an explicit portable name for migration. Output the exact chosen filename, SHA-1/SHA-256 and a descriptor template requiring the operator's public host. It must not edit private settings or claim gameplay compatibility.

Publication checks the source is a safe regular file, streams to staging outside the HTTP-visible directory, computes hashes, completes and syncs the file, then publishes under an exclusive destination operation while holding the deployment publication serialization boundary. An existing same-name same-content file is an idempotent success; same name with different content refuses. No overwrite, live deletion, symlink or hardlink publishing. If using the existing deployment lease, document publication as an offline operation while lifecycle owner is stopped; this avoids inventing another independent lock domain for this task. Existing scene/HTTP service may remain up because publication itself is append-only. Do not hold pack bytes in memory, and do not add ZIP extraction or builder behavior.

The HTTP handler should only serve safe flat `.zip` filenames under `/packs/`, with GET/HEAD and no directory listing. It must validate the requested path and opened regular-file identity on **each request**, not merely at startup. Refuse URL-encoded separators/dot traversal, links/junctions/hardlinks/special files and files substituted after initial directory validation. Opening and then checking the same descriptor prevents a later rename from making the handler follow a replaced path; retain ancestor safety checks. A staged partial is never requestable. Shell scene and direct serving should use the same validated directory/prefix result.

This change deliberately tightens `tests/test_serve_packs.py`'s current directory-listing expectation. Preserving arbitrary static-file serving is not necessary for the pack contract.

### Snapshot schema and restoration

Use the parent's new snapshot version for both admission-state and pack evolution; do not create a second independent version transition. A practical shape is a small `provenance/packs.json` inventory plus streamed `assets/packs/<sha256>.zip` blobs. The exact inventory schema belongs in design, with required exact keys, sorted records, file sizes, SHA-1/SHA-256 and no undeclared blob/slot coverage.

The independent verifier must check:

1. All slot classifications derive from archived selected settings and, for fallback, captured canonical native properties.
2. Each local descriptor path/URL relation, content hash and length matches exactly one blob; deduplicated blobs have no missing or surplus entries.
3. Archive manifest/envelope and `recovery.json` explicitly identify locally captured vs remaining external packs.
4. No current host path, mounted disk, URL or environment value is consulted.

`scope: selected-instance` remains correct. Source-loss recovery reconstructs selected profile/settings/native data, publishes local ZIP bytes under their original recorded basenames in the new deployment store, and preserves full catalog only as evidence. A selected-only working catalog may be derived separately as today. A pre-existing same-name different-hash target is a restore conflict, not an overwrite opportunity. Restoring files does not restore DNS, TLS, frp, endpoint availability or runtime admission.

Current-only core inventory must stop counting/pruning historical layout4 under the new version. Extend the standalone legacy verifier with a frozen layout4 contract (including its old settings grammar) rather than making old archives accept the new `asset` semantics. No rewriting historical snapshots.

### Offline migration of current `instances/main/packs`

The task's production facts are a starting point, not a fresh observation. Migration must re-inventory current files and settings under deployment-then-root leases after proving owner/JVM exit.

1. Preserve exact private settings and old pack files in the verified rollout checkpoint. Compute regular-file identity/size/SHA-1/SHA-256; reject links/aliases and source drift.
2. For each explicitly reviewed local URL, preserve the original filename and exact ZIP bytes in `public/packs`. For current `/packs/pack-a.zip`, copying the same basename to the new directory retains the public URL and client cache identity. Do not rename this existing asset to a hash name merely for convention.
3. Add `asset: "pack-a.zip"` only after proving that copied bytes match the policy's existing SHA-1 and that URL path is exactly `/packs/pack-a.zip`. Do not infer ownership for unrelated external descriptors.
4. Review null/default/all named-world slots, not only active `trials`. Deduplicate one actual file serving multiple slots. No `apply_config.py` is needed solely for this annotation because native projection still consumes unchanged URL/SHA-1.
5. Read-only checks confirm owned serving/preflight path resolution and current metadata. An isolated loopback HTTP check can prove same URL path/body/hash without starting Minecraft or claiming public/native acceptance. Verify a new complete snapshot includes the bytes and its source-loss test can reconstruct them.
6. Retain old `instances/main/packs` until new serving/recovery evidence is accepted and a deliberate cleanup is authorized. Do not move/delete it during the initial copy. Rollback restores old settings/tooling from the checkpoint and leaves the additional immutable public file harmlessly present.

If an actual existing URL prefix is `/public-packs/` or another prefix, the new fixed `/packs/` contract cannot preserve it by just copying files. Do not silently change that URL: report the actual mismatch and require a planned URL/settings transition or explicit temporary external-backend route. Current summarized production URL suggests `/packs/`, but this research did not reread private production settings.

### Acceptance tests

1. Default direct server and scene read `ROOT/public/packs` from any caller cwd; owned ACL and backend use `/packs/`; a basename/storage change cannot implicitly alter the URL. No `MUX_PACKS_DIR` is needed. Retired/conflicting overrides produce useful pre-sidecar refusal.
2. Null, default inheritance, named overrides and native fallback preserve current selection behavior. Optional local asset grammar is strict. A descriptor URL cannot declare a different filename, query, fragment, encoded traversal or foreign prefix.
3. Test a selected instance with default local A, inactive-world local B, two slots sharing A and one external C. The snapshot captures precisely A+B once per unique content and records C as external. Changing active world does not shrink backup coverage.
4. Another declared instance references D; selected-only backup does not claim D or read that instance's settings as captured evidence. An unreferenced published E is excluded and documented. Full catalog remains evidence only.
5. Same-name identical publication is idempotent; different bytes refuse; interruption exposes no partial; default content name changes with bytes; existing legacy basename migration preserves URL and SHA-1.
6. HTTP requests after startup cannot serve a newly planted symlink/junction/hardlink, traversal or special file. HEAD matches GET metadata; unrelated paths, listing, staging files and encoded aliases refuse.
7. Backup rejects missing/corrupt/racing explicitly local assets, forbidden overlaps, source path changes and extra archive blobs. Owner-frozen assets do not change when another filename is published or settings later change; a replaced frozen asset cannot become a complete snapshot of new bytes.
8. Delete original selected settings/profile/native and local packs in a disposable fixture; reconstruct them using only snapshot plus separately stated external prerequisites. Verify original filename/content and reference mapping; admission still gates formal startup independently.
9. Validate historical layout4 under frozen rules with standalone legacy tooling, including a record without `asset`; newer schema is not accepted accidentally by historical validation. Current inventory/prune preserves old snapshots.
10. CLI counts/status do not leak URL query tokens, settings, native pack URLs, filesystem source paths or report contents. Large synthetic packs are streamed without owner memory proportional to payload size.

## Related Specs

- `.trellis/spec/backend/single-world-start.md`: pack selection/projection, all-save snapshots, immutable external-to-instance assets.
- `.trellis/spec/backend/frpc-scenes.md`: sidecar preflight/order, URL routing, explicit owned directory and basename-derived prefix to revise.
- `.trellis/spec/backend/instance-lifecycle.md`: deployment/root leases, frozen generation and selected-only lifecycle.
- `.trellis/spec/backend/deployment-backup.md`: layout4 provenance, conditional-external packs, current-only history, no automatic restore.
- `.trellis/spec/backend/config-bundle.md`: strict settings schema, PACK_URL ownership and native projection.

## External References

No external research was needed for these code-backed ownership and format decisions. Existing operator documentation references Paper properties and prior native pack observations, but this report makes no new client/version compatibility claim.

## Caveats / Not Found

- No supported resource-pack builder exists in current scripts, ordinary tracked paths or the bounded scratch filename search. Existing `.tmp/pack_probe.py` is a download/client diagnostic; `.tmp/remote-26.2-migration/inspect_pack.py` is inspection; neither is a pack build/publication API. Do not expand this task into a builder.
- No current code derives a reliable local pack inventory from URL-only descriptors. Directory relocation alone cannot close the backup gap.
- This research did not contact production or inspect private settings values. Current production file locations in the parent PRD must be verified during rollout; migration specifics must not be inferred from a URL basename alone.
- No genuinely unresolved product choice blocks the recommended fixed-root/explicit-reference contract. Implementation review must choose the exact retired override diagnostic and new archive schema. Supporting partial recovery despite missing owned pack bytes would be a distinct policy choice and must be explicit if requested.
