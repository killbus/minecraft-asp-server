# Remove admission from normal operation

The user approved deletion of admission and clarified this is a simple task:
there is no formal acceptance workflow or replacement report requirement.
Use one bounded implementation/check cycle, without new design approval gates.

## Behavior and boundary

- Normal instance selection, preflight, startup, switch, backup and recovery
  capture never read, resolve, validate, report or depend on admission.json or
  its referenced reports. Missing, malformed, unreadable or linked old admission
  outside required source/data files cannot interfere with ordinary operation.
- Remove publication/prepare workflows, live admission models/paths/validators,
  acceptance status output and mandatory/manual acceptance documentation. Keep
  useful automated tests; remove synthetic approval/report ceremony from the
  disposable native test harness or retire that optional harness if it only
  exists to generate admission. No new acceptance-report subsystem.
- Preserve automatic catalog/profile/template/runtime/save/Java/registration,
  lease/process/listener/readiness checks and backup recovery inputs, packs,
  tooling identity, source drift, exact membership and archive integrity.
- New snapshots use layout6, omitting admission/observation/report provenance
  and admission fields in recovery binding. Do not relabel old layout5 bytes or
  manufacture absent observations. Current inventory manages only layout6;
  old snapshots stay untouched and receive no freshness or pruning credit.
- Extend the existing explicit read-only standalone legacy_backup.py to verify
  historical layout5 with its frozen semantics, alongside flat/layout2/3/4.
  Core must not import historical parsers. Preserve old archive verification,
  including status/report/asset integrity, without consulting live report paths.
- Existing deployment files and historical backups are not deleted. No native
  config apply or settings migration is needed. Update current docs/specs;
  archived tasks remain historical.

## Implementation ownership and checks

Core implementation: runtime context/capture/recovery/CLI/utilities and affected
tests. Historical implementation: legacy_backup.py and standalone history tests.
Parent: docs/specs, delivery coordination. Work in the isolated task worktree;
preserve unrelated main edits. Do not add new configuration switches/frameworks.

Regression checks must demonstrate normal preparation and generation/offline
backups ignore retired admission paths, new archives contain no admission claims,
bad real runtime/config/save/ownership still refuse, historical layout5 validates
without core imports and rejects coherent tampering. Run focused Windows/Linux
tests and independent review. Prior tested behavior need not be exhaustively
retested unless changed. Deliver through main/push under existing authorization;
production code update only if stopped, with read-only preflight and preserved
data/settings/history. Never automatically start or stop the production game.
