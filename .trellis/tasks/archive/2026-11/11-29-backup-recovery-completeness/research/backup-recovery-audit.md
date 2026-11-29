# Research: Backup recovery completeness

- Query: Audit current catalog/provenance/admission/secret/tooling contracts and recommend the smallest design that makes a selected instance's backup recoverable without publishing its local profile.
- Scope: internal; production code, tests, current specifications and operator documentation. No production mutation, runtime acceptance or implementation was performed.
- Date: 2026-11-29
- Task: `.trellis/tasks/11-29-backup-recovery-completeness`

## Findings

### 1. Current coverage is exact but deliberately narrower than deployment recovery

`scripts/instance_backup.py:39` defines the mandatory sources as profile descriptor, admission, runtime lock, config lock and selected settings. `capture_provenance` permits only those names and `config/` entries, then synthesizes `catalog.json` (`scripts/instance_backup.py:138`). Its catalog input explicitly excludes the complete catalog (`scripts/instance_backup.py:143`).

`capture_context_provenance` validates current sources, bundle and admission, collects every selected config template, and then reads the selected files (`scripts/instance_backup.py:205`). It records declaration, entry, policy and resolved backup destinations (`scripts/instance_backup.py:231`), but no exact full-catalog bytes and no admission report bytes. It repeats validations and byte comparisons after collection (`scripts/instance_backup.py:241`).

The selected mapping decoder requires exactly schema2, UUID, instance ID, selected profile/directory/settings/java declaration, policy and resolved targets, plus optional entry (`scripts/instance_backup.py:179`). It cannot preserve default instance, control directory, timeouts or other instance declarations. `InstanceContext.catalog_layout` already freezes the full parsed catalog excluding backup policy (`scripts/instance_context.py:440`). It is a semantic safety binding, not an exact source-byte archive.

Snapshot data collection is intentionally selective (`scripts/instance_backup.py:346`): native save directories discovered through `level.dat`, named root configuration/player files, config and plugin state. Runtime JARs, known caches, session locks and `level.dat_old` are excluded. Arbitrary instance-root directories such as `packs/` are not copied. `.instance-control` ownership/process metadata is not a data payload. Full-host recovery, every other declared instance, external entry-service files and all local pack assets must not be implied by selected-instance completeness.

### 2. Freeze the full catalog with the generation; a second snapshot-time catalog is unnecessary

`preflight` creates a generation and captures provenance before launch (`scripts/instance_lifecycle.py:65`, `scripts/instance_lifecycle.py:92`). `Services.revalidate` compares captured source files before launch (`scripts/instance_lifecycle.py:127`). `Services.spawn` stores those files in the private generation directory (`scripts/instance_lifecycle.py:152`). The active owner retains `Prepared.provenance`; there is no code path that reconstructs a `CapturedProvenance` from those generation files after owner death. The saved `generation.json` contains generation, argv, world, critical digest and instance, but not the implementation revision (`scripts/instance_lifecycle.py:166`). Do not claim the current generation directory is a standalone restorable archive or restart journal.

Generation snapshots use launch-captured provenance, whereas a cold snapshot recaptures an offline observation (`scripts/instance_lifecycle.py:183`). Manual offline backup captures a fresh context and rechecks the complete selected-source observation before publication (`scripts/backup_instance.py:20`, `scripts/backup_instance.py:37`). Both actual deployment and root leases must be held. Backup clients cannot fall back to direct copy after uncertain live-owner evidence (`scripts/backup_instance.py:63`).

`validate_snapshot_layout` permits a safe policy-only change for an outgoing frozen generation but rejects changed topology (`scripts/instance_context.py:596`). The prior policy and backup bases remain authoritative for that generation. Existing regression `tests/test_deployment_backup_policy.py:358` proves the outgoing snapshot retains old policy and old destination after a safe on-disk policy edit.

**Recommended minimal contract:** add the complete exact catalog bytes to the same frozen provenance observation as the selected mapping. A generation snapshot contains the launch-observed full catalog; an offline snapshot contains the manually observed full catalog. Require the archived selected mapping to agree with the parsed archived full catalog, including captured policy. Retain the current topology/path rechecks for the copy operation. Do not add a second full catalog at copy time: it is not required to reconstruct the captured generation and creates an avoidable second configuration timeline. Explicitly state that allowed post-launch policy edits are not reflected in that generation's captured catalog.

Capture full catalog bytes once, derive or verify the selected fields against those bytes, and recheck exact bytes before completing capture. Existing context construction uses separate reads, so merely appending a late `read_bytes()` without consistency checks is insufficient. Archived verification must parse captured catalog syntax without invoking `load_deployment` or inspecting archived paths on the current host. Reuse the pure-path approach already used for policy evidence (`scripts/backup_policy.py:80`).

### 3. Admission currently binds locks, not report content

Admission schema1 is exact (`scripts/instance_context.py:535`): descriptor, runtime-lock and config-lock hashes; supported platform list; fixed readiness adapter; and ten required evidence categories (`scripts/instance_context.py:30`). Each evidence value is a repository-relative report path. Validation checks report existence, nonempty size, `.md`/`.txt`/`.json` suffix and path exclusions (`scripts/instance_context.py:558`). It never hashes report content. It parses admission and later computes its fingerprint through a second file read (`scripts/instance_context.py:538`, `scripts/instance_context.py:566`). Consequently, report content can change without invalidating admission, and an admission file can change between parsing and digesting.

Shared report paths are explicitly supported by the docs (`profiles/README.md:49`) and fixtures map all ten categories to one report (`tests/test_instance_context.py:76`). New code must retain that behavior; copying once per category is needless and can introduce conflicts.

Existing path handling rejects links/junctions and non-regular report paths through `checked_path` (`scripts/instance_context.py:52`), but report validation does not itself reject hardlinks. Snapshot `_read_file` does reject them (`scripts/instance_backup.py:111`). The current report exclusions name the selected instance's data/settings, control, repository settings and `.tmp`; they do not explicitly cover another instance's data/settings. Cross-platform case aliases and reserved names need a deterministic archive rule. `safe_paths.validate_tree` and snapshot `_relative` provide patterns (`scripts/safe_paths.py:38`, `scripts/instance_backup.py:118`).

**Recommended contract:** admission schema2 keeps existing top-level source/platform/readiness bindings and uses category values `{path, sha256}`. SHA-256 is lowercase 64-hex and binds exact report bytes. Parse, validate and fingerprint one captured admission byte string. Capture each unique normalized report path once, validate its file kind and byte hash, and store a deterministic archive mapping (for example `evidence/<repository-relative-path>`). Do not rewrite the admission's original report paths. Reject conflicting digests for one path, case aliases, traversal, special files, hardlinks and unsafe source/destination overlaps. Apply exclusions against all declared instance data/settings, control and generated paths; allow the documented local profile evidence directory outside locked `config/`.

Snapshot verification must check the exact evidence set, all admission references, each report hash, and descriptor/lock bindings from archived bytes. Verifying only the outer snapshot manifest would allow a self-consistent snapshot envelope to carry admission whose report references or inner hashes do not match. Extra unrelated report payloads should refuse exact-coverage validation. The verifier must never follow the original report path into the current checkout.

Report hash integrity demonstrates the preserved reviewed bytes, not that arbitrary text proves native gameplay. A reviewer still owns the meaning of the evidence and its supported platforms/environment.

### 4. Capture races need different treatment before launch and after launch

Use captured bytes for both parsing and hashing; recheck report/admission/catalog/template membership and hashes after capture. Observe source change before publication as refusal for an offline capture, including same-length report replacements. Do not refresh the capture baseline silently. Existing manual backup `source_check` is called by `validate_request` before destination effects and again before COMPLETE (`scripts/backup_instance.py:53`, `scripts/instance_backup.py:291`, `scripts/instance_backup.py:574`). Include the new sources in that comparison.

After launch, a generation owns its frozen reports and catalog. Later deletion or editing of a live report must not substitute newer bytes into that generation's snapshot. The preserved original evidence can still be snapshotted, provided the existing live topology/backup-destination checks pass. New launch/admission validation should refuse the edited report. This distinction needs deterministic tests.

Use existing private file creation and completion-last publication. `_copy_target` copies native files, verifies their hashes, re-inventories data, creates the manifest, verifies the incomplete archive, rechecks the request and only then writes COMPLETE (`scripts/instance_backup.py:536`). This is not an atomic filesystem snapshot against arbitrary external writers; before/after comparisons detect observed edits, and cooperating operations remain serialized by leases.

### 5. Layout4 is a clearer compatibility boundary than an optional layout3 extension

Current metadata has an exact key set and `layout_version == 3` (`scripts/instance_backup.py:427`, `scripts/instance_backup.py:465`). Provenance filenames are also constrained to the old source set (`scripts/instance_backup.py:518`). Optional extra evidence in layout3 would require a secondary completeness marker and make old/new freshness and keep rules ambiguous.

**Recommendation:** create and verify layout4 in core only. Preserve old3 as historical evidence, move its verification into the existing standalone standard-library `legacy_backup.py`, and never import legacy parsing into core. That matches the user's historical-format boundary and existing tool structure (`scripts/legacy_backup.py:253`, `scripts/legacy_backup.py:310`). Add layout3 handling with its old exact envelope/policy rules, not current admission/settings decoders. Old valid layout3 may contain retired entry-setting fields and must remain verifiable (`tests/test_instance_backup.py:146`). Do not regenerate hashes, fill missing reports, or rewrite existing archives.

Only owned, complete, verified layout4 snapshots should count for freshness and keep. `_owned_snapshots` currently selects only3 (`scripts/instance_backup.py:598`), and cold freshness uses that inventory (`scripts/instance_backup.py:669`). Switch to4 so old3 cannot skip the first complete new backup or be pruned to satisfy a new keep limit. Preserve foreign/unknown/old partial histories. Corrupt recognized current evidence continues to refuse rather than being deleted (`tests/test_instance_backup.py:531`). The unchanged OWNER schema binds namespace UUID/instance, so no namespace rename is necessary.

Upgrade ordering: stop with the old release; take and verify its last valid backup plus any separately needed pre-upgrade inputs; review/seal existing admission reports; update code; validate sources/admission; produce and verify the first layout4 snapshot before treating the recovery gap as closed. Retain prior release and source bytes for rollback. No current admission means no core snapshot; this task must not manufacture admission for the present production instance.

### 6. Explicit admission1 migration is review, not new native evidence

There is no production admission issuer or sealer today. Search found validation, test fixture writers and documentation only. The native candidate harness explicitly never writes admission (`tests/native_instance_acceptance.py:26`), and its observations leave native acceptance categories pending (`docs/INSTANCE-SOP.md:250`).

An already valid admission1 may be manually migrated to2 while offline by preserving source hashes/platforms/readiness adapter and binding the original reviewed report bytes. This does not require replaying unchanged native tests solely because of the schema change, **if a reviewer can attest that the current report files are the originals that supported the old admission and the source/runtime/platform bindings still apply**. Schema1 has no historical report digest, so the tool cannot establish that fact retroactively. Missing, replaced, uncertain or substantively changed evidence needs fresh review or native retesting. Absence of admission1 cannot be treated as migration eligibility.

The smallest implementation is a documented explicit migration recipe. A narrow optional sealing utility could safely prepare a candidate without replacing admission automatically, validate old bindings, hash only original report files and refuse drift; it must not claim to perform acceptance, acquire trust by reading arbitrary text or introduce a bypass flag. Whether to ship this utility is a product choice; it is not necessary to the core format change.

### 7. Secret requirements can be inventoried without reading environment values

`read_host_settings` preserves strings and only validates `env:NAME` syntax; literal values are accepted in code (`scripts/host_settings.py:72`, `scripts/host_settings.py:101`). Do not silently rotate, redact or convert existing literal settings as part of backup. The config spec's recommendation to use environment references is stronger than current literal acceptance and needs clear wording when discussing existing deployments.

`resolve_settings` eagerly resolves every settings `env:` reference, except PACK_URL under a `resource_packs` policy (`scripts/apply_config.py:187`). It runs before final ordinary-value precedence (`scripts/apply_config.py:424`). Thus a CLI override of a settings entry does not eliminate that entry's environment requirement in current rendering. Ordinary precedence is CLI, resolved settings, environment, then per-file manifest default (`scripts/apply_config.py:205`). Reserved entry names come from catalog generation (`scripts/apply_config.py:230`), and policy-managed PACK_URL becomes empty without consulting its legacy environment reference (`scripts/apply_config.py:191`).

**Recommended recovery inventory:** derive names and origins only from archived settings and config manifest; do not inspect `os.environ` or dump CLI values. Classify each required placeholder as catalog-generated, policy-managed, supplied by a literal setting, supplied by explicit `env:NAME`, default-available, or unresolved external input. Deduplicate environment names and retain which placeholders require them. A placeholder absent from settings and with any required occurrence lacking a default needs external input (same-name environment or explicit operator input). Defaults are per occurrence; repeated names with different/no defaults require accurate classification. A default or literal can still have been masked by an earlier CLI/env choice, whose history is not currently captured. State that this inventory describes declared rerender requirements, not the exact original rendering invocation or historical secret value.

All settings env references required by current eager resolution remain listed even if CLI override would mask their effective value. PACK_URL overridden by resource_packs and the four reserved entry placeholders are not external requirements. Distinguish syntactically present values from verified secrets: `***`/`REDACTED` are just literal strings to current code, so backup cannot claim they recover an original credential. Do not invent a secret provider or heuristic that treats arbitrary literal words as a real recovered secret.

The backup already preserves native rendered configuration, which can contain credentials, and selected literal settings. Keep private snapshot permissions and avoid secret values in summaries/diagnostics. A missing environment secret should not block integrity verification or copying a backup; rerender/reprovisioning may remain incomplete until the operator supplies it. Runtime start/readiness deliberately avoid resolving unrelated settings secrets (`tests/test_resource_pack_selection.py:162`).

### 8. Implementation revision alone is not a trustworthy exact-code identity

`implementation_revision` returns `git rev-parse HEAD` without checking dirty/untracked code; if Git is unavailable it hashes only `instance_lifecycle.py` (`scripts/instance_lifecycle.py:102`). It omits other actual modules and requirements. A successful Git lookup can therefore misleadingly label modified implementation as a clean commit.

The production Python modules import local modules from `scripts/`, stdlib and PyYAML. Operational wrappers and scenes are also under `scripts/`; examples include direct wrapper dispatch (`scripts/backup.sh:4`, `scripts/start.cmd:47`) and scene startup (`scripts/scenes/frpc-shared-tcp.sh:1475`, `scripts/scenes/frpc-shared-tcp.sh:1529`). Current `requirements.txt:2` pins PyYAML6.0.3. There are 37 files under scripts at audit time. No separate imported implementation package was found.

**Recommended minimal manifest:** sorted repository-relative membership and SHA-256 for actual `scripts/**/*.py`, `scripts/**/*.sh`, `scripts/**/*.cmd` plus `requirements.txt`, including extra untracked matching files; canonical aggregate digest; optional Git revision locator and a `clean` state true/false/unknown comparing this declared operational set with that commit. No source checkout payload, package manager or new release subsystem is required. Hash exact bytes with before/after membership and byte rechecks. A clean tooling set may use the commit to retrieve source and verify the manifest; docs/tests-only edits need not mark operational code dirty. Dirty/export backups remain valid captured evidence but require separately retained matching code; metadata must say HEAD alone is insufficient. Refusing an emergency data backup solely because code is dirty is a poor default.

The manifest is an integrity identity, not a bundled implementation. Missing/mismatched externally supplied code means recovery prerequisites are unmet, not that an otherwise intact snapshot is corrupt. Any new migration/recovery helper under scripts naturally enters this fixed glob scope. `tests/native_instance_acceptance.py` is test tooling outside that scope: retain the source checkout externally if replaying acceptance, but do not claim the production tooling manifest includes it.

**Loaded-code limitation:** the Python owner is long-lived and has already imported modules. Reading disk or Git HEAD after a hot update does not identify the code in memory. Stop before source updates must be contractual. A small guard can freeze the tooling manifest at owner creation and reject changed membership/bytes on later fresh preparations; generation backup retains its original manifest. This detects supported operational drift without claiming an attested memory image. It does not make concurrent edits during imports or arbitrary ABA writes supported.

### 9. External runtime and entry requirements remain explicit

Runtime lock records artifact hashes and coordinates, but not all artifacts have `download_url`; installer returns MANUAL when only `source` exists (`scripts/install_runtime.py:69`). Recovery must supply the original bytes or a trusted retrievable artifact matching the digest, not merely have network access. Java's current gate checks only the required major (`scripts/instance_lifecycle.py:41`); exact tested Java/build/platform detail belongs to captured admission reports. Python3.11+ and the pinned YAML dependency are prerequisites, not snapshot payloads.

External shared pack content, scene/frpc config, TLS material and entry binaries are not in selected native data/provenance. State that they remain conditional prerequisites for the corresponding public entry behavior. This task need not collect them or create a generic external-services registry. A full catalog entry address does not back up its DNS/tunnel/certificate infrastructure.

### 10. Same-path recovery and relocation need explicit different boundaries

The identity marker binds deployment UUID, instance ID and absolute repository/data/control/catalog paths (`scripts/instance_guard.py:29`). `registered_context` requires exact agreement (`scripts/instance_guard.py:41`), and general relocation/rebinding is not implemented: `adopt_context` only accepts an identical identity or the exact historical implicit-root migration (`scripts/instance_guard.py:98`). Do not restore stale PID/IPC/control evidence or delete markers to force adoption.

For the same surviving stopped instance, retain its identity/lease/control evidence and restore selected data/profile/settings deliberately. If recovering to a fresh root, record/review the original canonical binding as descriptive provenance; use explicit offline initialization/adoption only after deciding deployment continuity. Relocation or a second simultaneously existing recovery deployment requires its own identity/environment decision and native validation; old admission is preserved evidence, not automatic approval for a new host/network environment.

A practical trap: `load_deployment` iterates **all** catalog instances and reads every settings file and profile descriptor (`scripts/instance_context.py:430`). Copying the full catalog and only the selected profile/settings into an empty recovery checkout therefore may fail even before selecting the target. The selected-instance recovery procedure must either require those other source bundles externally or explicitly derive a selected-only working catalog while retaining the complete original catalog unchanged as evidence. Recommend the latter for an isolated recovery exercise: preserve selected UUID/ID and reviewed paths, set default to the selected ID, omit unrelated instances only in the separately created working catalog. This is a deliberate offline reconstruction, not mutation of archived evidence and not a full-deployment restore.

## Files Found / Affected Surface

| File | Role and likely impact |
| --- | --- |
| `scripts/instance_backup.py` | Captures immutable provenance, creates/verifies envelopes, current-layout inventory/freshness/prune. Main layout4 change. |
| `scripts/instance_context.py` | Admission2 byte-based decoding/report binding; exact catalog observation and source checks. |
| `scripts/instance_lifecycle.py` | Generation capture/persistence, tooling identity, startup/cold/outgoing snapshot integration. |
| `scripts/backup_instance.py` | Manual offline capture and final source checks; must include new capture dependencies. |
| `scripts/legacy_backup.py` | Standalone old3 verifier; must remain stdlib-only and independent of core. |
| `scripts/host_settings.py`, `scripts/apply_config.py` | Existing raw/resolve semantics to reuse; no secret precedence change needed. |
| `scripts/safe_paths.py`, `scripts/backup_policy.py` | Reuse local tree/path safety and pure archived path validation. |
| `scripts/instance_guard.py` | Existing identity constraints inform recovery; generic rebinding is out of scope. |
| `tests/test_instance_context.py` | Shared fixture issuer plus admission malformed/content/path/race tests. Changes affect paper/lifecycle/candidate fixtures. |
| `tests/test_instance_backup.py` | Layout4 roundtrip, source exactness, semantic binding, current/old retention and malformed payload tests. |
| `tests/test_deployment_backup_policy.py` | Frozen generation policy, manual source drift, leases and topology regression. |
| `tests/test_legacy_backup.py` | Old3 valid/corrupt/retired settings/cross-host verification, no mutation/imports. |
| `tests/test_instance_lifecycle.py`, `tests/test_native_instance_acceptance.py` | Production/candidate boundary and generation integration; do not turn candidate reports into admission. |
| `profiles/README.md`, `settings/README.md`, `docs/INSTANCE-SOP.md` | Schema, local-profile recovery, old3 migration, secret/tooling/external entry scope and isolated recovery procedure. |
| `.trellis/spec/backend/deployment-backup.md`, `instance-lifecycle.md`, `config-bundle.md` | Update executable contracts only after approved design/implementation. |

## Recommended Test Matrix

| Area | Required meaningful cases |
| --- | --- |
| Full catalog | Exact noncanonical whitespace/key order bytes retained; selected mapping agrees; full catalog contains multiple instances/default/timeouts/control; other state absent and truthfully labelled. |
| Catalog time | Launch generation retains original catalog after safe policy-only edit; copy still uses captured policy/bases; topology edit refuses; offline capture uses current exact bytes; source drift refuses before COMPLETE. |
| Admission2 | All categories; missing/unknown keys; malformed/uppercase digest policy; profile/runtime/config mismatch; platform/adapter gate; nonempty report hash; shared report copied once; conflicting duplicate mappings refuse. |
| Report safety | Traversal/absolute path, case alias, Windows reserved name, symlink/junction/hardlink/special file, own/other instance data/settings and generated/control overlap refuse. |
| Race handling | Admission parse/hash same-byte proof; report or catalog edit during capture; same-size replacement; manual edit after capture before publication refuses; generation edit after launch retains original frozen report. |
| Archive verification | Exact manifest/source/evidence set; missing/extra report; changed report hash with recomputed outer manifest still refuses inner admission binding; copied archive verifies without original checkout/paths/mounted backup disks. |
| External inputs | env refs deduplicated; literal setting requires no env; generated entry excluded; PACK_URL policy excludes stale env ref; missing placeholder requires external input; per-occurrence default handling; eager masked settings env ref retained; no environment access/value output. |
| Tooling | Stable sorted manifest; actual tracked/untracked files covered; clean commit matches; dirty/export state labelled; missing supplied source remains external prerequisite; file add/remove/change during capture refuses; source hot edit blocks fresh preparation without relabelling an old generation. |
| Format transition | Old3 does not satisfy freshness and is never pruned; new4 keep works; corrupt owned4 refuses; foreign/unknown histories preserved; standalone old3 preserves byte hashes and accepts retired source settings without current decoding. |
| Migration | Existing1 unchanged trusted reports can produce reviewed2; missing/stale/uncertain reports refuse automatic trust; no admission never fabricated; prior backup/source retained, old snapshots untouched. |
| Recovery exercise | Empty checkout + external matching tooling/runtime + captured selected sources/reports/data reconstructs selected instance; original full catalog remains unchanged; working selected-only catalog explicit; missing env prerequisite is reported without obtaining secret values; no production launch/admission claim. |
| Existing guarantees | Completion-last and private permissions; mirror independent outcomes; primary required; held lease dispatch; no online-copy fallback; native caches/JAR exclusions; candidate isolation remains unchanged. |

Unit fixtures are not native runtime admission. The current task is planning only, so this audit did not run a new production runtime or acceptance suite.

## External References

No external research was needed. All findings use repository evidence. Relevant declared tooling version: `requirements.txt` pins `PyYAML==6.0.3`; supported operational Python version is3.11+ per current lifecycle spec. Git commit/source availability and exact Java/runtime artifact retrieval remain external prerequisites, not newly researched compatibility claims.

## Related Specs

- `.trellis/workflow.md`: Phase1 planning artifact review precedes implementation approval.
- `.trellis/spec/backend/deployment-backup.md`: core current-layout-only snapshots, frozen generation/source checks, standalone history and admission-before-backup rules.
- `.trellis/spec/backend/instance-lifecycle.md`: immutable instance contexts, ownership/leases, current admission and candidate isolation.
- `.trellis/spec/backend/config-bundle.md`: unresolved settings, generated entry ownership, render precedence and source drift checks.

## Caveats / Not Found

- Current production instance has no admission according to supplied task context. This audit did not connect to it or reverify live state. It cannot produce a current admitted core backup through this design alone.
- No existing production admission migration utility or general restore/rebind command was found. Avoid implying that an existing tool can perform those actions.
- Suggested tooling glob scope covers operational project files, not OS binaries, interpreter modules, native clients, arbitrary dynamic extension loading or an in-memory attestation. Stop-before-source-update remains required.
- Snapshot integrity is not proof of trusted report authorship, secret availability, native version compatibility, current DNS/tunnel behavior or admission on a different host.
- Remaining product choices for design review: documented manual admission sealing versus a bounded candidate-output helper; exact naming of tooling/external-prerequisite metadata; whether the first implementation includes the owner-time hot-edit guard or only a supported-operation precondition. Recommended default is no migration helper unless needed, fixed operational manifest, and explicit stop-before-update plus captured-generation identity without a generic packaging system.
- Full catalog at provenance capture, layout4/current-only core, standalone historical3, and selected-only working-catalog reconstruction are recommended decisions, not implemented behavior.
