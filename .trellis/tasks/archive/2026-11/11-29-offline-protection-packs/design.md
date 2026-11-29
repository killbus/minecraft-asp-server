# Offline protection and packs: child design

The authoritative contract is the parent
[integrated design](../11-29-deployment-operation-boundaries/design.md), sections
2-6 and 9-10. This child owns its implementation and corresponding spec changes.
Research: admission-backup.md and resource-packs.md in the parent research folder.

## Components and boundaries

- Add distinct archival AdmissionObservation; keep affirmative runtime Admission.
  Pure derived-state verification must work without current-host paths/environment.
- Centralize asset grammar, settings-to-slot inventory, root isolation, immutable
  inventory and streamed safe file access. Settings projection still consumes only
  URL/SHA1; asset is protection/publication metadata.
- Extend snapshot envelope with assets and required observation/packs provenance;
  bind exact recovery2 and native-fallback metadata to captured pack fields, with
  permissive native empty/hash/last-key rules retained. Keep pack
  payloads out of owner-lifetime in-memory source bytes.
- Reserve public/packs in catalog topology; use same fixed root/prefix for owned
  serving, scene preflight, publication and backups. Foreign --packs stays explicit.
- Add offline pack publication under existing deployment ownership, no second
  lock system or overwrite; request-time HTTP validates the opened file.
- Freeze historical layout4 validators/fixtures before changing core grammar.
  Standalone history never imports live policy or core modules.

## Compatibility and recovery

Settings schema1 accepts optional asset; catalog2/admission2 unchanged. New layout5
and recovery2 do not reinterpret old snapshots. Historical copies remain untouched.
Migration copies instance pack bytes with original immutable name and annotates
settings only after hash/URL correspondence; retain the old copy until verification.
Actual URL-prefix mismatch needs an explicit transition, not a guessed rename.

All pack/publication/admission observation writes preserve private checkpoint and
completion-last practices. Snapshot restore remains explicit; source-loss tests
reconstruct a selected-only deployment and preserve full catalog as evidence.
