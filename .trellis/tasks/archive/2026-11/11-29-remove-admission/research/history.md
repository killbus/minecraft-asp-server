# Standalone historical layout5 verification

Implemented in `scripts/legacy_backup.py`, retaining standalone stdlib-only,
explicit-path, read-only operation. Flat/layout2/3/4 rules remain unchanged;
layout5 is historical and layout6 is explicitly refused with current-tool guidance.
Core does not import these validators.

Layout5-only pure routines are frozen from `f5c2dec` (product `0b7a5d5`), reusing
identical frozen layout4 path/catalog primitives, runtime/profile/config/input,
admission-shape and tooling helpers. Added observation recomputation, recovery2
and publication-store binding, local/external/native pack slot derivation,
archived Java Properties decoding and streamed exact asset verification.
No recorded path or environment source is accessed. Optional raw/report states
remain truthful for both offline and generation snapshots. Report/raw limits,
aliases, report exclusions, payload deduplication, exact provenance/assets and
directory coverage remain enforced. Existing legacy layout4 settings grammar
remains frozen; layout5 separately accepts local assets and normalizes uppercase
raw settings SHA1 while requiring canonical lowercase manifest digests.

Added independent immutable synthetic `tests/fixtures/legacy-layout5`, with a
deterministic ZIP and synthetic source/report/tooling bytes. It has no production
data or actual gameplay claims. The fixture and tests never import current core
capture helpers. The ZIP appears in `git ls-files --others --exclude-standard`.

Tests/checks:

- Windows CPython 3.14 validation venv: `python -B -m unittest
  tests.test_legacy_backup tests.test_legacy_layout4 tests.test_legacy_layout5 -v`:
  47 tests, PASS, 1 platform skip (POSIX case aliases), 54.581 seconds.
- Final native-properties-directory guard and negative added after the full
  suite loaded; reran `tests.test_legacy_layout5`: 8 tests PASS, 23.072 seconds.
- Reviewer requested preservation of allocation-time record/report budgets;
  added bounded layout5 provenance reads (stat before open and streaming growth
  check, total remaining report budget), keeping other formats' read unchanged.
  Final `tests.test_legacy_layout5`: 9 tests PASS, 21.973 seconds. Low-limit spies
  prove oversized record and exhausted total budget refuse before payload read.
- Included absent, malformed/unsupported, schema-invalid, stale source/report,
  missing/empty and other-platform variants for generation/offline; cross-host
  lexical paths; coherent metadata/hash tampering; report/raw limits; native
  Properties escapes/continuations; local pack corruption/membership; standalone
  imports/read-only/source-path checks; existing real Windows junction coverage.
- AST/compile checks and scoped `git diff --check` passed; original LF preserved.
- Independent reviewer spotted raw uppercase SHA1 regression; fixed and covered
  before final verification. Existing unsupported-version tests now use layout6.

Final product SHA256:
`b6aaee755de7d5e93b662cd9f1d0a81fa245a6fbd52bfc5b78f4704e12726c22`
(`scripts/legacy_backup.py`). Final layout5 test SHA256:
`2dc8dd1098e58f0bea22db055dae73e7fd83a52c49dffdbec1d13ca462c99160`.
Linux verification and production delivery are coordinated by the parent task.
No Git mutations, production operations, restoration or old-archive edits were
performed by this implementation worker.
