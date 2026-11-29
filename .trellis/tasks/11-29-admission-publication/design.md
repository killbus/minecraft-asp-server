# Admission publication: child design

Parent [integrated design](../11-29-deployment-operation-boundaries/design.md)
sections 2,3,7,9 are authoritative. Use research/admission-backup.md for current
source anchors and the tested manual migration transaction.

## Commands and trust

`admission.py prepare INSTANCE --review-input FILE --output NEW_BUNDLE` produces
a private candidate and exact source/report manifest. `admission.py publish
INSTANCE --bundle BUNDLE --reviewed-sha256 DIGEST` installs that reviewed candidate
only. The digest binds complete bundle membership and bytes, not a fresh source
hash calculated at publication. Bundle schema must use exact keys, bounded reads,
portable safe relative members and no payload outside its manifest.

Native observations identify tested platforms and descriptor/runtime/config-lock
hashes. Each platform must correspond to target source; reviewer statements explain
temporary native-test entry/settings differences. Ten category reports may be
combined across platforms but the mapping must be explicit. Tooling validates
structure and provenance; human review judges real gameplay evidence. It must not
infer report success from prose or turn harness pending checks into pass.

Use the exact parent section 7 review-input/bundle schemas. Extend the harness
output with version and actual collected platform, and reject a Linux observation
for a Windows claim even if its input label says Windows. Reviewed original reports
are explicitly staged into target profile evidence paths before prepare; verify
their exact hashes/copy equality. Publish installs no reports. Retained reviewed
import bytes in the bundle remove any requirement to revisit the native scratch
host at publish time; target reports/sources must still be unchanged.

## Publication transaction

Hold deployment then selected-root leases; prove exited owner/child and valid
registration. Recheck catalog/settings/profile/locks/templates/reports and original
admission presence/bytes. Preserve original in the private bundle checkpoint,
atomically replace candidate, validate exact target/platform and recheck sources.
Rollback restores original bytes/absence only if active record is still the
candidate written by this transaction. Preserve failed checkpoint for inspection.
Use existing durable private-write and Windows/POSIX replacement mechanics.

Runtime schema2 and normal preflight remain unchanged; no new production bypass.
Admission1 migration recipe stays a separate explicit reviewed history operation.
