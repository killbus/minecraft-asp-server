# Generate native entry configuration from the deployment catalog

## Goal and user value

Configure shared entry coordinates once in `instances.json.entry`. Explicit
offline application derives the selected instance's native ports and advertised
address. Operators no longer repeat the same coordinates in instance settings;
startup still checks the installed result before accepting traffic.

## Background and confirmed facts

Baseline: `main` at `4acafb3`. Catalog2 and deployment-owned backup policy are
already implemented; their Windows/native acceptance remains pending. The user
authorized design, independent review, correction and design delivery. This task
entered implementation after explicit approval of the final summary on 2026-11-28.

At the planning baseline, settings supplied the advertised address, templates
contained fixed ports, and startup compared both native files and the settings
address to entry (`scripts/paper_profile.py:156-194`). Apply discarded the offline
guard's selected context (`scripts/apply_config.py:334-338`), and read-only rendering
bypassed selection. Full findings and baseline anchors are
in [rendering evidence](research/rendering-evidence.md) and
[native mapping](research/native-entry-mapping.md).

Only the root Paper 26.2 build 135 profile and the
`paper-geyser-nethernet-v1` semantic reader exist. The version-independent catalog
does not establish compatibility with 26.3 or 1.21. Template/lock changes make
existing digest-bound admission stale (`scripts/instance_context.py:514-521`).
Current backups also require admission (`scripts/instance_backup.py:212`).

## Requirements

- **R1 — Single input owner.** Entry generates `PAPER_SERVER_PORT`,
  `GEYSER_SIGNAL_PORT`, `GEYSER_MEDIA_PORT` and `GEYSER_ADVERTISE_ADDRESS` from the
  parsed entry contract. The generated media port is explicit, including when it
  equals the signalling port. Settings retain other values, secret references
  and resource-pack policy; `values` names are template inputs, not implicitly
  environment variables.
- **R2 — Profile-owned placement and semantics.** Each selected complete profile
  declares the four tokens in their exact supported native slots, once each,
  without defaults. Validate raw template bindings and the complete rendered
  native semantic contract before replacement. Listener binds, authentication,
  forwarding and relay trust stay profile-owned; incompatible binds refuse.
  Generic schemas, automatic bind widening and new native adapters are excluded.
- **R3 — Explicit duplicate migration.** Reject reserved names in settings,
  CLI assignments or render-command environment, including equal, empty and
  unused inputs. Identify source/key and removal action without disclosing
  values. Detect duplicates before resolving unrelated credential references.
  Ordinary precedence and resource-pack ownership remain unchanged. Settings
  rejection is shared across current consumers; narrow stop/status remains
  usable and does not acquire rendering dependencies.
- **R4 — Explicit selected application.** Add `--instance ID` for apply/check/
  dry-run, using selected profile/settings/destination paths. Reject mixing it
  with explicit raw path flags. Keep raw mode as an exact-declaration adapter,
  including previews; no missing/invalid-catalog fallback. Preserve root leases,
  original-checkout binding, path/state protection and stopped-B preparation
  while known owned A runs. Use one coherent captured input set for one plan.
- **R5 — Distinct evidence boundaries.** Check/dry-run share selected rendering
  and validations but create no files or leases. Explicit `--artifact` permits
  only generic read-only byte comparison with no reserved inputs/placeholders,
  no catalog dependency and no deployment/admission claim. It may compare any
  path allowed by existing artifact path checks. Startup/switch validate actual
  installed native files and admission; neither implicitly applies config.
- **R6 — Migration and captured evidence.** Document prior-release stop/backup
  before upgrading templates/lock, duplicate removal for all instances, explicit
  offline application and renewed native admission before startup. Preserve
  layout3 and standalone legacy boundaries. Candidate provenance must include
  entry (`tests/native_instance_acceptance.py:251-260`); archived settings must
  not be decoded under new current-settings rules. Rollback restores a matched
  source/native/admission set, not just the retired settings value.

## Acceptance criteria

| ID | Requirement | Observable result |
| --- | --- | --- |
| AC1 | R1, R2 | With only entry changed, selected apply derives all three distinct test ports and the advertised host/port; explicit media output also works for equal signal/media ports. A second apply is unchanged. |
| AC2 | R2 | Root and separate complete-profile fixtures use their own locks/templates. Missing, misplaced, shadowed, unused or defaulted reserved tokens, literal baseline ports and bad rendered types refuse before any native replacement. |
| AC3 | R2, R5 | Shared pure checks reject bind/address-family mismatch and coupled authentication/forwarding drift. Installed semantic equivalence (including valid media port zero shorthand) remains accepted; actual endpoint drift refuses startup without rewriting. |
| AC4 | R3 | All four reserved settings/CLI/environment keys refuse, including equal/empty/unused cases and unset retired references, before unrelated secret resolution. Ordinary precedence and resource-pack regressions pass. Source/preflight checks do not resolve credentials. |
| AC5 | R4, R5 | Selected and exact raw apply/check/dry-run agree. Missing/v1/invalid catalog, wrong raw paths/settings and mixed selectors refuse. Explicit artifact check works for an unrelated ordinary bundle despite absent/broken catalog, writes nothing, rejects all reserved use and reports only artifact comparison. |
| AC6 | R4, R5 | Previews leave directory inventories unchanged, including absent roots/control paths. Offline apply works before installed runtime/admission. Held/uncertain ownership and unsafe paths refuse; the writer holds its existing root lease through all replacements. |
| AC7 | R4 | After initial source capture, controlled changes to catalog, settings, descriptor, either lock or template bytes/membership (including while awaiting the lease) refuse before first native replacement. Capture itself rechecks already observed sources. Hashing and rendering use the same template bytes. Mid-publication failure reports possible partial application; no batch-rollback claim. |
| AC8 | R5, R6 | Changed config lock invalidates old admission; apply never manufactures evidence. Current startup/backup stay gated, and stop/status still work with retired settings/environment. |
| AC9 | R6 | Current layout3 and separately labelled candidate provenance record their selected entry with unresolved settings/templates/lock. Old valid layout3 with the retired settings key still verifies as captured evidence; legacy history stays outside core. |
| AC10 | R6 | Examples/SOP/spec updates explain ownership, selected and artifact commands, external scene inputs, exact admission invalidation, migration ordering and matched-set rollback without claiming native/version acceptance. |

## Out of scope and delivery limits

Velocity is deferred because it adds performance cost; no further research or
extra JVM. No concurrent server operation, new Minecraft/Geyser support,
automatic external frpc/HAProxy/DNS/TLS/media relay generation, schema migration
framework, multi-file transaction, or automatic restore/admission is included.

No actual host settings, saves, backup history or control state are read or
changed for this task. Windows runtime tests remain paused by user request.
Implementation validation uses a disposable Linux candidate; Windows/native
acceptance and host rollout are separate gates. The previous backup task remains
open for its pending acceptance.

## Delivery status

Scope is converged; no blocking product questions remain. Technical contracts
and trade-offs are in [design.md](design.md); ordered work and verification are
in [implement.md](implement.md). [Independent review](research/design-review.md)
passed after correcting the pre-lease source baseline and candidate fixture
generation boundary. The final summary was explicitly approved on 2026-11-28.
The approved contract is implemented and executable specs are synchronized.
Final Linux discovery passed: 535 tests, 531 passed and 4 Windows-only skips.
[Independent implementation review](research/implementation-review.md) passed
after corrections. Final Linux evidence is recorded in
[verification.md](research/verification.md); Windows/native acceptance and host
rollout remain pending, so the task stays in progress.
