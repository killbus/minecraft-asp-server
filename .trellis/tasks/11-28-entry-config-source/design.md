# Design: catalog-owned native entry generation

Status: approved on 2026-11-28; implemented candidate, Windows/native acceptance pending.
Baseline: `4acafb3`. Requirements and acceptance IDs: [PRD](prd.md).

## 1. Ownership and native mapping

The existing parsed, immutable `EntryContract` is the only input owner for the
following values. Use its decimal ports and formatted advertised endpoint;
do not parse raw catalog strings a second time or resolve DNS.

| Catalog source | Reserved template name | Native slot |
| --- | --- | --- |
| `entry.java_target.port` | `PAPER_SERVER_PORT` | `server.properties` / `server-port` |
| `entry.signalling_target.port` | `GEYSER_SIGNAL_PORT` | Geyser `bedrock.port` |
| `entry.media_target.port` | `GEYSER_MEDIA_PORT` | Geyser `bedrock.webrtc-port` |
| `entry.geyser_advertise_address` | `GEYSER_ADVERTISE_ADDRESS` | Geyser `bedrock.signaling.advertise-addresses`, singleton list |

Geyser lives at `plugins/Geyser-Spigot/config.yml`. Templates interpolate ports
as numeric YAML scalars and quote the advertised string. Generate explicit media
port even when it equals signalling; installed semantic checks may still accept
the existing zero shorthand if its effective port matches entry.

`server-ip` and Geyser `bedrock.address` remain profile-owned (baseline empty
Java bind and `0.0.0.0` Geyser bind). Local target addresses are reachability
constraints, not bind instructions. Retain exact or same-family wildcard checks
and empty Java bind support. One Geyser bind must serve both targets. An IPv6
target may require a different compatible profile; generation does not widen
listeners or establish IPv6/native compatibility.

Authentication, PROXY protocol, trusted relays, direct connection, management
credentials and resource packs are independent. Preserve the currently supported
coupled semantic contract, including clone-remote-port false, builtin signalling
and fixed forwarding/trust checks. Do not derive remote Java fields in direct
connection mode. External scene/frpc/HAProxy/media relay inputs remain explicit;
changing entry may require changing those inputs separately before launch.

## 2. Small shared seams

- Add neutral `scripts/entry_config.py` for the reserved-name set, input conflict
  checks and pure entry-to-string projection. It must not import host settings,
  the context loader or filesystem/parsing consumers. Pass already decoded entry
  objects; avoid a circular dependency or a general mapping framework.
- Factor a bytes parser behind `select_resource_pack.read_properties` and a
  bytes/text parser behind `paper_profile.read_yaml`. Keep file wrappers and
  their path checks. Preserve Java escaping/continuation/encoding/last-definition
  behavior and strict YAML type/duplicate/alias/anchor/merge/tag rejection.
- In `paper_profile`, separate a pure evaluator of parsed Properties, Paper
  global YAML, Geyser YAML, Spigot YAML and entry from installed-file/runtime/
  admission wrappers. Preserve the existing critical semantic fingerprint.
  The pure evaluator does no I/O, environment or admission work.
- A supported-template binding validator uses those same parsers and captured
  template bytes. `validate_profile_bundle` invokes it without resolving secrets;
  use a local import at the context/profile boundary if necessary to avoid
  module-initialization cycles. Selected rendering invokes it on its captured
  bytes too. Do not duplicate parsing in the renderer or use temporary files.
- Keep production `validate_semantics` admission and installed runtime/file
  checks. Keep the candidate installed reader's separate runtime/evidence gates.
  Only remove the obsolete settings-address equality; native-versus-entry
  comparison remains mandatory.

No catalog2/settings1/config-lock1 version bump, generated sidecar, adapter
registry or selectable interpretation mode is needed. Old duplicate inputs are
an explicit migration error under the new code.

## 3. Exact template contract

For the currently supported native schema, every selected profile must contain
the four native files: `server.properties`, `config/paper-global.yml`,
`plugins/Geyser-Spigot/config.yml` and `spigot.yml`.

Each reserved name must be declared once in its owning file's manifest entry,
with no default value (omitted or null only). Each exact token must occur once
across the entire selected template bundle. Parse raw template bytes and require
the effective native slot from section 1 to equal that exact token; advertised
addresses must equal the one-element token list. Properties last-definition
semantics detect a later literal shadowing the generated port. YAML duplicate
keys remain invalid. A token in a comment, concatenated token, literal current
port or misplaced declaration is not supported mapping.

After interpolation, parse all four rendered native files and run the full pure
semantic evaluator before any replacement. This catches quoted numeric ports,
incompatible binds and coupled-option drift even when token placement is valid.
The strict occurrence rule deliberately requires a reviewed extension if a future
native schema needs another consumer of the same value. A distinct profile using
the current schema is supported structurally; this does not admit a new release.

## 4. Commands and evidence boundaries

Preferred operator workflow, with an instance declared in catalog2:

```text
python -B scripts/apply_config.py --instance legacy --dry-run
python -B scripts/apply_config.py --instance legacy
python -B scripts/apply_config.py --instance legacy --check
```

`--instance ID` selects with `for_start=False` from the repository catalog and
obtains all source/settings/destination paths from that context. It is mutually
exclusive with explicit `--server-dir`, `--config-dir`, `--lock`, `--settings`;
track explicit presence separately from parser defaults. `--check` and
`--dry-run` are mutually exclusive. Ordinary `--set` remains available.

Raw path mode remains an exact-declaration adapter, including read-only calls.
It uses original registered-checkout resolution or an exact unmarked catalog2
declaration, requires the selected settings path explicitly as today, and uses
the same generated inputs and plan as selected mode. No invalid selection or
raw declaration may fall back to artifact rendering. No-argument mutation does
not gain an implicit no-catalog mode.

`--artifact --check` or `--artifact --dry-run` explicitly selects the old generic
byte-comparison capability, subject to existing source/path/native-save checks.
It is incompatible with `--instance` and with application. It does not load a
catalog, determine whether the target is a declared instance, acquire leases or
assert operational consistency. It may compare a safe path even within a
declared root; output is labelled `artifact comparison`. A malformed unrelated
catalog does not block it. It rejects reserved names in templates, manifest
declarations/defaults, settings, CLI and environment. Ordinary bundles still
work without catalog2. This explicit boundary avoids pretending to prove root
non-membership while ignoring an unreadable catalog.

Both selected previews build the same validated plan as apply but do not acquire
leases or create directories, control files, registration, admission or native
output. They need settings credentials required for rendering, but no installed
runtime, prepared save or admission. Results are point-in-time observations;
they neither reserve the root nor certify a live deployment.

Exit codes: 0 for successful apply/dry-run or unchanged check; 1 for check byte
differences; 2 for invalid input, detected source drift or apply failure. Print
`ERROR:` without traceback or input/secret values. Distinguish refusal before
native replacement from an error after partial publication; do not equate every
exit 2 with no filesystem effects.

## 5. Inputs, capture and publication

The selected write path is:

1. Parse flags/CLI assignments and snapshot the process environment once. Reject
   reserved CLI/environment presence, including empty/unused names. Shared raw
   settings decoding rejects reserved keys before resolving `env:` references.
   Errors name the source/key and instruct removal in favor of catalog entry.
2. Resolve initial context with existing strict catalog/path rules and build an
   immutable source snapshot as part of initial selection, **before acquiring
   the write lease**. Capture catalog, settings, optional profile descriptor,
   runtime/config locks and all template bytes/fingerprints and bundle membership.
   Decode/use captured locks; hash and render the same captured template bytes.
   Recheck observed sources and `validate_sources(context)` at capture completion
   so context and snapshot describe one accepted input set. A source changed
   before it is first observed is simply part of initial acquisition; changes to
   already captured sources must refuse, not silently refresh the baseline.
3. On mutation, enter canonical `offline_writer` and retain its yielded fresh
   context. Compare initial and fresh original-checkout binding, selection,
   entry, settings, profile and relevant deployment state, **plus every captured
   source fingerprint and template membership from step 2**. Neither identity
   equality nor `validate_sources` alone covers lock/template changes. Keep using
   the initial captured bytes after these checks, never replace them with a new
   post-lease source set. Read-only calls use the equivalent declared context
   and captured snapshot without a lease. Verify profile sources, classification,
   declared placeholders, paths and exact template bindings against that snapshot.
   Do not acquire a deployment lease or block stopped B solely because known
   owned A runs; existing ownership/launch checks remain in force.
4. Resolve ordinary inputs using the frozen environment: CLI > settings > env >
   allowed default. Preserve neutral canonical `PACK_URL` under resource-pack
   policy and its current CLI conflict behavior. Supply generated values as a
   separate rendering input; reserved tokens never use ordinary precedence.
   Do not print/store resolved secrets outside the intended native files.
5. Build all rendered payloads, validate their full semantics, check destinations
   and compute CREATE/UPDATE/UNCHANGED. Recheck selected sources and captured
   fingerprints before returning a preview or before first replacement.
6. Under the root lease, recheck source fingerprints/declaration and destination
   safety before each changed-file replacement. Use existing temporary-file plus
   `os.replace` publication; retain the lease through completion. Report an
   interruption after publication starts as potentially partial, with explicit
   reapply/check guidance. Do not manufacture admission or registration.

Catalog editors do not honor root leases. Rechecks detect observed drift and
captured bytes prevent hash/render races; this is not a transaction with external
editors. A change after a check or a later I/O failure can leave a partial native
bundle. Startup's existing semantic/admission checks and explicit operator
reapply are the recovery boundary, not automatic rollback. Lease control files
may be created on a refused writer; no-native-replacement is the relevant
prepublication guarantee. Previews, in contrast, have no write side effects.

Reserved environment rejection belongs to render commands, not to arbitrary
startup/status/stop environment scanning. Current full-context consumers reject
reserved settings through the shared decoder; source/preflight/backup paths
still do not resolve unrelated credentials. Narrow stop/status loaders remain
independent so operators can stop an old owner before migration.

## 6. Admission, backups and candidate harness

Update the three port slots, manifest declarations/hashes and remove the
advertised value from the settings example together. The new config-lock digest
invalidates old admission even if default ports are unchanged. Offline preparation
may precede admission; production run/switch/current backup retain their gates.
No script automatically updates admission hashes or writes acceptance records.

Production layout3 already captures entry, unresolved settings, templates and
locks, with native files in the data snapshot. Preserve this format and validate
archived source documents as captured evidence, not as new current settings.
An old layout3 containing `GEYSER_ADVERTISE_ADDRESS` must still verify if its
envelope/hashes are valid. No rewrite or legacy decoder is added to core.

Add entry to candidate `_capture()`'s separately labelled provenance. Candidate
fixture preparation must set independent candidate entry and use explicit shared
generation in isolated scratch; remove manual native-port patching and duplicate
settings injection. Expose a module-internal no-write plan builder accepting an
already validated context, captured sources and environment snapshot. The test
fixture first calls `load_candidate(..., authorized=True)` and candidate
`select(..., for_start=False)` to establish isolation, then calls the shared
builder and a separate fixture writer restricted to that authorized scratch.
Production CLI selection/guards do not participate in this test-only write path;
the fixture is not a new operator command, `--repository` option or production
guard bypass. The runtime harness's check/prepare/start paths never render.

Preserve source/candidate UUID, root, backup-base, port and advertised-address
separation, pre-write authorization/isolation, shared runtime checks, read-only
no-Java check mode and no production admission. Shared capture rechecks must use
the candidate's declared catalog/context, not substitute the production catalog.
Candidate startup/check must not gain implicit config application.

## 7. Operator migration and rollback

1. While the prior code/profile/settings/admission still match, stop the old
   owner and take/verify any required backup with that prior release. Preserve
   the matched source set and native files. Upgrading the lock first can block
   current backup because its admission will be stale.
2. Upgrade code and each affected complete profile's templates/config lock.
   Retain catalog2, IDs, paths, backup policy and ordinary settings. Remove all
   reserved keys from every instance's values, render CLI/service environment
   and old operator snippets; put their authoritative values only in entry.
3. For every affected stopped instance, run explicit selected dry-run, apply and
   check. Review external scene/relay inputs separately. Bind mismatch requires
   a compatible reviewed profile, not a generated wildcard workaround.
4. Obtain required exact-profile/platform native evidence and reviewed admission
   before run/switch. No actual host migration, Windows test, native acceptance or
   admission creation is part of this design task. An entry-only edit need not
   change lock admission, but still requires stopped apply, semantic checks and
   network/native evidence appropriate to the new coordinates.
5. If rolling back, stop the owner and restore compatible code, templates/locks,
   settings, native configuration and admission/evidence together. Keep catalog2
   and current ownership/backup protections. Restoring the retired value alone
   under new code is intentionally rejected. Restore commands remain operator
   work governed by the existing SOP, not automatic behavior of apply.

## 8. Review and implementation limits

Use AC1-AC10 from the PRD as the design and implementation checklist. Scope is
limited to source generation and preserved validation boundaries. Independent
design review is recorded in `research/design-review.md`. Executable specs now
describe the approved implementation. Independent implementation review and
Linux verification are recorded in `research/implementation-review.md` and
`research/verification.md`; neither grants Windows/native admission or host rollout.
