# Implementation and delivery plan

Status: approved plan implemented and independently reviewed. Linux/Windows
validation complete; delivery bookkeeping follows the work commit.

## Ordered delivery

1. Finish parent/child planning artifacts, curated context and independent design
   review. Record findings and fixes; present one concrete final planning summary.
2. After that summary is approved, create an isolated worktree from main. Preserve
   unrelated main dirty paths. Activate the first implementation child, not parent.
3. Implement `11-29-offline-protection-packs`: freeze historical layout4 fixtures
   first, then admission observation, shared pack policy/store, layout5 capture and
   verification, serving/scene changes, source-loss recovery and documentation.
4. Run its independent code/spec check and targeted Linux/Windows tests. Do not
   leave a release writing layout5 without both its current and historical verifiers.
5. Implement `11-29-admission-publication`: reviewed bundle schema, preparation,
   exact-digest publication/rollback, source correspondence and executable SOP.
6. Implement `11-29-python-entry-environment`: shared resolver/checks, wrappers,
   tmux propagation and detached-owner actual identity. This may be developed in
   parallel with admission work only after scene ownership is handed over; no two
   agents edit the same wrappers/lifecycle module simultaneously.
7. Independent full-scope check against every child and the integrated design.
   Resolve findings before updating authoritative specs and recording results.
8. Deliver implementation commits, archive/journal per Trellis and the session's
   commit/push authorization. Report exact tested platforms and outstanding native
   acceptance. Do not claim production deployed or admitted without real evidence.

## Validation commands and evidence

Use the explicit selected Python (substitute its full path for PYTHON):

```text
PYTHON -B -m unittest tests.test_instance_backup tests.test_backup_recovery tests.test_recovery_admission_tooling tests.test_deployment_backup_policy tests.test_legacy_backup
PYTHON -B -m unittest tests.test_resource_pack_selection tests.test_serve_packs tests.test_frpc_shared_tcp_scene
PYTHON -B -m unittest tests.test_admission_migration_recipe tests.test_native_instance_acceptance
PYTHON -B -m unittest tests.test_instance_background tests.test_instance_entrypoints tests.test_instance_lifecycle tests.test_instance_switch tests.test_frpc_scene_manifest
PYTHON -B -m unittest discover -s tests
git diff --check
```

Confirm module names against repository before execution; add focused suites for
new observation, pack publication, admission publication and resolver boundaries.
Use actual Bash and CMD plus native Windows venv owner tests. On disposable Linux,
use a real pre-existing tmux server with conflicting PATH/ASP_PYTHON. AST/shell
syntax checks accompany changed scripts; repository has no separate configured
lint/type-check command, so record applicable substitutes explicitly.

Meaningful recovery test removes original selected source/native/local pack files
within a checked scratch root and reconstructs exact contents from the archive.
It must not obtain a missing report or asset from a remaining original path.
Mutation tests alter observation status, reference membership, hashes and envelope
while recomputing outer hashes; the semantic verifier must still refuse.

## Review and integration gates

- Parent AC1-AC8 map to child acceptance and real evidence, not just unit counts.
- Runtime admission still refuses missing/stale/platform mismatch; archive success
  and candidate bundle preparation never grant it.
- Layout4 fixtures retain frozen admission/settings/recovery/tooling semantics in
  standalone stdlib history; core has no historical dispatch or import.
- Frozen packs are streamed, all selected worlds are covered, external assets stay
  explicit, old generations cannot silently acquire new bytes.
- Candidate publication has tested absent/existing rollback and race refusal;
  per-platform native-to-target correspondence survives preparation and review.
- Preflight, tmux server and packs, background owner all preserve selected Python;
  actual owner identity plus authenticated generation governs readiness.
- Documentation, examples, .gitignore and backend specs match supported operations;
  no private deployment values/reports/assets enter Git.

## Risk and rollback checkpoints

Historical validation, source/evidence path safety, atomic publication, Windows
launcher identity and shell quoting are the risky boundaries. Keep each change
independently testable; return to design if its observable contract must change.
Do not weaken a gate just to make a fixture pass. Existing Windows fixture edits
in main are unrelated and must not be silently absorbed or reverted.

Production rollout is a later concrete operation: fresh read-only inventory,
capacity check, checkpoint applicability, exact script/settings/pack diff and
rollback instructions precede mutation. The existing stopped host has no admission
and limited free space. No extra full copy, history pruning, identity reset, save
downgrade or JVM launch is part of development. Config apply is necessary only
when native projection/source changes demand it, with its existing offline checks.
