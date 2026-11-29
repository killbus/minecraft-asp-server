# Removal review

Status: PASS. Independent code/spec review, syntax/import checks and targeted
Windows verification completed. Parent appends the separate Linux delivery
verification before integration.

## Findings

1. Fixed by historical implementation owner after review: frozen layout5
   settings must accept uppercase SHA1 before normalization, as the original
   settings decoder did. Using the lowercase manifest grammar here rejected
   legitimate old snapshots. A regression test preserves uppercase raw settings.
2. Fixed by historical implementation owner after review: layout5 raw
   admission/report limits must apply while reading, before accumulating
   oversized payloads. Semantic rejection after an unbounded read does not retain
   the original bounded 1 MiB / 8 MiB / 64 MiB behavior. The corrected reader
   checks file size before accumulating bytes, enforces growth limits while
   streaming and passes the remaining total report budget into each read. A
   low-budget spy regression confirms refusal before oversized payload reads.

No unresolved finding or implementation blocker remains. Current source
and documentation changes follow the approved deletion scope; no replacement
approval/report workflow is introduced.

## Checked contracts

- Ordinary selection, automatic preflight, launch/revalidation, generation and
  offline capture have no admission imports, path/model, parsing or status output.
  Retired records cannot affect provenance capture. Registration, installed
  runtime hashes, save markers, Java probing, installed semantics, endpoint
  ownership and readiness continue through the original paths.
- Current capture and verification require layout6/recovery3 and exact required
  source/template/pack membership. Retired record, observation, report and binding
  fields are rejected rather than synthesized. Full catalog, selected inputs,
  local asset bytes, external slot declarations and frozen tooling remain bound.
- Retention/freshness recognizes only verified owned layout6. Historical layout5
  remains untouched and receives no retention/freshness credit.
- Standalone historical verification has only standard-library imports, never
  probes recorded host paths and preserves layout5 observation/reason/report
  semantics, asset hash/slot coverage, source binding and archive integrity.
  Core imports neither this verifier nor any deleted admission module.
- Native runtime harness retains scratch/identity/port/ownership isolation and
  real lifecycle behavior, without admission publication or manual categories.

## Verification

- Changed/new Python AST parsing and in-memory compilation: PASS (29 files,
  repeated after the final historical fix).
- Static import boundary: PASS (standalone history is standard-library only;
  current scripts do not import history or retired modules).
- `git diff --check`: PASS, repeated after the final historical fix.
- Lint / type checking: no configured standalone linter or type checker in this
  repository; requirements contain PyYAML only. Syntax/import checks above apply.
- Windows core focused/integration suites: PASS, 141 distinct tests (137 passed,
  4 platform skips); 142 executions include one strengthened rerun. Log summaries
  were independently read from the main workspace's
  `.tmp/remove-admission-windows-{core,integration,followup}.log`.
- Windows historical suites: PASS, 47 tests with one platform skip, followed by
  the final layout5 suite of 9 passing tests after the bounded-read correction
  (21.973 seconds). Historical worker records commands/results in `history.md`;
  final script SHA256 is
  `b6aaee755de7d5e93b662cd9f1d0a81fa245a6fbd52bfc5b78f4704e12726c22`.
- Linux affected suite: parent-run evidence is recorded separately before
  integration; this reviewer did not duplicate that execution.

These checks cover automated behavior; no production game process or player
session is started by this review.
