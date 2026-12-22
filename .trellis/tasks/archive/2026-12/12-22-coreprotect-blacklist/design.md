# Design — trimmed CoreProtect blacklist

## 1. Scope and module boundaries

In-scope modules:

- `baselines/paper-26-2-b135/config/plugins/CoreProtect/blacklist.txt` —
  vendored CoreProtect blacklist data (the only new reference-baseline file).
- `baselines/paper-26-2-b135/config.lock.json` — manifest entry for that file.
- `tests/test_coreprotect_blacklist.py` — static and manifest regression test.
- `tests/test_apply_config.py` — existing baseline round-trip test
  (unchanged); its only in-scope responsibility is to be re-run and stay
  green with the new manifest entry (PRD acceptance criterion 2).
- `docs/INSTANCE-SOP.md` — operator-facing note.
- `.trellis/spec/backend/plugin-integration.md` — durable integration rule
  (Phase 3, main agent only).

Each module has one responsibility: the baseline holds declarative config
bytes, the manifest hashes them, the test pins the trim policy, and the two
documents explain the operator path and the durable rule.

Dependency direction:

- `tests/test_coreprotect_blacklist.py` reads the baseline files only; it does
  not import or launch CoreProtect.
- `scripts/apply_config.py` (unchanged) consumes `config.lock.json`, validates
  the source path and SHA-256, and renders the template into an instance only
  when an operator applies it.
- CoreProtect (unchanged) reads `plugins/CoreProtect/blacklist.txt` at
  enablement or `/co reload`.
- No production code imports the test or the data file; there is no reverse
  dependency.

## 2. Non-goals

- No changes to `scripts/`, CoreProtect `config.yml`, plugin JARs, or the
  database backend.
- No deployment-local `profiles/`, `instances/`, or production changes.
- No `/co purge`, upstream auto-sync, or recurring maintenance task.
- No new CoreProtect features or changes to blacklist semantics.

## 3. Artifact contract

Traceability: PRD R1–R3; `.trellis/spec/backend/config-bundle.md`.

- New file `baselines/paper-26-2-b135/config/plugins/CoreProtect/blacklist.txt`
  contains:
  1. a `;`-comment provenance header (upstream URL, commit `74f0f65`, MIT
     license, local trims, review trigger);
  2. the trimmed entries from section 4 in a stable order.
- `baselines/paper-26-2-b135/config.lock.json` gains exactly one entry:
  `{"path": "plugins/CoreProtect/blacklist.txt", "class": "source",
  "sha256": "<sha256 of template bytes>", "placeholders": []}`.
- `apply_config.classify()` maps the path to `source`
  (`scripts/apply_config.py:88`); the tree/manifest agreement check
  (`scripts/apply_config.py:332`) therefore accepts the new file only when it
  is listed.

## 4. Derivation and trim policy

Traceability: PRD R2; `research/upstream-evaluation.md`.

Starting from upstream commit `74f0f65` (`blacklist.txt`):

1. Remove plain player-name entries `DerexXD`, `UT_Austin`.
2. Remove every filter whose object is `minecraft:iron_golem`,
   `minecraft:wandering_trader`, or `minecraft:trader_llama`.
3. Omit plain `#gravity`, `#hopper`, `#dispenser`.
4. Keep `#guardian`, `#cramming`, `#bonemeal` and all remaining
   `minecraft:<entity|block>@#<cause>` filters.
5. Normalize as CoreProtect does (strip spaces, lowercase, cut at the first
   `;`) and drop duplicate entries, preserving first occurrence order.

Resulting set: 3 plain entries and 271 filtered pairs (79 keys), matching the
PRD acceptance count. Comment lines use `;` only; a leading `#` is a blacklist
user entry and must never be used for comments.

## 5. Compatibility and runtime behavior

Traceability: PRD confirmed facts; CoreProtect CE 25.0 source.

- CE 25.0 supports entity and filtered entries (v24+ requirement met).
- Unknown entity IDs are inert: `ConfigHandler.isBlacklisted(user, object)`
  matches by exact string; a key absent from the running registry never
  matches.
- Renamed entities remain logged (`EntityKillLogger` skips the entity
  blacklist only when `data[4]` is null).
- The blacklist affects only future writes; existing rows remain until an
  explicit `/co purge`.
- CoreProtect reloads the file on restart or `/co reload` (`ReloadCommand` →
  `performInitialization` → `loadConfig` → `loadBlacklist`).

## 6. Regression test

Traceability: PRD R4.

`tests/test_coreprotect_blacklist.py` (unittest, standard library only):

- parse the baseline file with CoreProtect's line rules (strip spaces,
  lowercase, cut at the first `;`, split on `@`);
- assert plain entries are exactly `#guardian`, `#cramming`, `#bonemeal` (no
  player names, no `#gravity`/`#hopper`/`#dispenser`), and every other line
  beginning with `#` is rejected by that exact-set assertion;
- assert no `minecraft:iron_golem@*`, `minecraft:wandering_trader@*`, or
  `minecraft:trader_llama@*` filters appear;
- assert no duplicate normalized entries, every filter key starts with
  `minecraft:`, every filter has a non-empty `#cause` value, and the counts
  are 3 plain entries and 271 filtered pairs;
- assert `config.lock.json` has the `plugins/CoreProtect/blacklist.txt` entry
  with `class: source`, `placeholders: []`, and a SHA-256 matching the file
  bytes.

Additionally, the existing round-trip test `tests/test_apply_config.py`
(`RepositoryConfigTests` against the real baseline) must be re-run and pass
unchanged after the manifest entry is added — it renders the baseline and
would fail on an unregistered or hash-mismatched entry, making PRD
acceptance criterion 2 mechanically falsifiable.

## 7. Documentation

Traceability: PRD R5.

- `docs/INSTANCE-SOP.md`: add an operator-facing CoreProtect logging blacklist
  section after the GriefPrevention section: vendored source/commit, trim
  policy summary, stopped `apply_config.py --instance <id> --dry-run` → apply
  → `--check` flow, `/co reload` behavior, and the upgrade-time review
  trigger.
- `.trellis/spec/backend/plugin-integration.md`: add a durable rule that the
  CoreProtect blacklist is a vendored source config with provenance, a trim
  guard (no player names, no grief-sensitive mob filters, no `#gravity`/
  `#hopper`/`#dispenser` plain entries), and the same review trigger.

## 8. Rollback

Traceability: PRD out-of-scope boundary.

Revert the single commit. If a deployment already applied the file, remove
`plugins/CoreProtect/blacklist.txt` or re-apply the previous profile while the
instance is stopped. No database migration is required.

## 9. Assumptions

None beyond the facts recorded in `prd.md` and
`research/upstream-evaluation.md`.
