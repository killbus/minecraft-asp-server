# Research: Selected entry configuration rendering

- Query: How can explicit offline configuration application derive entry parameters from catalog2 while preserving previews, independent artifact checks, source safety and admission boundaries?
- Scope: internal; read-only source inspection, no runtime tests or host configuration access
- Date: 2026-11-28

## Findings

### Current code and specifications

| File | Relevant responsibility and anchors |
| --- | --- |
| `scripts/apply_config.py` | Manifest decoder at 102; CLI overrides at 154; settings reference resolution at 171; ordinary precedence at 188; interpolation at 212; complete no-write plan at 236; per-file atomic application at 299; CLI guard selection at 321; execution at 344. |
| `scripts/host_settings.py` | Shared settings decoder at 71; duplicate JSON/schema/keys/value validation without resolving secrets. |
| `scripts/instance_guard.py` | Original registered checkout resolution at 41; exact unmarked catalog declaration at 64; root lease and offline writer at 144. |
| `scripts/instance_context.py` | Frozen `EntryContract` at 194 and `InstanceContext` at 218; preparation selection at 279; strict catalog2 entry parsing at 401; profile source verification at 484; admission digest checks at 514; selected source drift at 548. |
| `scripts/paper_profile.py` | Bind reachability at 94; installed Java ports at 156; Geyser ports/bind/advertise at 180; obsolete duplicated settings-coordinate check at 192. |
| `scripts/instance_backup.py` | Snapshot selected-source capture at 205; catalog entry already included at 236; capture source rechecks at 241. |
| `config/server.properties` | Java bind is blank at 63, port is literal 25565 at 64. |
| `config/plugins/Geyser-Spigot/config.yml` | Bind is literal 0.0.0.0 at 18, signalling port 19132 at 22, media sentinel 0 at 25, advertised address placeholder at 60. |
| `config.lock.json` | Geyser entry currently declares only GEYSER_ADVERTISE_ADDRESS at 75; server.properties declares independent management secret and pack placeholders. |
| `settings/instances.example.json` | Four entry coordinates, current catalog2 structure and one root-profile adapter. |
| `settings/minecraft-server.example.json` | Duplicated advertised address at 4 plus secret reference and optional resource-pack policy. |
| `tests/test_apply_config.py` | Existing generic precedence and rendering suite at 107 onward; full committed-bundle application preserving instance data at 695. |
| `tests/test_instance_guard.py` | Exact raw path, same lease and original checkout protection; explicit selected settings requirement at 77. |
| `tests/test_paper_profile.py` | Installed semantic checks; explicit duplicated-setting requirement at 98 must change. |
| `tests/test_instance_context.py` | Shared prepared fixture currently replaces advertised placeholder and stores duplicated settings; source/admission drift coverage. |
| `tests/native_instance_acceptance.py` | Calls shared profile source validation at 179, uses candidate semantic reader and revalidates captured input at 302; never production admission. |

Related specs are `.trellis/spec/backend/config-bundle.md`, `instance-lifecycle.md`,
`deployment-backup.md`, and `single-world-start.md`. They currently describe the
intentional duplicate and generic read-only mode. Updating only examples would
leave executable startup and source-validation contracts inconsistent.

### Current call chain and useful seams

Actual apply enters `offline_writer(...)` in `apply_config.py:334`, but discards
its yielded context. `_execute` then rereads path arguments and settings. This is
the narrowest integration seam: retain the guard's fresh context and render
from its selected paths, `entry` and raw settings document.

The guard resolves the marked root through its original catalog, or an exact
unmarked declaration in the repository. It acquires the canonical root lease,
reloads the declaration, checks identity/declaration equality, proves prior
launch exit, and validates supplied configuration/settings paths. It does not
acquire a deployment lease: the established contract allows preparing stopped B
while a known owned A runs. Root exclusion must remain held through rendering,
validation and every destination replacement. No new admission or adoption
side effects are needed for application.

`--check` and `--dry-run` currently skip this entire context path and call the
same `_execute`. `--check` compares rendered bytes and returns 1 for differences;
`--dry-run` returns 0 after printing statuses. Neither creates leases. They are
not semantic or admission checks. A selected preview needs the same selected
inputs and conflict checks as selected apply without opening a lease.

The production renderer is currently CLI-driven; repository searches found no
other production caller of `plan`, `render` or `_execute`. `instance_context`
imports only `classify` and `read_manifest` for source validation. Unit tests
mostly exercise `main`; the full-bundle test does so against a declared fixture.
Operator invocations appear in `docs/INSTANCE-SOP.md:78`,
`docs/SINGLE-WORLD-SOP.md:203` and `docs/ASP-SOP.md:98` and need synchronized
selected-mode examples.

### Minimal generated parameter set

Use a small pure entry projection with a fixed reserved-name set. It should
return strings for Java port, Geyser signalling port, Geyser media port and
GEYSER_ADVERTISE_ADDRESS. Placeholder names for the three new port values must
be fixed by design. Keep the existing advertised-address name to make migration
errors directly actionable. Render the explicit media port even when it equals
the signalling port; do not retain a second operator-controlled zero sentinel.

Do not derive bind addresses from target hosts in this iteration. `_bind`
accepts the exact target or a wildcard of the same IP family, and Java accepts
blank. Geyser has one `bedrock.address` for both signalling and media listeners.
The accepted parent design direction is ports plus advertised address, with
profile-owned bind policy and retained reachability checks. A loopback IPv6
catalog may therefore require a profile with a compatible bind; changing
target ports does not promise to make an incompatible profile usable.

Profile templates map these semantic values to native fields. The current
configuration manifest can declare the new placeholders without a separate
profile mapping schema. Template hashes and the config lock must be regenerated
together. Authentication, forwarding, resource packs and management secrets
remain independent configuration. Do not infer them from entry.

### Explicit selected and artifact command boundary

Recommended selected UX is `apply_config.py --instance ID [--check|--dry-run]`.
Resolve catalog2 with `select(..., for_start=False)`, then take all profile,
settings and destination paths from that context. Reject simultaneous raw
`--server-dir`, `--config-dir`, `--lock` or `--settings`; parser defaults must not
hide whether a conflicting flag was explicitly supplied.

Keep raw mutation only as the existing exact-declaration adapter. Supplied paths
must still match the declared context under the root lease; it receives the
same generated entry values as selected application. A raw or selected failure
must not fall back to ordinary value precedence or generic artifact behavior.

An explicit read-only `--artifact` switch is easier to reason about than
automatic mode selection. Make it incompatible with `--instance` and actual
application. It can retain destination byte comparison without generating
entry values; reject reserved entry placeholders/defaults and reserved user
inputs. Label the output as artifact comparison, never selected deployment
consistency or admission. General bundles with ordinary placeholders remain
testable without catalog2.

There is a design choice that cannot be solved by optimistic detection:
proving that an arbitrary path is outside *all declared roots* requires reading
a valid declaration. If an existing catalog is invalid, a generic check cannot
both ignore it and prove non-membership. Choose and document one policy:

1. Strict target exclusion: artifact comparison inspects any existing relevant
   catalog/identity markers, refuses malformed evidence and any declared/marked
   destination; missing catalog may still permit unrelated generic artifacts.
2. Explicit artifact semantics: no operational context claim, no writes and no
   reserved parameters; marker ancestry can be rejected independently, but do
   not claim complete exclusion from unreadable declarations.

The first matches a hard requirement that artifact roots be outside declared
instances. The second preserves independent artifact checks during unrelated
catalog damage. Do not implement silent fallback from a malformed selected
catalog in either case. A pure source-lint artifact mode avoids destination
membership but would be a different operation from today's `--check`.

### Conflicts and ordering

Current precedence is CLI > resolved settings > process environment > manifest
default (`apply_config.py:188`). Preserve it only for ordinary names.

For reserved entry names, reject presence, not disagreement: equal values,
empty CLI/environment values and `env:...` references all count as a duplicate.
Reject settings keys through the shared raw decoder so startup, application,
candidate source checks and current backup cannot retain two owners. The
narrow status/stop loader does not read instance settings and remains usable
during this migration. Report key/source and migration action without printing
supplied values or resolved secrets.

Inspect raw settings and parse CLI assignments before resolving arbitrary
credential references. Thus a retired entry key reports migration even if it
contains an unset `env:` reference. Check reserved environment keys by membership
in the environment, including the empty string. The ordinary unused `--set`
behavior tested at `tests/test_apply_config.py:170` may stay unchanged, but an
unused reserved entry override must refuse. A reserved manifest default also
must not provide an alternate source.

Generated values should be an explicit rendering input, separate from the
operator CLI dictionary. Resolve reserved placeholders only from that input;
never inject into ordinary overrides and rely on priority to suppress mistakes.
Apply, selected check and selected dry-run should call one no-write plan builder.

### Source capture, drift and publication

`validate_sources(context)` already detects profile/settings changes and
re-decodes the full catalog to compare entry, topology, policy and protected
paths (`instance_context.py:548`). Reuse it around selected plan construction
and immediately before the first destination write. The guard's existing
pre-lease versus post-lease identity comparison alone does not compare entry
or settings bytes, so it is insufficient for this new rendering dependency.

Capture each template once and hash/render those same bytes. Current `plan`
hashes a file and later reads it again at lines 268 and 278. A selected render
should not validate old template bytes then render replacement bytes. Capture
the config-lock bytes, settings and profile identity coherently; recheck source
fingerprints/selection before publication. Freeze the selected environment
values for one plan so the rendered files use one set of resolved inputs.

There is no all-files transaction today: `apply` uses independent temporary
files and `os.replace`. A write failure can leave some updated native files.
Retain honest failure reporting and the runtime semantic refusal; do not claim
atomic batch rollback. Source drift detected before publication must write no
configuration; if checked between writes, specify that later refusal may leave
a partial application requiring explicit reapply. Catalog editors do not take
these leases, so leases alone cannot prove a static source snapshot.

### Startup, admission, backups and migration

Remove `paper_profile.py:192`'s requirement to compare the duplicated settings
address, while retaining the installed native address/port/bind checks at
156-190. Startup and switch must still inspect actual installed files without
implicitly applying. Shared rejection of retired settings keys makes migration
failure explicit before startup.

Preparation must use `for_start=False`; it may validate profile sources, but
must not call production semantic/admission checks that require installed
runtime and a prepared save. `validate_profile_bundle` checks runtime-lock
metadata and source manifests, not installed runtime, yet also reads the shared
settings decoder and thus needs coordinated conflict semantics.

Admission binds the exact config-lock digest (`instance_context.py:521`). New
port placeholders and template hashes invalidate previous admission even if
default coordinates render to equivalent behavior. Neither apply nor tests
should rewrite admission. Current backup capture also calls admission validation
at `instance_backup.py:212`; migration must take any required admitted backup
before upgrading profile sources, not promise a new current snapshot between
template changes and re-admission.

Backup layout3 already records selected entry, unresolved settings, templates
and config lock, while actual native configuration is in the data snapshot.
No layout bump or generated secret expansion in provenance is needed. Template
changes and removal of retired settings keys must not cause archived verification
to run the current shared decoder against historical settings: historical
layout3 remains evidence of its captured generation. Standalone legacy remains
outside core.

Migration should stop/save/back up using the prior valid source set, update the
tracked profile templates/lock, remove reserved keys from every instance settings
and shell/service environment, apply each affected stopped instance explicitly,
inspect installed configuration and regain exact-profile admission before
run/switch. Rollback restores the compatible code/profile/settings/native config
set; do not simply put an old duplicated value back under the new decoder.

### Required validation after design approval

- Selected apply/check/dry-run and exact raw adapter derive identical values;
  independent instances/profiles receive the same entry semantics at their own
  native fields. Missing/stale admission does not block offline preparation.
- Every reserved name in settings/CLI/environment refuses, including equal,
  empty and unused inputs; conflict detection precedes secret resolution.
- Ordinary precedence and resource-pack behavior stay covered by existing tests.
- Selected mode rejects mismatched raw arguments and broken catalog; explicit
  artifact mode follows the chosen exclusion policy and cannot generate entries.
- Leased writer uses original registered checkout and exact unmarked declaration;
  held root/uncertain launch refuses; previews create no locks or markers.
- Edit catalog entry, settings, profile, manifest or template during selection/
  planning and require refusal before first configuration write. Test the
  hash-then-read race using controlled hooks, not timing sleeps.
- Native drift still fails semantic preflight; startup never rewrites; profile
  bind incompatibility is reported rather than silently widened.
- New lock makes old admission stale; offline preparation does not synthesize
  admission; snapshots retain captured entry and old historical verification.

## External References

None required. This is a repository contract and call-chain investigation.
No new Velocity, Paper or Geyser version support is asserted.

## Caveats / Not Found

- Only the root baseline bundle is committed under this checkout; `profiles/`
  contains documentation, so cross-profile behavior needs distinct test fixtures.
- No runtime or Windows tests were run; Windows runtime testing remains paused.
- No actual settings, native worlds, backup histories or admission files were read
  or changed. All findings are planning evidence, not implementation or acceptance.
- The artifact invalid-catalog exclusion policy remains a design decision; the
  parent received the tradeoff before this research was finalized.
