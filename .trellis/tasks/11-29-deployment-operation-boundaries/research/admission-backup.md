# Research: admission, offline protection and reviewed publication

- Query: Retain formal runtime admission, allow truthful offline protection of unadmitted instances, and complete native acceptance -> candidate review -> publication without a bypass.
- Scope: internal repository contracts and implementation; planning only.
- Date: 2026-11-29

## Findings

### 1. Existing boundaries and exact coupling

| File / anchor | Current responsibility and implication |
| --- | --- |
| `scripts/instance_context.py:216` | Frozen `Admission(path, readiness_adapter, platforms, evidence, sha256, payload, reports)` is an affirmative runtime capability. Do not repurpose it to carry failed admission observations. |
| `scripts/instance_context.py:288` | `DeploymentContext.select(..., for_start=True)` validates native save, instance tree, profile bundle and admission. `for_start=False` supports preparation/offline paths. |
| `scripts/instance_context.py:505` | `validate_profile_bundle(context)` validates runtime/profile relation, lock/template membership/hashes, settings variable declarations and reserved template bindings without resolving unrelated environment credentials. |
| `scripts/instance_context.py:536` | `_evidence_exclusions`, `_read_report` enforce report path separation from protected data/settings/control/config sources; permitted reports may live in ignored profile evidence directories. |
| `scripts/instance_context.py:555` | `validate_admission(context, platform=None)` requires admission2 shape, exact profile/lock hashes, actual platform and bounded nonempty report bytes with matching declared hashes; returns frozen exact payloads. |
| `scripts/instance_context.py:589` | `recheck_admission(context, admission)` rechecks affirmative admission/report bytes. Missing/invalid observations need a separate recheck including negative observations. |
| `scripts/admission_evidence.py:20` | `report_path` provides portable repository-relative `.md/.txt/.json` syntax, rejecting device/alias names. |
| `scripts/admission_evidence.py:32` | `validate_admission_shape` has exact schema2 fields, ten fixed evidence categories, unique platforms and path/digest alias consistency. |
| `scripts/admission_evidence.py:68` | `decode_admission` refuses non-UTF8, malformed/duplicate-key JSON and non-JSON numeric values before shape validation. |
| `scripts/admission_evidence.py:95` | `read_regular_bytes(path, *, limit=None, label=...)` refuses links/hardlinks and checks before/open/after identity, size, time and mode; retain Windows stat/fstat execute-bit handling. |
| `scripts/backup_instance.py:21` | `_fresh_manual_context` reselects declared instance and verifies registration/policy/binding, deriving the effective world from native properties. |
| `scripts/backup_instance.py:38` | `perform_offline_backup(context, root_lease, deployment_lease, *, owned=None, tooling=None)` requires both actual canonical held leases and exited prior child; fresh capture is repeated at publication. |
| `scripts/backup_instance.py:88` | `dispatch_backup` uses authenticated owner IPC first; direct offline path acquires deployment then root leases. Failed IPC cannot become offline fallback. |
| `scripts/instance_backup.py:137` | `capture_provenance(..., offline_verifier=None)` requires affirmative installed-runtime check for offline observations and exact required provenance set. |
| `scripts/instance_backup.py:205` | `capture_context_provenance(...)` calls runtime-grade `validate_admission` at line 219, puts raw admission/reports in sources, and rechecks admission at line 263. This is the first coupling to remove for offline capture only. |
| `scripts/backup_recovery.py:317` | `validate_provenance(files, implementation_revision)` insists on a valid schema2 admission at lines 343-344 and exact reports at 376-390. This is the second coupling: merely bypassing capture validation produces an unverifiable archive. |
| `scripts/instance_backup.py:459` | `_metadata` writes layout4. `verify_snapshot` at 497 and `_owned_snapshots` at 641 recognize only layout4. |
| `scripts/instance_lifecycle.py:65` | Formal preflight also retains registration, installed runtime, Java, semantic admission, packs, readiness/listener and immutable tooling checks. |
| `scripts/instance_lifecycle.py:186` | Cold backup recaptures offline bytes only after normal prepared-context revalidation. Outgoing generation snapshots retain launch-frozen bytes. |
| `scripts/verify_backup.py:14` | Read-only archive CLI exposes sanitized integrity/recovery summary, never report/settings/argv/path contents. |
| `scripts/legacy_backup.py:343` | Standalone stdlib historical parser accepts flat/layout2/layout3 and refuses layout4. No imports from core. |
| `tests/native_instance_acceptance.py:198` | Isolated bootstrap rejects overlapping source/scratch, duplicate deployment UUID, same ports/advertised endpoint, copied admission/registration and links; requires explicit authorization. |
| `tests/native_instance_acceptance.py:187` | `candidate_record` records profile/lock/settings hashes, all evidence categories plus reconnect/sidecar as pending. Observations are not admission. |
| `docs/INSTANCE-SOP.md:245` | Tested `migrate_reviewed_admission(context, retained, reviewed, approve_candidate)` recipe already has most safe publication mechanics. It accepts existing admission1 only. |
| `scripts/apply_config.py:386` | `capture_sources(context)` / `recheck_sources(context, sources)` capture exact catalog/settings/profile/locks/templates and membership; suitable reference for a bounded review bundle. |

### 2. Recommended scope and architecture

Keep affirmative runtime `Admission`, `validate_admission`, `DeploymentContext.select(for_start=True)`, production semantic preflight, switch target checks and candidate isolation intact. Add a distinct immutable `AdmissionObservation` for archival capture. A backup may prove that safe bytes were preserved without proving that they authorize running a JVM.

Recommended narrow functions (names provisional, contract substantive):

```text
observe_admission(context, captured_sources, *, platform) -> AdmissionObservation
recheck_admission_observation(context, observation) -> None
validate_archived_admission(observation_document, raw_admission_or_none,
                            report_payloads, source_payloads, binding) -> safe summary
```

Live observation and pure archive evaluation share syntax/diagnostic derivation, but archive evaluation never probes recorded paths. Reuse safe file/report helpers; do not implement `try: validate_admission(); except: continue`.

**Agreed bounded prerequisite:** current task continues to require a valid declared catalog, resolvable profile/settings, complete valid runtime/config locks/templates, installed runtime bytes matching the runtime lock, source/ownership safety and proven stopped selected instance. Missing/broken admission is allowed; missing selected descriptor/settings/lock/templates or damaged installed runtime remains a refusal. This is not arbitrary damaged-source salvage. No new Java execution, native readiness or rendered-secret evaluation is needed for an offline backup. The parent explicitly agreed this scope on 2026-11-29.

Manual stopped-B backup coordinated by live A must receive A's frozen tooling identity exactly as today. A source/tooling drift cannot be relabelled as unadmitted evidence. Generation capture must still have a valid observation for its recorded platform; its exact positive admission/report bytes remain frozen for outgoing snapshots. Stop/status stay independent.

### 3. Admission observation contract and taxonomy

Use one explicit observation document (for example `provenance/admission-observation.json`, schema1) and optional exact `provenance/admission.json`; never write JSON null, an invented admission, or rewritten source admission into that slot. Required metadata includes recorded capture platform, admission presence, evidence interpretation mode, derived status/reasons and a sorted unique report observation index.

Separate the two claims in all output:

- **Archive verification:** `verified: true|false` means exact hash/membership/safety and the versioned archival contract.
- **Admission observation:** `status: valid|absent|invalid|stale|platform-unadmitted`, with deterministic sorted reason codes. `valid` means valid for the recorded source/platform observation, not a grant for a restored host.

Suggested deterministic precedence is absent -> invalid -> stale -> platform-unadmitted -> valid. Keep all applicable reasons, so an invalid record can also disclose a source hash mismatch where evaluation was possible. Do not expose raw parser exceptions or report paths in public CLI output.

| Observation | Status/reasons | Archived payload |
| --- | --- | --- |
| Admission truly absent | absent / `record-absent` | No admission payload; explicit absent observation. |
| Safe raw bytes cannot be decoded unambiguously | invalid / `invalid-json` | Exact raw bytes, `evidence_mode: raw-only`; no attempted report discovery. |
| Unsupported admission schema | invalid / `unsupported-schema` | Exact raw bytes, raw-only; no historical operational decoder in core. |
| Schema2 has missing/extra/wrong-type fields or categories | invalid / `invalid-schema` | Exact raw bytes; recognized schema2 report references are observed safely as described below. |
| Profile/runtime-lock/config-lock digest differs | stale / `source-digest-mismatch` | Exact admission plus safe current report bytes; never recompute the declared admission digests. |
| Safe referenced report absent | invalid / `report-missing` | Explicit missing row; no fabricated empty report. |
| Safe referenced report empty | invalid / `report-empty` | Exact zero-byte report, distinctly present; do not treat as absent. |
| Safe referenced report digest differs | stale / `report-digest-mismatch` | Preserve actual current bytes under actual content hash; original expected hash remains in raw admission. |
| Otherwise coherent record excludes recorded platform | platform-unadmitted / `platform-not-admitted` | Preserve otherwise valid record/report bytes. |
| Current shape, sources, reports and platform match | valid / no reasons | Existing positive semantics. |

A report index should contain exact relative source path, presence (`present|missing`), actual payload name, actual SHA256 and size (null payload/hash/size for missing). The expected digest/categories already exist in raw admission; do not maintain a second editable authority. Deduplicate exact paths; payloads deduplicate by actual SHA256 plus lowercase suffix, preserving existing naming and budgets. Archive validator derives expected recognized path membership from raw bytes and compares the exact observation index and payload set, rather than trusting a status string supplied by the writer.

`platform-unadmitted` is an archival diagnostic only: formal validator still throws and no alternate startup return type exists. Archive verification uses its recorded platform, not the verifier host. A missing report is a historical negative observation which hashes cannot independently prove; the live capture/recheck establishes it, and the archive verifies internal consistency, not factual authenticity or reviewer identity.

### 4. Malformed records versus unsafe evidence

The policy must distinguish safe opaque bytes from actionable unsafe references:

1. Bound admission raw size (recommend 1 MiB; existing record has no bound). A regular private file can be archived even if it contains malformed JSON, duplicate keys, invalid UTF8, empty bytes or unsupported schema. Store it as raw evidence, explicitly mark that report enumeration was impossible, and never claim complete supporting evidence.
2. Do not salvage report paths with regex from malformed/duplicate-key JSON. An ambiguous document has no authoritative reference graph. Raw-only is explicit, visible evidence preservation, not silent acceptance of its contents.
3. For unambiguously decoded schema2 with an evidence object, inspect every structurally recognized `{path: <string>, ...}` entry, even when the record has missing/extra categories, invalid digests or other invalid shape. An unsafe recognizable path is a hard refusal, not a reason to silently omit that entry. Non-string/missing path is invalid-schema and has no resolvable reference. Exact schema validity is assessed separately.
4. Known report references must pass portable syntax, protected-path separation, anti-aliasing and safe regular-file rules before reading. Path traversal, protected/private source overlap, symlink/junction/hardlink, case-alias collision, conflicting same-path digest declarations, unreadable or special files and per-file/total limits **refuse backup**. Do not downgrade these to missing, invalid admission or truncated evidence.
5. Only confirmed `FileNotFoundError` for a safely inspected path/ancestor is missing. Do not use `exists()` as a catch-all for access failure, nor follow a dangling symlink. Report appearance/disappearance before publication is drift and refuses.
6. Empty reports are admissibility-invalid but safe exact payloads. Oversized raw records/reports are unsafe/unbounded capture and refuse; no truncation or silent drop. Retain existing 8 MiB/report and 64 MiB/unique-payload total limits.
7. Recheck exact admission/report bytes and presence before publication, including absence sentinels. A missing record appearing, report vanishing, source changing or interpretation changing invalidates the capture. Current `perform_offline_backup` repeated capture comparison naturally covers this once observation bytes include negative state.

This meets both requirements: malformed admission can be protected; a decoded unsafe report reference cannot be used as a successful silent omission. An unsupported record is retained as uninterpreted historical bytes, not promoted to admission1 compatibility.

### 5. One layout5 evolution, fixed historical layout4

Combine admission observation and local-pack protection in **one layout5** transition rather than separately versioning intermediate archives. Keep `admission.json` schema2 unchanged. Core creates/verifies/inventories/prunes layout5 only. Old layout4 snapshots remain untouched and confer no current keep/freshness credit, like other historical snapshots.

Update required provenance membership: observation always required; raw admission conditional; report membership derived from exact observations; pack membership integrated with the pack research contract. Update recovery document schema (recommend schema2) explicitly rather than mutating layout4/schema1 meaning. Preserve catalog2 unless the independent pack design proves a catalog schema change is needed.

Extend standalone stdlib `legacy_backup.py` to accept layout4 with its **frozen historical contract**, and refuse layout5 with current-verifier guidance. It must continue to import no core modules or live catalog/config decoders. Do not simply add `4` to the accepted-version list: historical layout4 required full deployment/recovery/tooling provenance, exact template/report coverage, admission2 source/report digests and path/identity bindings. Preserve these checks using frozen stdlib validation rules, including cross-host path syntax, without interpreting runtime readiness or accessing original absolute paths. This requires deliberate self-contained code duplication; current `backup_recovery.validate_provenance` imports operational descriptor/manifest/tooling helpers and cannot be reused as a stable historical parser unchanged.

Tests should pin representative layout4 fixtures and tampering behavior before core5 changes. A standalone historical verifier must not silently claim all layout4 semantics passed when only manifest checks were performed. If a narrower historical integrity-only contract is chosen instead, that is a design decision requiring explicit output/docs and reduced-assurance acceptance, not an accidental implementation shortcut. Recommended choice is preserve historical checks.

### 6. Bounded acceptance -> reviewed candidate -> publication workflow

A documentation-only schema still forces operators to improvise a sensitive write transaction. Recommend a small maintenance CLI with two explicit operations (`prepare` and `publish`), reusing the existing migration transaction patterns. It neither runs native tests nor auto-generates review approval. No `--skip-admission`, startup auto-sealing, automatic report success parsing or automatic fixture-to-admission conversion.

1. **Prepare isolated native deployment:** retain the current `tests/native_instance_acceptance.py` harness and isolation/authorization rules. Prepare copies outside source protected paths, unique UUID/ports/advertised entry, no copied registration/admission. Preserve exact descriptor/runtime/config locks/templates between candidate and intended target; temporary entry coordinates/settings differ explicitly and are reviewed.
2. **Collect real evidence:** use harness `--check`, separately authorized native run/status/switch/stop, then actual Java/Bedrock clients, UUID/inventory/save, IP, pack behavior and reconnect/sidecar observation. The ten categories remain fixed. Harness observations remain pending inputs, never an all-pass certificate.
3. **Review correspondence:** store ignored private reports under target profile evidence path. The review input must identify target descriptor/lock digests and native candidate observation/source bindings. Candidate/profile/lock correspondence must be checked; hashing target files after the tests cannot retroactively prove those were tested. Report copy hashes must match reviewed originals. Differences in candidate versus production entry/settings must be explicitly explained by the reviewer; admission2 itself still binds profile/locks only.
4. **Prepare private candidate bundle:** explicit instance, declared tested platforms and evidence mapping from reviewed inputs. Capture exact target catalog/settings/profile/locks/templates, existing admission or absent sentinel, reports and candidate bytes. Retain a private source-to-file index and digests; reject overlap with active/source/backup paths and overwriting an existing review bundle. Candidate filename is `candidate.json`, outside the isolated harness tree and active profile. This operation must not publish `admission.json`.
5. **Inspect and approve exact bundle:** show only sanitized hashes/category coverage and source/platform correspondence by default. Operator reviews private candidate and reports. `publish` must name the candidate digest that was reviewed (and ideally a digest of the entire review manifest binding target source/report bytes), making approval of those exact bytes explicit. It cannot refresh digests from current sources to make a changed candidate pass.
6. **Publish transaction:** acquire deployment then selected root leases; confirm previous owner/child exit and no foreign Minecraft process; reload exact instance/registration/source identity. Recheck review-bundle integrity and every captured source/report plus original-admission presence/bytes. Preserve existing record exactly; atomically replace only admission. Validate new record using current platform/source/report runtime-admission validator and recheck all sources. Roll back exact original bytes on failure, or restore absence if initially missing; never delete an unrelated concurrent file. Private checkpoint and failed evidence remain for inspection.
7. **Post-publication:** ordinary production `--check` validates actual target registration/runtime/Java/settings/entry/readiness prerequisites. Publication does not start JVMs and does not claim a second platform without its real evidence. New platform may be added only with corresponding reviewed native evidence, not merely by editing `platforms`.

The tested admission1 migration recipe at `docs/INSTANCE-SOP.md:245-376` already demonstrates private copies, source baseline comparison, candidate callback, deployment/root leases, Windows durable replacement, POSIX parent fsync and rollback. Generalize only the publication mechanics needed for a new reviewed admission2; keep admission1 conversion a separate explicit manual/history path. `tests/test_admission_migration_recipe.py` tests the actual fenced recipe, so refactoring must preserve those tests and its historical no-synthesis rule.

For source correspondence, avoid introducing a general approval database, signatures or test runner. A versioned review bundle with exact source/report bytes plus explicit candidate digest is sufficient. Tooling can validate structure/bindings; only the reviewer decides whether reports support claims. An all-categories JSON map is not proof of gameplay success.

### 7. Recovery and verification tests

Extend `tests/test_backup_recovery.py:193-245` source-loss exercise: create snapshot, independently retain required tooling/runtime prerequisites, delete original selected source and pack files inside checked disposable bounds, verify archive without original paths, reconstruct exact selected source/report/pack bytes and a separate selected-only working catalog. Keep original full catalog as evidence. Never restore PID/lease/IPC state, silently rebind deployment/root identity or repair a stale admission.

Required matrix:

- Missing record remains absent after restore; startup still refuses.
- Malformed/unsupported raw record restores byte-for-byte; observation stays invalid; no parser repair.
- Source-stale record and mismatched report preserve original expected hashes and actual captured bytes; startup still refuses.
- Missing versus empty report remain distinct. Appearing/disappearing negative observations fail fresh publication.
- Valid record for other platform verifies archive from either host, but production platform check refuses.
- Fully valid capture still passes unchanged runtime admission semantics after explicitly reconstructing all external prerequisites; archive success alone is never called startup permission.
- Recognized unsafe paths in otherwise invalid schema2 refuse; duplicate-key malformed raw remains raw-only; limits, links/hardlinks, permissions, case aliases and source/tooling drift refuse.
- Pure verifier detects forged status/reasons, omitted known report index rows, extra payloads and actual/expected digest conflation.
- Generation snapshot remains frozen after disk edits; manual stopped-B still rejects owner tooling drift.
- Layout5 keep/freshness ignores all historical versions; standalone layout4 fixture verification retains fixed checks and no imports/core writes.
- Review prepare writes only new private bundle; publish refuses wrong reviewed digest, changed report/source, altered old record, busy/live owner, unsafe paths and fixture-only claims where mechanically detectable. Replacement/post-validation failures restore original bytes or confirmed absence; no partial approval.

### 8. Relevant specifications and references

- `.trellis/spec/backend/deployment-backup.md`: signatures at 15-39; layout4/source/admission/recovery contracts at 103-172; history/retention at 175-187; current missing/stale admission refusal at 221.
- `.trellis/spec/backend/instance-lifecycle.md`: admission and isolated bootstrap at 49-72; preparation/runtime boundary at 93-95; frozen tooling/generation at 132-150; scene independence at 169-171.
- `.trellis/spec/backend/config-bundle.md`: source capture and selected preparation contracts; do not introduce environment resolution during archival observation.
- `profiles/README.md:42-63`: current admission2 fields/report limits and private deployment ownership.
- `docs/INSTANCE-SOP.md:212-396`: executable reviewed admission1 migration and tests.
- `docs/INSTANCE-SOP.md:398-442`: current isolated native collection commands and remaining manual evidence.
- `tests/test_recovery_admission_tooling.py`: exact bytes/deduplication, path/hash/limit races, tooling lifecycle drift and Windows metadata handling.
- External references: none required; no web research or new dependency proposed. Current admission schema2, snapshot layout4, catalog2; recommendation is observation1 + layout5 + recovery2 while retaining admission2.

## Caveats / Not Found

- This research is read-only outside this file; it is not design approval, implementation, native acceptance, publication or production rollout.
- Current code has no admission candidate/publish CLI. The only bounded publisher found is the tested documentation recipe for existing admission1, which explicitly cannot create a missing admission.
- Current harness observations bind candidate profile/lock/settings but do not certify all pending native checks. A review workflow must preserve and explicitly compare native-to-target correspondence; a newly computed target hash alone is insufficient.
- Source-loss recovery can prove captured selected data and pack recovery only. Tooling, Java/runtime artifacts, secrets and frp/HAProxy/TLS remain explicit external prerequisites unless independently supplied.
- The accepted admission-only scope still refuses missing/broken selected sources or runtime install. Protecting an arbitrarily damaged tree would need a separately named raw salvage workflow, not a hidden relaxation of this archive contract.
