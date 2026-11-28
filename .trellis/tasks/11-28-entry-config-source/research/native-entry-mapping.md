# Research: Native entry configuration mapping

- Query: Which native Paper/Geyser fields can the catalog entry generate, and which validation, version, admission and candidate boundaries must remain?
- Scope: internal; planning and source inspection only
- Date: 2026-11-28
- Baseline: the committed deployment backup policy implementation described by this task PRD (`4acafb3`); line anchors below refer to the inspected source before implementation.

## Findings

### Files found

| File | Role |
| --- | --- |
| `scripts/instance_context.py` | Frozen `Endpoint`/`EntryContract`, catalog parsing, selected profile integrity and admission. |
| `scripts/paper_profile.py` | Strict YAML parser and the existing direct-Paper/NetherNet native semantic contract. |
| `scripts/select_resource_pack.py` | Shared Java Properties parser, including escapes, continuation and last-definition semantics. |
| `scripts/apply_config.py` | Manifest/template validation, placeholder resolution, no-write planning and offline application. |
| `scripts/instance_guard.py` | Exact declared profile/settings binding and canonical root lease for writers. |
| `scripts/instance_readiness.py` | TCP Java/signalling and UDP media listener ownership plus Java status readiness. |
| `scripts/check_scene.py` | Shared scene target comparison before sidecar creation. |
| `scripts/scenes/frpc-shared-tcp.sh` | Existing external sidecar target flags/defaults and invocation of scene preflight. |
| `config/server.properties` | Baseline Paper native template. |
| `config/plugins/Geyser-Spigot/config.yml` | Pinned Geyser native field names, forwarding/authentication invariants and comments. |
| `config.lock.json` | Hashes and placeholder declarations for exact template bytes. |
| `profiles/README.md` | Versioned complete profile and admission contract; no admission is shipped. |
| `tests/native_instance_acceptance.py` | Isolated candidate preparation/check/runtime boundaries and candidate provenance. |
| `tests/test_paper_profile.py` | Existing semantic, parser, binding and forwarding refusal cases. |
| `tests/test_instance_context.py` | Endpoint refusal cases and shared native/config fixtures. |
| `tests/test_native_instance_acceptance.py` | Candidate fixture endpoint rewriting and no-write checks. |
| `scripts/instance_backup.py` | Production snapshot provenance already captures selected entry coordinates. |

### 1. Recommended generated fields: four values, with native binding addresses retained

`EntryContract` contains Java, signalling and media `Endpoint` values plus a normalized advertised endpoint string (`scripts/instance_context.py:160`, `scripts/instance_context.py:194`). The minimal supported mapping is:

| Catalog source | Proposed reserved placeholder | Exact native destination | Generated type |
| --- | --- | --- | --- |
| `entry.java_target.port` | `PAPER_SERVER_PORT` | `server.properties` effective `server-port` | ASCII decimal properties value |
| `entry.signalling_target.port` | `GEYSER_SIGNAL_PORT` | `plugins/Geyser-Spigot/config.yml`, `bedrock.port` | YAML integer |
| `entry.media_target.port` | `GEYSER_MEDIA_PORT` | Same YAML, `bedrock.webrtc-port` | YAML integer, explicitly `1..65535` |
| `entry.geyser_advertise_address` | `GEYSER_ADVERTISE_ADDRESS` | Same YAML, singleton `bedrock.signaling.advertise-addresses` | Quoted string inside one-element YAML list |

Existing fields are fixed at `config/server.properties:63`, `config/server.properties:64`, `config/plugins/Geyser-Spigot/config.yml:18`, `config/plugins/Geyser-Spigot/config.yml:22`, `config/plugins/Geyser-Spigot/config.yml:25`, and `config/plugins/Geyser-Spigot/config.yml:59`. Only the advertised address is currently a placeholder, declared at `config.lock.json:70`; the properties template's declarations at `config.lock.json:165` currently cover only management secret and pack URL.

Do not derive `server-ip` or `bedrock.address` by simply copying target hosts. A target is a connection destination; a bind address expresses the listener policy. The present baseline intentionally has empty Paper bind and IPv4 wildcard Geyser bind. `_bind()` accepts an exact target IP or an unspecified address of the same family, with empty string additionally allowed for Paper (`scripts/paper_profile.py:94`). One Geyser `bedrock.address` must accept both signalling and media targets (`scripts/paper_profile.py:185`). Preserving profile ownership plus compatibility checking avoids silently narrowing or widening interface exposure.

This also means target hosts are not unused: they constrain native bind compatibility, drive readiness connections/listener matching and remain scene backend coordinates. A same-family wildcard can accept two different loopback IPs; an exact bind can only accept matching target addresses. Different address families cannot both satisfy the current single Geyser bind check. No new bind-setting schema is necessary for this task.

Generate media as its actual port, even when it equals signalling. Native `webrtc-port: 0` is an existing shorthand for the signalling port (`scripts/paper_profile.py:180`; template comment at `config/plugins/Geyser-Spigot/config.yml:24`). Retaining semantic acceptance of installed shorthand is compatible with explicit generation; the selected source-template binding must still require the generated media placeholder, so changing only `media_target` works.

### 2. Endpoint, wildcard, IPv6 and port constraints

The current parser and catalog rules are the authority (`scripts/instance_context.py:170`, `scripts/instance_context.py:401`):

- Endpoint input is a nonblank string with no control characters or unpaired surrogates (`scripts/verify_runtime.py:19`), `host:port`, bracketed IPv6, no URL path/query/fragment/userinfo, no whitespace, backslash or `${`.
- Ports are `1..65535`. Targets use `local=True` and must be literal loopback addresses. `localhost`, `0.0.0.0` and public IPs are not target alternatives. Examples of invalid target tests are at `tests/test_instance_context.py:295`.
- `Endpoint.__str__` brackets colon-bearing hosts. `urlsplit().hostname` supplies host spelling; the parser is not a general DNS validator or a DNS/address-usability check. Do not promise canonical IPv6 compression or resolution. Scope-qualified local IPv6 is not explicitly rejected by an additional project rule; this research did not execute version-specific parser probes.
- Advertised hosts have the parser's `[A-Za-z0-9_.:-]+` allowlist, and an explicit port is required by this project even though Geyser comments describe optional ports. Hostnames are permitted without network lookup; the parser does not establish public routability.
- Java TCP port may not equal signalling TCP port or reserved entry ports `25566`, `25567`, `25564`, `8000`. Signalling and media may not use these reserved ports. Java TCP and media UDP equality is not rejected; signalling TCP and media UDP equality is the baseline. Do not invent an all-three-ports-distinct requirement.
- `_bind()` permits only exact-address or same-family wildcard matches (plus empty Paper bind). The more conservative listener conflict matcher also treats IPv6 wildcard as potentially dual stack and recognizes IPv4-mapped listener addresses (`scripts/instance_readiness.py:40`). That conflict-detection behavior is not permission to accept an incompatible native bind.

For generated values, use the already parsed `EntryContract` representation, not a second endpoint parser or direct raw JSON substitution. Decimal ports and the normalized advertised endpoint exclude YAML quoting/control injection under the current grammar. Continue to parse the rendered YAML to enforce types: quoted port interpolation must fail.

An IPv6 example cannot be claimed to be fully working solely because catalog parsing succeeds. Baseline Geyser `0.0.0.0` does not accept an IPv6 target under `_bind()`, and the current media relay trust setting is IPv4-specific. Host address-family changes need a compatible reviewed profile and native acceptance evidence.

### 3. Coupled Geyser and Paper options are independent contract invariants

The existing semantic reader enforces these fields (`scripts/paper_profile.py:153`, `scripts/paper_profile.py:161`, `scripts/paper_profile.py:166`):

- Paper `online-mode=false`, status enabled, RCON/management/query disabled; PROXY protocol enabled; Velocity and Bungee forwarding configuration stays in the currently admitted direct-Paper state.
- Geyser transport `nethernet`, `clone-remote-port=false`, signalling `builtin`, STUN discovery disabled, no built-in HTTPS material.
- Java authentication `online`, direct connection and HAProxy support enabled.
- Signalling HAProxy and trusted proxy lists empty; media `webrtc-proxy-protocol-relays=["127.0.0.1"]`; prefer-signalling-proxy-address and Waterdog forwarding disabled; Bedrock login validation enabled.

These must remain profile-owned invariants checked by shared semantics. They are not values derivable from four endpoint coordinates. In particular:

- `clone-remote-port` could replace the generated Geyser port; its fixed false value is essential. The template explains automatic fallback from built-in signalling to NXS if Java and signalling collide (`config/plugins/Geyser-Spigot/config.yml:32`).
- Media relay entries identify trusted sender addresses, not Geyser's listening target. Do not rewrite the relay list to `media_target.host`. Advertise-addresses must name the publicly reachable relays under this mode (`config/plugins/Geyser-Spigot/config.yml:294`).
- Geyser direct connection makes remote Java connection fields irrelevant; no `java.address`, `java.port` or invented `remote.*` mapping is warranted (`config/plugins/Geyser-Spigot/config.yml:256`).
- Authentication cannot be inferred from installed Floodgate, endpoint addresses or a future Velocity design. Preserve exact current authentication/UUID behavior.
- `advanced.bedrock.broadcast-port` is commented as no longer relevant to NetherNet (`config/plugins/Geyser-Spigot/config.yml:269`). It is outside the generated-field set.

### 4. Minimal mapping and exact selected-template contract

Prefer one neutral module containing the reserved names and pure entry-to-string projection. It should not import host settings or the instance context loader; pass the already parsed entry and avoid a `host_settings`/`instance_context` import cycle. Version-specific placement belongs in each selected complete profile's templates and lock. The only implemented readiness/semantic adapter remains `paper-geyser-nethernet-v1` (`scripts/instance_context.py:29`).

No dynamic adapter registry, arbitrary dotted-path mapping JSON, schema inheritance or version-family guessing is needed. Currently only the root Paper 26.2 build 135 / Java 25 bundle exists; `profiles/` contains its README, not complete 26.3/1.21 profiles. The pinned Geyser artifact is `2.12.1-SNAPSHOT`, build `b1302-cbd42b8a0c47cef046b408411508c67f82cd8e3c` (`runtime.lock.json:41`). A future version that uses the same supported native schema can provide its own complete templates/locks and evidence; incompatible native fields need a separately reviewed semantic adapter change.

Generic manifest validation is insufficient to establish that a selected profile supports entry generation. `read_manifest()` checks declared entries/placeholders but does not require native files or bind placeholders to fields (`scripts/apply_config.py:100`). `plan()` only resolves tokens it actually encounters (`scripts/apply_config.py:212`, `scripts/apply_config.py:236`). A literal baseline port could pass today's semantic comparison while ignoring tomorrow's entry change, and a reserved token in a YAML comment could look like support without affecting the field.

Recommended fixed contract for the supported profile:

1. Require the four reserved placeholders, each declared only in its owning file; disallow defaults for them. Validate actual occurrence, not just manifest declaration.
2. Require exactly one occurrence of each reserved token across the selected template bundle and require its effective native slot to contain exactly that token. A declaration in an unrelated file, placeholder in a comment only, concatenated placeholder, missing native field or literal native port refuses before writes.
3. Parse raw templates with the same safe readers. `${PAPER_SERVER_PORT}` is a string to the Properties parser; `${GEYSER_SIGNAL_PORT}` and `${GEYSER_MEDIA_PORT}` are valid plain YAML scalars before rendering; the advertised string remains quoted. Compare parsed raw slots with the exact token strings and the advertised list with the exact one-element token list. Existing Java Properties last-definition semantics mean shadowing the generated field with a later literal is detected; YAML duplicate/alias/merge/tag refusal is retained.
4. If implementation chooses sentinel rendering, keep exact token occurrence and slot validation too; a literal sentinel value must not masquerade as a generated source. Direct raw-template parsing avoids this extra ambiguity for the current syntax.
5. Reject reserved names from settings, explicit CLI assignments and environment presence, including equal supplied values, before resolving references or rendering. Keep unrelated placeholder precedence. `GEYSER_ADVERTISE_ADDRESS` is the same reserved name after migration, but now supplied exclusively by entry.

One downside of exact occurrence rules is deliberate rigidity: a future profile needing a second real native consumer of one coordinate requires a reviewed extension. That is appropriate for the one currently implemented native schema and safer than silently allowing arbitrary template placement.

### 5. Shared generated semantic check before writes

The current `_read_semantics()` cannot be called directly during preparation: it opens installed files and requires a pinned installed Geyser JAR before checking fields (`scripts/paper_profile.py:139`). Production `validate_semantics()` additionally requires admission (`scripts/paper_profile.py:119`). Offline preparation is deliberately allowed before runtime/admission (`scripts/instance_guard.py:144`).

Factor parsing and semantic evaluation without weakening those wrappers:

- Add bytes/text parsing entry points behind existing path readers. Preserve strict YAML duplicate/alias/merge/tag/type handling (`scripts/paper_profile.py:20`) and the Properties parser's continuation, Unicode escapes, UTF-8/Latin-1 and last-definition behavior (`scripts/select_resource_pack.py:83`). Do not introduce simplified regex parsing or temporary rendered files.
- A pure semantic function accepts parsed properties, Paper global YAML, Geyser YAML, Spigot YAML and the selected entry. It validates generated endpoint values, bind compatibility and the existing coupled invariants, and computes the same critical fingerprint. It must not read runtime, admission, environment or filesystem state.
- Installed production wrapper keeps current admission, installed-file/path checks and pinned Geyser requirement. Candidate wrapper keeps its isolated runtime verification and uses the same pure semantic function through the installed reader.
- Selected apply/check/dry-run validate the complete rendered payload map, including `server.properties`, `config/paper-global.yml`, `plugins/Geyser-Spigot/config.yml`, `spigot.yml`, before `apply(results)` writes any destination. Missing required native files refuse, even if a generic manifest can otherwise render them.
- Remove the redundant selected-settings coordinate equality at `scripts/paper_profile.py:191`; the replacement is the reserved-input refusal and native-versus-entry check. Do not remove native advertised-address matching at line 188.
- Generated validation is stricter than installed byte equality: native reformatting and installed `webrtc-port: 0` can still pass semantic preflight, while newly generated profile output uses the explicit media port.

This catches malformed types, swapped mappings, incompatible binds and coupled forwarding drift before the first write. It does not make multi-file replacement a transaction: current apply performs per-file temporary write plus replacement (`scripts/apply_config.py:298`). Preserve the existing operational/offline boundary and do not describe this change as an atomic bundle transaction.

### 6. Read-only consumers and downstream boundaries

- `apply_config --check`/`--dry-run` must use the selected context for reserved generation without entering the write lease path, creating registration/control files, or requiring installed runtime/admission. Current flags bypass `offline_writer` (`scripts/apply_config.py:321`), so merely passing the writer's returned context solves only mutation, not preview.
- Generic read-only artifact checks with no entry-owned placeholders can retain existing behavior. A bundle containing reserved placeholders cannot use generic environment/default fallback; it needs a declared selected entry or an explicit refusal. Reading an unrelated settings document must not silently select another instance.
- `validate_profile_bundle()` currently verifies template hashes and settings-name declarations without resolving environment secrets (`scripts/instance_context.py:484`). Add the supported template binding gate there so startup/candidate validation refuses stale pre-migration profiles even if installed files happen to match baseline coordinates. Shared pure support should keep this path read-only and avoid resolving management credentials.
- Production lifecycle preflight validates installed runtime, Java, admission/native semantics, provenance and listeners (`scripts/instance_lifecycle.py:65`). Startup/switch must not call apply or repair entry drift. Existing `validate_sources()` compares the frozen entry/catalog state (`scripts/instance_context.py:548`), so editing entry while an owner is alive remains drift; stop, edit, explicitly apply and restart.
- Scene validation compares explicitly provided Java and signalling targets to the catalog and requires PROXY mode (`scripts/check_scene.py:14`). The shell still has independent MUX defaults/flags and invokes that check before sidecar creation (`scripts/scenes/frpc-shared-tcp.sh:1464`). This task does not automatically rewrite frpc, HAProxy, public DNS/TLS or media relay configuration. An entry port edit can therefore require updating external scene inputs; document that limitation.
- Readiness remains TCP Java/signalling plus UDP media ownership (`scripts/instance_readiness.py:171`) and Java status with a PROXY v2 header (`scripts/instance_readiness.py:275`). Matching generated files does not prove public client login, network routing or real-IP behavior.

### 7. Admission, candidate and provenance implications

Changing templates requires recomputing their lock hashes. Changing the config lock invalidates existing admission through exact `config_lock_sha256` comparison (`scripts/instance_context.py:514`). Do not refresh admission hashes automatically or claim unchanged semantics is native acceptance evidence. No production admission exists in the tracked profile tree, and this task must not create one. A catalog entry-only edit does not itself change the config-lock digest, but it still requires explicit stopped apply and installed semantic validation, with native/network evidence appropriate to the new coordinates.

Candidate preparation must stop manually patching native ports and duplicate settings addresses. The current fixture does that at `tests/test_native_instance_acceptance.py:56`. It should set an independent candidate catalog entry, remove the reserved settings input, and prepare native files via the same supported generation path in isolated scratch. Keep explicit candidate authorization, independent UUID, disjoint paths, source/candidate port separation and different advertised address (`tests/native_instance_acceptance.py:197`). Do not add implicit apply to candidate startup/check.

`CandidateDeployment.select()` already calls `validate_profile_bundle()` before making its in-memory candidate admission (`tests/native_instance_acceptance.py:170`). `CandidateServices.prepare()` verifies runtime and reads shared installed semantics; `--check` suppresses Java execution (`tests/native_instance_acceptance.py:279`). Preserve these gates and labels after refactoring the pure checker.

Production `capture_context_provenance()` already embeds selected entry in `catalog.json` (`scripts/instance_backup.py:236`), so the production layout3 model can capture the new sole source without redesign. Candidate `_capture()` currently includes selection and backup policy but omits entry (`tests/native_instance_acceptance.py:251`). Once settings stop duplicating advertised coordinates, add selected entry to the candidate's separate labelled provenance envelope as well. Candidate catalog/topology revalidation already compares `entry` (`tests/native_instance_acceptance.py:322`); no admission elevation is needed.

### 8. Focused acceptance evidence to require in implementation

- Change all three ports independently plus advertised host/port; one selected apply produces the four native fields and leaves bind/auth/PROXY settings unchanged.
- Equal and unequal duplicate settings/CLI/environment values refuse, including retired env references without resolving them first; unrelated credential refs remain unresolved at source/preflight checks.
- Missing/unused/misplaced/defaulted reserved token, literal baseline port, shadowed properties key, quoted YAML numeric port, malformed/duplicate/alias YAML and wrong singleton address shape all refuse before writes.
- Empty Paper bind and compatible exact/wildcard IPv4/IPv6 binds retain existing semantics; wrong family or one Geyser bind unable to serve both targets refuses. Do not label these fixture cases native IPv6 support.
- A generic unrelated read-only bundle still works; selected previews use exact catalog context and write nothing, including no lease, output, admission or registration artifacts.
- Preparation succeeds without installed runtime/admission; production run/switch continue refusing stale/missing admission and installed endpoint drift.
- Root bundle and a separately declared complete profile use their own templates/locks; unsupported mapping is rejected without inventing a new supported release.
- Candidate snapshots contain candidate entry; candidate preparation uses generated fields and retains source isolation, separate labels and read-only no-Java check behavior.
- Snapshot provenance preserves the selected catalog entry plus settings/templates/lock and actual installed files; no old snapshot rewrite is required.

### Related specs

- `.trellis/spec/backend/instance-lifecycle.md`: exact profile admission, native semantics, read-only preflight, candidate safety and lifecycle ownership.
- `.trellis/spec/backend/config-bundle.md`: manifest/template resolution, source safety, offline selected writer binding and read-only commands. Its current entry-does-not-inject and duplicate-values examples must change after implementation.
- `.trellis/spec/backend/frpc-scenes.md`: externally supplied shared targets, sidecar composition and preflight; preserve separate scene scope.
- `.trellis/spec/backend/deployment-backup.md`: selected catalog/settings/template provenance and historical separation.

### External references

No external pages were fetched. The native field descriptions above come from the repository's pinned Geyser template comments and current semantic checks, not from unverified documentation for another Geyser release. No network research was performed.

## Caveats / Not Found

- No runtime or Windows tests were executed. Research only read tracked source/spec/example files and wrote this task research file; no real host settings, saves, admission or service state was inspected or changed.
- There is no complete tracked 26.3/1.21 profile and no shipped admission record. Version-label examples are not evidence of working runtime/native-schema compatibility.
- The endpoint parser's syntactic acceptance does not establish DNS resolution, public routability or relay trust compatibility. Existing IPv6 parsing is not equivalent to end-to-end IPv6 admission.
- External scene/frpc/media relay inputs remain separate consumers; the proposed four generated native fields are the bounded scope, not a full network deployment generator.
- Exact template token placement is a recommended contract for this task, not behavior already present in the current generic manifest code.
