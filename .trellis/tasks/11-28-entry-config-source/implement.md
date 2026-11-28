# Implementation plan: entry configuration source

The user approved the final reviewed planning summary on 2026-11-28.
The approved contract is implemented; the task remains in progress. Windows runtime tests remain
paused; native admission and actual host rollout are separate outstanding work.

## 1. Shared generation and semantic seams (AC1-AC4)

- [x] Add the four reserved names, pure projection and redacted conflict errors
  in neutral `scripts/entry_config.py`; shared settings decoder rejects retired
  keys before secret resolution. Keep stop/status's narrow loader unchanged.
- [x] Factor bytes parsing behind existing Properties/YAML file readers without
  changing their encoding, duplicate, escape or path behavior.
- [x] Extract pure native semantic evaluation; keep production admission/runtime
  and candidate installed-reader gates. Remove only the duplicated settings
  address check. Add exact raw-template binding validation without secrets.
- [x] Have `validate_profile_bundle` require the supported four-file/token
  contract on captured template bytes. Prevent import cycles at local boundaries.

## 2. Selected renderer and coherent publication (AC4-AC7)

- [x] Add selected CLI and explicit raw-flag detection, mutually exclusive
  check/dry-run, exact raw preview adapter and explicit read-only artifact mode.
  Artifact mode is catalog-independent byte comparison, never fallback.
- [x] Preserve root/offline/original-checkout protection; use fresh yielded
  context and compare full selected sources/binding. Keep preparation before
  runtime/admission and stopped-B-while-A behavior.
- [x] Capture environment and initial sources before acquiring the write lease,
  including both locks and template bytes/membership; compare that baseline to
  the fresh guarded context/sources after lease acquisition and never silently
  refresh it. Hash/render identical template bytes;
  generated input is distinct from ordinary precedence. Validate all rendered
  native semantics before publication. Recheck sources and destinations as
  specified in design section 5; report partial-write boundary honestly.
- [x] Keep read-only paths free of leases, output/control directories and other
  writes; use the same selected plan. Keep sensitive values out of diagnostics.

## 3. Profiles, consumers and evidence (AC1, AC8-AC10)

- [x] Change root templates and derive lock hashes from exact reviewed bytes;
  declare the four tokens in their owners, no defaults. Preserve existing EOLs.
  Remove reserved input from the example settings; do not touch real settings.
- [x] Migrate operational fixtures to generated entry and complete-profile
  templates. Ordinary generic renderer fixtures must opt into artifact mode;
  mutation fixtures must declare catalog2 and selected settings.
- [x] Candidate fixture preparation validates authorized candidate selection,
  calls the internal no-write builder with its captured sources/environment and
  writes only isolated scratch through a separate test fixture writer. Include
  candidate entry in captured provenance; no new operator CLI/guard bypass or
  implicit rendering in runtime harness prepare/start/check.
- [x] Confirm production layout3 already captures required entry and add the
  old-layout3-with-retired-settings verification regression. No backup schema
  change, legacy core import, history conversion or admission regeneration.

## 4. Operator documentation and executable specs (AC10)

- [x] Update `docs/INSTANCE-SOP.md`, `docs/SINGLE-WORLD-SOP.md`, `docs/ASP-SOP.md`
  and applicable config/profile README examples; search all live invocation and
  ownership descriptions for stale advertised-address flags and fixed ports.
- [x] Document selected/raw/artifact commands, independent values/secret refs,
  explicit external scene inputs, migration before lock invalidation and matched
  rollback. Do not present future versions or IPv6 parsing as native support.
- [x] Sync `.trellis/spec/backend/config-bundle.md`, `instance-lifecycle.md`,
  `deployment-backup.md` and affected `single-world-start.md`/`frpc-scenes.md`
  only after implementation matches the contract. Correct the old blanket
  exit-2-means-no-write wording to include publication failures/control leases.

## 5. Meaningful regression matrix

| Area | Required cases | Acceptance |
| --- | --- | --- |
| Mapping | All distinct ports; equal signal/media; advertised IPv4/DNS/bracketed IPv6 grammar; root and separate profile; repeated apply; immutable projection | AC1, AC2 |
| Native contract | Wrong/missing slot, comment-only/unused/misplaced token, default, literal baseline port, Properties shadow, quoted YAML port, duplicate/alias/tag YAML, incompatible single bind, auth/forwarding drift | AC2, AC3 |
| Inputs | Four keys in all three sources; equal/empty/unused, unset retired reference; redacted errors; preserved ordinary precedence, credential and resource-pack behavior | AC4 |
| CLI and read-only | Selected/raw parity; mixed flags; missing/v1/broken catalog; wrong original checkout/path/settings; artifact success with ordinary bundle and missing/broken catalog; reserved artifact refusal; missing destination/control paths unchanged | AC5, AC6 |
| Ownership/capture | Held root/uncertain child; B preparation while owned A; deterministic pre/post-lease and prepublication source edits; single-read hash/render; controlled failure between replacements, no automatic rollback | AC6, AC7 |
| Admission/startup | No runtime/save/admission needed for prepare; stale lock admission refuses run/backup; native endpoint drift refuses without writing; semantic formatting/zero equivalence retained; stop/status with retired inputs | AC3, AC8 |
| Captured evidence | Production layout3 entry and unresolved settings; old layout3 retained key accepted as evidence; candidate generated configuration and entry capture, source isolation, no-Java check, no admission; legacy unaffected | AC9 |
| Operator contract | Examples/manifest hashes, selected and artifact snippets, external scene limits, prior-release backup ordering, rollback, no unsupported version claims | AC10 |

Use isolated disposable Linux fixtures for implementation tests. Use deterministic
hooks/mocks to force races and I/O failure rather than timing sleeps. Do not add
native acceptance or Windows runtime execution to this gate. Run focused tests
as changes land, then the full relevant Linux suite once after integration:

```text
python3 -B -m unittest tests.test_apply_config tests.test_instance_context tests.test_paper_profile tests.test_instance_guard tests.test_native_instance_acceptance tests.test_instance_backup tests.test_instance_entrypoints
python3 -B -m unittest discover -s tests -p "test_*.py"
python -B .trellis/scripts/task.py validate .trellis/tasks/11-28-entry-config-source
git diff --check
```

Add reserved-input/bytes-parser cases to the owning existing tests or a focused
entry-config suite. Preserve resource-pack, lifecycle, switch and scenes tests
in the full gate. AST parsing, committed JSON/lock-hash and applicable Bash syntax
checks supplement the tests. These checks do not grant Windows/native admission.

## 6. Review and handoff gates

- [x] Converge PRD/design/plan, curate implement/check JSONL and validate them.
- [x] Independent planning-only review; fix findings and re-review to PASS.
- [x] Deliver concrete final design and obtain subsequent implementation approval.
- [x] Start task, load current layer guidelines and dispatch bounded implementer
  work; each worker must preserve other workers' edits.
- [ ] Independent whole-scope code review, required verification and spec sync;
  commit task-owned code/docs/tests and evidence, then record session status.
- [ ] Report remaining Windows/native/rollout gates honestly; do not archive
  incomplete acceptance or merge unrelated `extensions/`, worktree or stash work.

High-risk seams are shared settings decoding, semantic extraction, raw guard
binding, source capture and old snapshot verification. No real-data rollback is
performed in implementation. Planning evidence lives in `research/`; independent
review records corrections there. Product files and executable specs are
synchronized with the approved implementation candidate. See
`research/implementation-review.md` and `research/verification.md` for review
corrections, final Linux evidence and the outstanding acceptance boundary.

Design review: [PASS after two corrections](research/design-review.md),
2026-11-28. Both source-baseline ordering and candidate test-writer boundaries
are now explicit in this plan and design. Implementation approval received on 2026-11-28.
