# Independent implementation review: entry configuration source

- Date: 2026-11-29 (review began on 2026-11-28).
- Reviewer: `entry_code_check`, dispatched `trellis-check` sub-agent.
- Task: `11-28-entry-config-source`.
- Compared scope: task-owned working-tree production, tests, templates, examples,
  operator documentation and specs against approved-design commit `744db21`.
- Verdict: **PASS after corrections and the final round5 Linux gate.** No
  remaining product defect or unresolved design decision was found in the
  inspected changes. The main session supplied the final verification evidence
  recorded below; this reviewer did not rerun runtime tests locally.
- Execution boundary: no local runtime tests, native JVM/client execution,
  actual host settings/data/history/control/admission changes, commits or new
  agents. Windows runtime tests remain paused. Fixes were coordinated with the
  existing file owners; the reviewer owns this report only.

## Findings (fixed)

### CR1 — Descriptor parsing and its digest used different reads

- File: `scripts/instance_context.py`, `_profile()` and `read_json()`.
- Issue: `_profile()` parsed `read_json(path)` and then called
  `path.read_bytes()` separately for `profile_bytes` and its digest. A descriptor
  edit between these observations could combine old decoded Java/JVM fields
  with the new descriptor bytes/hash. A subsequent hash comparison alone would
  accept that mixed initial context on the read-only/internal plan path.
- Fix by the native owner: read the descriptor once and pass those same bytes
  through the shared strict JSON parser, descriptor validation, storage and
  hashing. Existing duplicate-key/non-JSON-number/UTF-8 rules remain shared.
- Regression: `test_profile_descriptor_fields_and_digest_use_one_captured_read`
  hooks both former read operations, changes the descriptor after the first
  observation, asserts one coherent read, then verifies source revalidation
  rejects the later edit. This is deterministic and requires no timing sleep.

### CR2 — Malformed manifest inputs escaped the controlled refusal boundary

- File: `scripts/apply_config.py`, `read_manifest()` and `parse_manifest()`.
- Issue: artifact-mode UTF-8 decoding could raise an uncaught
  `UnicodeDecodeError`; non-list `placeholders`, such as an integer, could raise
  an uncaught `TypeError`. Both violate the documented `ERROR:`/exit-2 contract.
- Fix by the rendering owner: wrap invalid UTF-8 and require an array before
  iterating placeholder declarations. Preserve the existing omitted/null
  empty-placeholder behavior. The selected bytes parser also explicitly decodes
  UTF-8, matching the file reader. Diagnostics do not print malformed values.
- Regression: `test_invalid_manifest_encoding_and_placeholder_shapes_refuse`
  covers invalid encoding, integer/string/object/bool declarations, redaction
  and absence of destination writes.

### CR3 — Renderer test migration omitted important path/capture assertions

- File: `tests/test_apply_config.py`.
- Issue: converting generic mutation fixtures into explicit artifact and
  selected suites removed direct coverage for a configuration link into a native
  save and a non-directory destination. The new captured-bytes path also needed
  an explicit no-template-reread assertion.
- Fix by the rendering owner: restored artifact and selected linked-save
  refusal tests, a file-as-destination-root refusal test, and a captured-payload
  test which fails any attempted template read. Existing selected source-drift
  tests separately prove that changed files are rejected rather than refreshed.
- Additional completed integration coverage: stopped B preparation while a
  known owned A holds the deployment lease, and a quoted numeric Geyser port
  failing the complete selected plan before native replacement. Both additions
  were inspected in the final rendering-owner handoff and included in the passing
  round5 Linux suite.

### CR4 — Operator/spec wording still described superseded output

- Files: `docs/ASP-SOP.md` and `.trellis/spec/backend/config-bundle.md`.
- Issue: the media-relay table described `webrtc-port: 0` as the generated
  baseline, and the atomic-write example still taught unconditional temporary
  file truncation after production publication had switched to exclusive create.
- Fix by the main session: document explicit entry-derived media output and
  retain zero only as installed semantic equivalence; update the temporary-write
  contract/example to exclusive creation and operation-owned cleanup.

## Concurrent implementation corrections inspected

The rendering owner independently tightened temporary publication to `open("xb")`
and cleanup only for a temporary file created by that operation. This avoids
truncating or deleting a pre-existing file/link at the deterministic temporary
path. Its regression preserves existing temporary content and verifies no native
replacement. Later replacement failures retain the explicit partial-application
and reapply/check diagnostic.

The main session's first full Linux run also exposed a copied scene-test helper
missing the new `entry_config.py` dependency and a Properties escaping assertion
with an incorrect expected backslash count. Their owning agents fixed the fixture
dependency and assertion; the production Properties escaping behavior was correct.
The passing round5 suite verifies those corrections together with the review fixes.

## Reviewed contract trace

- `entry_config.py` remains a small dependency-neutral projection/conflict owner.
  All four inputs are generated from decoded entry; current settings, CLI and
  render-environment duplicates refuse by presence before credential resolution.
  Stop/status retain their narrow loader and do not scan render environment.
- `paper_profile.py` parses raw template bindings and full rendered native bytes
  with the shared strict YAML/Properties readers. Exact slots, occurrence count,
  manifest ownership, no reserved defaults, numeric port types, compatible binds
  and coupled forwarding/authentication checks are preserved. Installed zero
  media shorthand remains equivalent; no new profile/version admission is implied.
- `capture_sources()` executes before the write lease, preserves immutable bytes
  and membership, and `build_selected_plan()` hashes/renders those payloads.
  Fresh full context equality plus `validate_sources()` and byte/member rechecks
  guard lease acquisition, plan completion and each changed-file replacement.
  Environment is frozen once by the CLI. Resolved secrets do not enter logs or
  source provenance.
- Selected previews and exact raw previews share the same plan without leases
  or writes. `--artifact` is explicit, read-only, catalog-independent and rejects
  reserved use; no selected error falls back to it. Registered raw selection
  retains original-checkout resolution and exact path/settings binding.
- The root lease is retained through publication. The implementation remains
  per-file atomic, with no promised transaction against external editors or
  automatic rollback. Destination safety and native-save refusal are repeated.
- Startup/switch do not render; production semantic validation still requires
  admission and the installed reader's runtime checks. Offline generation does
  not create registration/admission or require prepared saves/runtime.
- Candidate fixtures use authorized isolation before the internal no-write
  builder and a scratch-only writer. Runtime candidate check/prepare/start do
  not generate. Candidate provenance now contains entry with its existing
  separate evidence label. Production layout3 and standalone legacy boundaries
  are unchanged; retained old settings are verified as archived bytes, not passed
  through the new current-settings decoder.
- Templates, lock declarations/hashes, examples and migration docs agree on
  prior-release stop/backup, duplicate removal, explicit apply/check, admission
  invalidation and matched-set rollback. External scene/relay configuration and
  deferred Velocity remain outside generation.

## Findings (not fixed)

None remaining in the reviewed product scope. Final task/journal status and
verification evidence belong to the main session. Windows/native acceptance and
actual host rollout remain separate pending gates, not defects waived by this
review.

## Verification

- AST: passed for all 18 changed/new Python files present at the static gate.
- Template integrity: all 26 entries in the committed config lock match their
  current template SHA-256 values.
- Lint: no project linter is configured; `git diff --check` passed after the
  main session corrected two transient spec-line whitespace findings.
- TypeCheck: no project type checker is configured. AST parsing is syntax
  verification, not a type-check claim.
- Tests: **round5 PASS**, as reported by the main session: 535 tests run, 531
  passed, 4 Windows-only skips, zero failures/errors, 250.557 seconds. The final
  two renderer integration tests are included. Earlier fixture/assertion failures
  recorded above are resolved in this final source bundle.
- Final isolated Linux environment: `/tmp/minecraft-entry-source-jqXkmNEN/round5`,
  Python 3.11.2 and PyYAML 6.0.3. Remote validation checked all 116 source hashes,
  parsed 66 Python ASTs and 5 JSON files, verified all 26 template hashes, and
  passed syntax checks for 5 Bash scripts.
- Source bundle SHA-256:
  `bbff22f9cc4815a6eb98df38f7cbf3a5846a2037ea4f1d2ef682f2f5a96042c2`.
  Source manifest SHA-256:
  `acad42a713f77fa3498a8d27f9f32b04816af83f298ff427ac67e163a954d194`.
- The main session confirms production/tests/docs remained stable after the
  round5 snapshot; subsequent edits are task delivery and journal bookkeeping.
- No Windows runtime, real Minecraft/Geyser, public login, gameplay, admission
  or host migration verification was performed by this reviewer.
