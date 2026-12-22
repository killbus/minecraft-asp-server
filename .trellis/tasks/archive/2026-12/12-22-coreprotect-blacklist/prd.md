# Adopt trimmed CoreProtect farming blacklist

## Goal

Vendor a reviewed, trimmed CoreProtect `blacklist.txt` into the Paper 26.2
reference baseline, lock it in `config.lock.json`, guard the trim policy with a
regression test, and document provenance plus the operator apply step. This is
a one-off adoption task; production rollout and ongoing upstream tracking are
outside its completion boundary.

## Confirmed facts

- The reference baseline `baselines/paper-26-2-b135/` pins CoreProtect CE 25.0
  (`runtime.lock.json`), uses SQLite (`database-type: sqlite`), and enables
  `skip-generic-data: true` and `entity-kills: true`
  (`plugins/CoreProtect/config.yml`).
- Upstream `DereC4/CoreProtect-Blacklist` is not a plugin or fork; it is a
  community `blacklist.txt` template (MIT) at commit `74f0f65` (2026-12-02).
- CoreProtect blacklist semantics: `;` starts a comment; `#name` targets a
  non-player source (e.g. `#lava`, `#hopper`); `id@#cause` filters one object
  by source; renamed entities are always logged (`EntityKillLogger`). Entity
  and filtered entries require CoreProtect v24+; CE 25.0 qualifies.
- Local `instances/main/plugins/CoreProtect/database.db` snapshot (30 MB,
  24.1-era): `co_entity` has 2886 rows occupying 11.8 MB; there are 3341
  entity-kill rows; the trimmed list would suppress 1406 kills (42.1%) and
  1406 entity rows (3.69 MB of 7.71 MB entity payload). Full evidence is in
  `research/upstream-evaluation.md`.
- `scripts/apply_config.py:88` classifies `plugins/CoreProtect/blacklist.txt`
  as `source`; a file in `config/` missing from the manifest is refused
  (`scripts/apply_config.py:332`).
- `profiles/` bundles are deployment-local and gitignored; updating
  `baselines/` does not synchronize existing local profiles
  (`profiles/README.md`).
- The baseline currently bundles only `plugins/CoreProtect/config.yml` and
  `plugins/CoreProtect/language.yml`.

## Requirements

- R1. Add `baselines/paper-26-2-b135/config/plugins/CoreProtect/blacklist.txt`
  derived from upstream `74f0f65` with a `;`-comment provenance header
  (repository URL, commit, MIT license, local trims, review trigger).
- R2. Trim policy for the vendored file:
  - remove the upstream player-name entries (`DerexXD`, `UT_Austin`);
  - remove all `minecraft:iron_golem@*`, `minecraft:wandering_trader@*`, and
    `minecraft:trader_llama@*` filters;
  - omit the plain `#gravity`, `#hopper`, and `#dispenser` entries;
  - keep `#guardian`, `#cramming`, `#bonemeal`, and the remaining
    `minecraft:<entity|block>@#<cause>` filters;
  - deduplicate repeated entries.
- R3. Register the file in `baselines/paper-26-2-b135/config.lock.json` with
  `class: "source"`, the exact SHA-256 of the template bytes, and
  `placeholders: []`.
- R4. Add regression coverage that parses the baseline blacklist with
  CoreProtect semantics and asserts the manifest hash, the trim policy, no
  duplicate entries, no `#`-style comments, and namespaced filter keys.
- R5. Document the vendored source/commit, trim rationale, stop-server
  `apply_config.py` operator step, and upgrade-time review trigger in
  `docs/INSTANCE-SOP.md` and `.trellis/spec/backend/plugin-integration.md`.
- R6. Do not modify `scripts/apply_config.py`, CoreProtect configuration
  toggles, existing plugin databases, or deployment-local `profiles/` and
  `instances/` trees.

## Acceptance Criteria

- [ ] Baseline `blacklist.txt` exists with the provenance header and the
      trimmed content defined by R2 (3 plain non-player causes and 271 filtered
      entries from upstream `74f0f65`).
- [ ] `config.lock.json` declares the new file with a SHA-256 matching its
      exact bytes; the existing baseline round-trip test
      (`tests/test_apply_config.py`) stays green.
- [ ] A new regression test passes and fails if a player name, a removed
      valuable-mob filter, a removed plain cause, or a non-namespaced filter
      key is reintroduced.
- [ ] `docs/INSTANCE-SOP.md` and
      `.trellis/spec/backend/plugin-integration.md` state provenance, apply
      flow, and review trigger.
- [ ] Production rollout and historical-data purge remain explicit follow-up
      operator actions, not part of this change.

## Out of scope

- Applying the change to production hosts or deployment-local `profiles/`.
- Purging existing CoreProtect rows (`/co purge`) or changing the database
  backend.
- Automatic upstream updates or a recurring maintenance task.
- Changing CoreProtect `config.yml` toggles or unrelated plugins.
