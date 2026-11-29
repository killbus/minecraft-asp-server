# Frozen layout4 fixture

This synthetic snapshot was captured and verified with the unmodified layout4
producer/validator from commit `e2c0cca965cb4ac4c3958aa512e264dd29cc15dc` before
core moved to layout5. The fixture is data, never runtime admission or gameplay
acceptance evidence. Tests copy these exact bytes and do not use current core to
produce historical archives.

The catalog declares two instances and selects `alpha`; the archived binding uses
the deliberately nonexistent POSIX root `/removed/layout4-deployment`. It contains
a single native marker, unresolved `env:UNRESOLVED` input, one template, a deduplicated
CRLF admission report, and an external pack descriptor with the original exact
`url`/`sha1` grammar. Native runtime and tooling source bytes remain external. The
tooling inventory identifies synthetic source stubs, not the repository checkout.

`.gitattributes` prevents Git line-ending conversion inside the snapshot. The
`manifest.sha256` and `snapshot.json` source digests must remain unchanged unless
deliberately creating a distinct historical fixture with the frozen validator.

`tests/test_legacy_layout4.py` independently copies this fixture, exercises POSIX
and Windows recorded paths, and recomputes outer checksums after semantic
tampering to prove that hash verification alone cannot accept damaged evidence.
