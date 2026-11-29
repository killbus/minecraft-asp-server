# Resource-pack implementation handoff

Date: 2026-11-29. Scope: the approved parent design sections 4-5. Product work
was restricted to the isolated deployment-operation-boundaries worktree; no
production access or native gameplay/runtime acceptance occurred.

## Implemented contracts

- `resource_pack_assets.py` centralizes the flat portable asset grammar, exact
  `/packs/<asset>` relation, case/digest conflicts, fixed store topology,
  safe regular-file streams, immutable generation metadata and pure archive
  reference validation. ZIP bytes are read in 1 MiB chunks, never held in
  `CapturedProvenance.files`.
- `host_settings.py` permits optional `asset` only on enabled descriptors.
  Native projection remains URL/SHA1 only. All default/world slots are captured;
  URL-only policy and native fallback remain explicitly external. The existing
  Java Properties parser is used unchanged, retaining its ordinary syntax rules
  and last-value semantics; only the parsed pack pair enters the inventory.
- `instance_context.py` reserves `public/packs` against catalog source/data/
  control declarations and backup targets. Store validation skips only that exact
  sentinel and retains every other protected overlap check. Admission evidence
  inherits the reserved-root exclusion via the existing protected paths.
- `publish_pack.py` holds the existing deployment lease and all declared root
  leases, checks owner/launch evidence and foreign Paper absence, streams a safe
  source to a private temporary outside the served directory, rechecks it, and
  publishes with Linux renameat2(RENAME_NOREPLACE) or Windows MoveFileExW with
  WRITE_THROUGH and without replacement. Same bytes are idempotent; different
  bytes never overwrite. It fsyncs both POSIX rename directories, checks the
  resulting file, and cleans up only its own unchanged staging file. There is no
  download, extraction, builder, settings edit or GC.
- `serve_packs.py` defaults to the fixed store and fixed prefix. Startup tree
  validation is retained; every GET/HEAD checks flat spelling, case aliases,
  ancestor safety, regular-file type, link count and opened-file identity.
  Listings, staging, query/encoded aliases, links and special files refuse.
  HTTP/1.0 behavior remains unchanged.
- `frpc-shared-tcp.sh` fixes owned root/prefix to repository/public/packs and
  /packs/. MUX_PACKS_DIR can only assert canonical equality; a differing value
  refuses before sidecars. Foreign --packs keeps its prefix contract.
- `/public/packs/` is ignored. Existing focused fixtures now use the approved
  directory; no native evidence was changed or invented.

## Core integration API

```text
derive_slots(settings, native_properties_bytes) -> list[slot]
capture_assets(repository, settings, native_properties_bytes) -> PackInventory
PackInventory.metadata: immutable JSON bytes
PackInventory.document: fresh decoded dict on each access
PackInventory.assets: tuple[FrozenAsset]
FrozenAsset: asset, path, sha1, sha256, size, identity; payload property
recheck_assets(inventory) -> None
copy_assets(inventory, snapshot_root) -> None
validate_pack_manifest(document, settings, native_properties_bytes) -> None
verify_pack_payloads(snapshot_root, document) -> None
```

Copy creates private assets/packs even when empty, deduplicates blobs by SHA256,
and checks every pinned source including duplicate content under another name.
Pure metadata validation precedes payload verification; verification requires
exact assets/packs membership and streamed hash/size equality. The core agent
owns archive versioning, native-pair comparison against frozen generation,
selected-source loss reconstruction, snapshot publication and retention.

## Validation completed on Windows

Interpreter: CPython 3.14 with existing isolated PyYAML 6.0.3 dependencies;
Git Bash was used for shell fixtures/syntax. No dependency installation occurred.

1. Initial combined pack selection/HTTP/scenes run: 141 tests, one fixture-only
   mock error and one POSIX-only skip. The mock incorrectly intercepted catalog
   JSON reads; it was narrowed to ZIP content without weakening the assertion.
2. Focused rerun after that correction and fixed-root entrypoint updates:
   35 tests PASS, one POSIX FIFO skip. Includes default root, scene equality/
   conflicting overrides, publisher, frozen references and request-time safety.
3. Added actual destination-race, bounded-stream and root-symlink tests:
   16 tests PASS. HEAD Content-Length/content type/body semantics checked.
4. Final publisher source recheck change: all 14 asset tests PASS.
5. Python AST syntax, Bash syntax and scoped git diff --check PASS.

Linux renameat2 execution, FIFO HTTP and full child integration are pending the
parent's disposable Linux pass. No Windows/native gameplay claim is made.

## Ownership handoff and limits

Scene/check_scene/lifecycle ownership released to the Python child after the
35-test passing run; no lifecycle/check_scene edits were needed because core pack
capture already runs in startup preflight before sidecars/target interruption.
Tests in `test_frpc_scene_manifest.py` copy the new helper into isolated fixtures;
the Python child may add its resolver files there.

The HTTP service keeps an already-open safe descriptor if its pathname is
renamed during transmission, and closes on a detected stream/name change.
There is no lock against arbitrary out-of-band writes to pack bytes; supported
publication is immutable and snapshots refuse observed pinned-source drift.
Pack-store availability is not public DNS/TLS/client compatibility evidence.
