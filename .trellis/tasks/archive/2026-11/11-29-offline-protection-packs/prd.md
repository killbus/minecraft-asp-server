# Protect unadmitted instances and deployment resource packs

Status: implementation and Linux/Windows validation complete. Parent: `11-29-deployment-operation-boundaries`.

## Goal and value

Protect a safely stopped, declared instance before native admission and include
its explicitly owned public packs in recovery evidence. Independent HTTP serving
uses the deployment store through instance switches.

## Scope and requirements

Own parent R1-R3,R5,R6,R8 and primary AC1-AC3,AC5,AC6. Preserve strict production
admission and all existing ownership/source/runtime prerequisites. Offline backup
retains safe missing/invalid/stale admission observations, exact raw/report bytes
and negative states. Unsafe references, unreadable inputs or drift still refuse.

Use one layout5/recovery2 transition for admission observations and streamed local
packs. Core handles only current layout; standalone stdlib history handles frozen
layout4 semantics. Historical snapshots remain untouched and receive no current
retention credit.

The deployment owns public/packs. Settings explicitly select local assets or
external references; all selected-instance worlds/default are covered. Publish
immutable ZIP names offline and serve safe files on every request at /packs/.
Do not infer local ownership from a URL or copy other-instance/unreferenced assets.

## Acceptance

1. Safe absent/malformed/stale/platform-unadmitted admission can be archived and
   verified truthfully, with absent versus empty states distinct. Formal startup
   still refuses; observation tampering and unsafe/drifting sources refuse.
2. Snapshot captures referenced default and inactive-world local assets once per
   unique content, streams large files, reports external dependencies, and rejects
   missing/corrupt local bytes. Frozen generations retain exact source inventory.
3. Immutable publisher is idempotent for identical content and refuses overwrite;
   HTTP blocks traversal, listings, linked/hardlinked files and staging at request
   time, including files changed after startup.
4. Real source-loss reconstruction restores selected inputs, raw admission state
   and original pack filenames from the archive with no hidden source access.
5. Current verifier and standalone historical verifier accept only their intended
   layouts; fixed layout4 semantic tampering is refused after migration to history.
6. Focused Linux/Windows suites and independent check pass; docs/specs describe
   precise coverage and remaining external/runtime prerequisites.

## Exclusions and ordering

No admission publisher, Python wrapper redesign, arbitrary damaged-tree salvage,
pack builder/GC/downloads, automatic restore or production rollout. This child is
first: it supplies source/report/pack contracts for admission publication. Finish
scene edits before Python child takes ownership of the same scripts.
