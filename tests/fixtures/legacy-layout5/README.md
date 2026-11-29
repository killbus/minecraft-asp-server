# Synthetic historical layout5 fixture

The timestamp directory is an immutable synthetic archive, derived from the
independent layout4 fixture and extended with layout5 recovery schema2,
observation schema1 and a small deterministic ZIP payload. It contains no
production source, secrets, actual save, runtime JAR or client test evidence.
The report text and tooling inventory are intentionally labelled synthetic.

Frozen producer contract: `f5c2dec` (product code `0b7a5d5`). Manifest SHA256:
`d7f1a01597feedf99228c5b4e48b630ad4c7a45ed531bfd743d7db37fd9ab654`.

Tests copy these bytes and mutate them without importing the current snapshot
producer. Archived source paths refer to a nonexistent deployment; verification
must only read the explicit snapshot. Variant cases preserve absent, malformed,
stale, missing/empty-report and other-platform observations, and recompute outer
hashes to test semantic validation rather than just checksum failures.
