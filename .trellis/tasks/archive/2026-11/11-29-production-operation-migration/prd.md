# Production operation-boundary migration

User requested production migration after the reviewed Linux/Windows delivery.
This is execution of the already approved rollout design, not a new product design.

## Goal

The stopped production deployment uses release `1b74e18`, persistent Python
selection and deployment-owned resource-pack storage, with verified protection
and rollback evidence. Existing instance identity, saves, effective pack selection,
native configuration and historical backups remain intact.

## Acceptance

- Verify the real host, clean tracked checkout, stopped owner/child, installed
  profile/runtime and existing private checkpoint before changing deployment.
- Fast-forward only from the observed old release to the pinned reviewed release.
- Select the verified existing external Python through `settings/python.path`.
- Publish the exact existing ZIP under its existing name in `public/packs` and
  preserve the old copy. Add `asset` only to already-enabled matching policy slots;
  do not enable null slots or reinterpret unreferenced assets as backup coverage.
- Verify native configuration, runtime, identity and source bytes after migration.
- With adequate capacity, produce and independently verify a layout5 offline
  backup using the configured policy. Record real coverage and missing admission.
- Exercise isolated loopback pack HTTP without starting Minecraft or sidecars.
- Retain a verified incremental rollback checkpoint and sanitized delivery report.

Production startup, admission fabrication/publication, native gameplay testing,
world conversion, historical deletion and unrelated local edits are excluded.

## Initial observation

The deployment is stopped on `e2c0cca`; tracked files are clean and the existing
untracked probe remains. Approximately 3 GiB is free on the root filesystem and
577 GiB on the mirror filesystem. Previous full checkpoint exists. Actual paths
and private hashes are recorded only in ignored maintenance evidence.

## Completion

All acceptance items passed on 2026-11-29. The pinned release is installed,
persistent Python and immutable pack publication work, and both configured
layout5 snapshots independently verify. Native inputs remain unchanged and the
deployment remains stopped with admission absent. Independent review has no
unresolved findings; see `research/delivery.md` and `research/rollout-review.md`.
The private recovery checkpoint also retains the final verification evidence.
