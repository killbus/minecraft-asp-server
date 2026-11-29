# Frozen layout4 historical verification implementation

Date: 2026-11-29. Implementation ownership: `scripts/legacy_backup.py`, historical
tests and fixed fixture only. Working tree:
`.tmp/deployment-operation-boundaries`. No commits, production operations,
admission publication, JVM start or gameplay acceptance performed.

## Baseline and implementation

Pinned source revision `e2c0cca965cb4ac4c3958aa512e264dd29cc15dc` before current core
changes. Extracted the baseline checkout to ignored `.tmp/layout4-freeze/repository`
using `git archive`. Generated a synthetic layout4 snapshot with that checkout's
original producer and independently ran its original `verify_snapshot` before
adding it under `tests/fixtures/legacy-layout4/20261128-101530-123456`.

The fixed snapshot includes selected alpha/full alpha+beta catalog, exact source
locks/template, unresolved secret reference, admission2 with one deduplicated
CRLF report, synthetic native marker, original URL/SHA1-only pack descriptor,
tooling identity, and recovery1 binding to nonexistent `/removed/layout4-deployment`.
Nested `.gitattributes` disables text conversion for every snapshot byte; `git
check-attr` confirms the CRLF report has `text: unset`. Fixture README identifies
synthetic evidence and external prerequisites. No production settings/reports or
runtime bytes enter the fixture.

`legacy_backup.py` remains a single stdlib-only script and accepts flat/layout2/
layout3/layout4, refusing layout5 with current-verifier guidance. Existing safe
inventory/open/digest/drift checks still apply to all formats. Layout4 adds exact
provenance directory membership, required source membership, envelope-to-catalog
identity, and full frozen source/recovery semantic validation. Layout3 and older
opaque-source meaning is unchanged.

The frozen definitions are narrowly extracted pure functions/constants from
baseline recovery, runtime-lock, config-manifest, descriptor, endpoint, settings,
admission, policy and tooling validators. Each source group is labelled, names are
prefixed `_l4_`, and source formatting/comments are retained for auditability. No
current-module imports, original-host path reads, environment resolution, installs,
restores, lock creation or mutations are present. This necessarily duplicates
roughly 1,030 lines of historical contract in the standalone script; runtime code
does not import it. Unused instance IDs/tooling-files accessor were removed after
extraction. Semantic refusal is sanitized before reaching CLI, because some frozen
internal messages include archived user values.

## Verification evidence

On Windows CPython 3.14.0:

```text
python -B -m unittest tests.test_legacy_backup tests.test_legacy_layout4 -q
Ran 39 tests in 60.124s
OK (skipped=1)
```

The skip is the existing case-sensitive filesystem case. Existing Windows real
junction, hardlink and changed-tree/open-identity tests pass. Initial runs exposed
two older tests that still expected layout4 to be unsupported; both now identify
current layout5 as the unsupported format. No product rule was relaxed.

New layout4 coverage includes:

- Positive frozen fixture, synthetic root adapter, both POSIX and Windows recorded
  paths, isolated `python -I -B` standalone execution and stdlib import AST check.
- Fifty distinct semantic mutations with recomputed source and manifest hashes;
  source locks/profile are also rebound in admission for tests whose purpose is
  deeper validation rather than stale-digest detection.
- Exact report/template/source membership and no extra provenance directories;
  report corruption, zero bytes, oversized report; tooling inventory hash rebound
  after removed required files or forbidden names.
- Selected/full catalog identity, policies and canonical path/topology binding;
  recovery scope/version/input/external-asset meanings; runtime release/build;
  exact original resource-pack syntax (no new asset field, no empty managed SHA1).
- Original root adapter release/build/runtime digest and synthesized descriptor;
  metadata/catalog mismatch, timestamp/COMPLETE/revision, duplicate JSON, layout5
  refusal, and private-value-free public semantic error.
- No archived source path opens, no writes/locks/chmod, unchanged snapshot bytes and
  mtimes, and no ambient secret resolution.

AST parsing and in-memory compile for all three changed Python files passed.
Scoped `git diff --check` passed. After small unused-definition cleanup, the final
`python -B -m unittest tests.test_legacy_layout4 -q` rerun passed all 9 tests
(66.143s), followed by passing AST/compile and scoped diff checks.

## Integration and limits

Run `tests.test_legacy_backup` and `tests.test_legacy_layout4` in the parent's
disposable Linux bundle as well as integrated core tests. Historical success means
fixed internal integrity/semantic consistency, not authentic reviewer identity,
external runtime availability or permission to start. There is no history
conversion and no current retention/freshness credit. The parent owns current
inventory/pruning checks and authoritative docs/spec changes.

Preserving a historical format means deliberately preserving its parser semantics,
including originally tolerated optional/runtime metadata fields; do not expand it
to accept today's asset, admission-observation or recovery2 grammar. Future changes
to core modules must not be mirrored into these frozen definitions.
