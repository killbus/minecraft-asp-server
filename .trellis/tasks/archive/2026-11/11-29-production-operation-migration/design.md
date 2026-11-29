# Approved rollout application

Follow section 9 of the archived `deployment-operation-boundaries/design.md` and
the current `docs/INSTANCE-SOP.md`. Keep one stopped instance and no production
JVM. Revalidate actual private policy before proposing exact settings edits.

Use deployment then canonical-root leases for source/checkpoint mutations. Verify
the previous full checkpoint against current native payload; preserve changed
inputs and old operational sources in a small private incremental checkpoint.
Retain byte manifests and source mapping without printing secret contents.

Use the supported immutable publisher for existing packs. An unreferenced pack
can be published and explicitly preserved in the rollback checkpoint; do not
silently enable it or claim the current selected-instance snapshot includes it.
Only an `asset` annotation preserving URL/SHA1 is permitted without native apply.

Source replacement is a pinned fast-forward. Each fresh Python maintenance stage
imports only its corresponding release. Backup and publication acquire their own
normal leases; do not invoke a locking CLI while holding conflicting outer locks.
Verify the final snapshot using its matching verifier. Capacity checks account
for native payload, referenced assets, staging and a free-space reserve before
snapshot creation; never prune old history to make room.

Rollback is explicit source and local-input restoration from retained evidence,
while stopped. Do not overlay identity/control, restore world data, or erase new
layout5 evidence. Failures preserve checkpoints and leave the instance stopped.
