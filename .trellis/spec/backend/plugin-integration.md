# Plugin Integration

## 1. Scope / Trigger

Use when adding, upgrading or removing a Paper plugin in a public baseline.
Start here before upstream research. This spec connects the existing
[runtime](runtime-inventory.md), [configuration](config-bundle.md) and
[instance](instance-lifecycle.md) contracts; those documents own their detailed
validation rules. Operator deployment starts at
[INSTANCE-SOP.md](../../../docs/INSTANCE-SOP.md).

The reference baseline is `baselines/paper-26-2-b135/`: Paper 26.2 build 135,
Java 25, one selected native primary save and its normal dimensions per JVM.
ASP, Multiverse and per-map inventory/lifecycle integrations are excluded.
Changing the selected save does not isolate plugin data within an instance.
Separate catalog instances have separate plugin state.

## 2. Signatures and file owners

| Concern | Owner / reference |
| --- | --- |
| Public artifact declaration | `baselines/<profile>/runtime.lock.json` |
| Public configuration bytes | `baselines/<profile>/config/<native-relative-path>` |
| Template hashes and placeholders | `baselines/<profile>/config.lock.json` |
| Engine, Minecraft, Java and JVM contract | `baselines/<profile>/profile.json` |
| Deployment inputs actually consumed | Complete ignored `profiles/<profile>/` bundle selected by catalog v2 |
| Host coordinates and credentials | Ignored catalog and selected settings; follow configuration spec |
| Installed JARs and generated state | Catalog-selected instance directory; ignored by Git |

The four-piece baseline is a reference bundle. A Git pull does not synchronize
an existing local profile. Review and explicitly provision the complete local
bundle before applying it to a stopped instance; do not edit a private profile
and report the public baseline changed.

For the paths in `settings/instances.example.json`, after preparing the catalog
and local profile, the command shapes are:

```sh
python -B scripts/install_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/main --dry-run
python -B scripts/install_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/main
python -B scripts/verify_runtime.py --lock profiles/paper-26-2-b135/runtime.lock.json --server-dir instances/main
python -B scripts/apply_config.py --instance main --dry-run
python -B scripts/apply_config.py --instance main
python -B scripts/apply_config.py --instance main --check
```

Substitute the actual catalog paths/ID and prepared Python interpreter.
Writers require the exact declared offline root; previews never authorize an
undeclared write. Root-level locks and implicit `server/` defaults are retired.

## 3. Contracts and bounded research

### Resolve only the plugin-specific unknowns

Before reading upstream implementation, inspect the selected baseline and the
three linked contracts. Then establish:

1. Exact candidate release/build, official artifact location, declared
   Minecraft/Java compatibility and hard dependencies. Select the release
   before reading source; use its tag/commit instead of an unrelated default
   branch. Published compatibility is evidence to test, not proof of enablement.
2. Actual data folder and configuration keys for that version. Prefer packaged
   resources/documentation; read the relevant loader only when those leave a
   question unanswered. A plugin's name need not equal its data-folder name.
3. Files generated or rewritten at startup, and persistent player/claim/database
   state that must survive apply, restart, upgrade and rollback.
4. Commands, aliases, permission defaults and the small set of behavior changes
   required by the requested feature.

Record answers and remaining uncertainties in the existing task's research or
design notes when a task exists. Once these four questions are answered, turn
them into explicit configuration choices and acceptance checks. Further source
reading should resolve a named uncertainty or failed check. Do not enumerate
every optional plugin feature, repeat answered searches, or add unrelated chat,
economy, PvP or localization policy to an installation request. Use upstream
defaults for unspecified behavior and state that choice; ask only about choices
that materially change the requested gameplay. Do not leave requirements as
`TBD` while extending already sufficient research.

### Artifacts and configuration

- Runtime schema v1 entries require `id`, `kind: "plugin"`,
  `path: "plugins/<filename>.jar"`, `version`, `source` and `sha256`.
  Use a build-specific `download_url`; record `build`/`notes` when useful.
  Check available publisher hashes and compute SHA-256 from the chosen bytes.
  The lock parser checks URL syntax; rejecting moving `latest` endpoints is a
  review rule. Do not silently build from source when a release has no binary.
- Bundle only reviewed declarative files. A config manifest entry contains
  native-relative `path`, `class: "source"`, exact template `sha256` and declared
  `placeholders` (usually `[]` for ordinary plugin configuration). Recompute
  affected hashes from reviewed template bytes; retain existing placeholders.
- The manifest and template tree must agree. Generated identities, databases,
  player data and claim records are instance state even when their extension
  is `.yml` or `.json`. Check `scripts/apply_config.py:classify(relative)` with
  the actual paths/case. Its known-path rules are not a universal detector for
  a newly introduced plugin. Extend classification and refusal tests if a new
  state path would otherwise be accepted as source. Path depth matters:
  `plugins/<plugin>/<file>` is three components and falls through to source.
  Add the specific relative paths to `INSTANCE_PLUGIN_PATHS`
  in `scripts/apply_config.py` and match them in `classify`; do not widen the
  rule by file extension or plugin name. State comparisons use case folding
  on every platform: Windows can resolve `claimdata` to an existing `ClaimData`
  directory. Preserve original spelling for templates/destinations and keep
  the source-root allowlist unchanged. Test selected profile validation as
  well as direct classification so a source-labelled case alias cannot be
  planned for replacement. GP 16.18.7 player records are extensionless UUID
  files; use real native filename shapes in persistence fixtures.
- For a plugin that rewrites configuration, compare generated output in an
  isolated instance. Capture stable declarative output or document the precise
  post-boot drift and reapply behavior; never copy generated player state into
  the bundle just to make a directory match. Apply compares bytes, not YAML
  meaning. Do not promise post-boot `--check` cleanliness without checking it.
- Vendored data inputs are not exempt from the source-config contract.
  CoreProtect's `config/plugins/CoreProtect/blacklist.txt` is declared as
  `class: "source"` with exact bytes in `config.lock.json`, and its provenance
  header records the upstream URL, pinned commit/release, license, local trims
  and review trigger. CoreProtect treats `;` as a comment and `#` as a live
  entry, so provenance comments must use `;`; a `#` comment would change
  filtering behavior. Guard the reviewed trim policy against player names,
  `minecraft:iron_golem@*`, `minecraft:wandering_trader@*`,
  `minecraft:trader_llama@*`, and plain `#gravity`/`#hopper`/`#dispenser`
  entries, while retaining `#guardian`/`#cramming`/`#bonemeal` and the remaining
  `minecraft:<entity|block>@#<cause>` filters. Deduplicate with CoreProtect's
  normalization rules and preserve first-occurrence order. Re-review the
  upstream data, header, manifest hash and regression test whenever the plugin
  is upgraded or the file is re-vendored; do not auto-follow an upstream branch.
- A plugin with an in-place self-updater must have that updater disabled in the
  bundle before its JAR is hash-pinned; otherwise a successful boot can replace
  a locked file and make the next preflight fail. SkinsRestorer uses the
  `plugins/SkinsRestorer/noautoupdate.txt` sentinel (legacy `noupdate.txt`);
  bundle the empty file and declare it like any other source. The remote
  version check may remain enabled, because it does not rewrite the JAR.
- Keep live instances out of source research. Stop and back up with the prior
  valid sources before changing local locks/templates; follow the current
  [backup contract](deployment-backup.md). Retain compatible binaries and state
  for rollback. Git alone cannot reverse a plugin data migration.

### Permissions and command visibility

The baseline uses LuckPerms YAML storage. The only bundled group file is
`config/plugins/LuckPerms/yaml-storage/groups/default.yml`; there is no bundled
`player`/`admin` group hierarchy. Bukkit default permissions are enabled,
`enable-ops: true` and `auto-op: false`. Preserve existing explicit denials.
Do not add redundant positive nodes for every upstream default-true permission.
Per-player permission records and operator membership remain instance state.

`config/plugins/CommandWhitelist/config.yml` owns the ordinary-player command
list under `groups.default.commands`. A command must pass both this filter and
the plugin's effective permission checks. Listing it does not grant permission;
granting permission does not add it to the list. Review required aliases,
namespaced forms and subcommands against the pinned CommandWhitelist behavior;
do not assume its `subcommands` list grants permissions. Keep admin operations
out of the ordinary-player list and verify them with the intended operator.

Pinned CommandWhitelist 2.13.1 preserves namespaces in command labels and uses
literal allowlist membership. `claim` does not permit `griefprevention:claim`;
declare each supported form explicitly, including the selected aliases, and
test admin/economy exclusion in both forms. Its `subcommands` list is a denylist.

Concrete integration reference: commit `4e496ca` added CommandWhitelist by
changing the runtime lock, its config template, a LuckPerms setting and the
config lock. It illustrates the file set, not compatibility evidence for a
different plugin. Live LuckPerms edits to bundled group policy must be reconciled
into the source template or the next apply will replace them.

## 4. Validation and error matrix

| Check / condition | Expected result |
| --- | --- |
| Runtime verifier: declared files match, no extras | `OK`, exit 0 |
| Runtime verifier: missing, different or extra JAR | `MISSING` / `MODIFIED` / `UNMANAGED`, exit 1 |
| Installer: different bytes already at target path | `DRIFT`, exit 1; replace only with explicit `--replace` |
| Installer: missing artifact with fixed URL in dry-run | `INSTALL`, exit 1, no download/write |
| Runtime command missing required flags or unsafe lock/path | `ERROR:`, exit 2 |
| Config tree/hash/placeholder mismatch or known instance-state entry | Refusal, exit 2 |
| Config check: identical / different bytes | `UNCHANGED`, exit 0 / differences, exit 1; no writes |
| Plugin fails enablement or required command is blocked | Integration remains unverified even if all hashes match |

Removing an artifact from the lock does not delete its installed JAR. Move the
obsolete JAR outside scanned directories while stopped, preserve its data, then
verify. Follow upstream migration/uninstall rules for state changes.

## 5. Good / base / bad cases

- Base: add one fixed JAR and the required declarative configuration; retain
  upstream defaults for unrelated behavior and validate the requested feature.
- Good: a feature works for a non-op player, respects access boundaries for
  another player, and its saved state survives restart and repeated apply.
- Bad: testing only as op, treating `/plugins` visibility as ordinary-player
  acceptance, or reporting compatibility solely from a matching SHA-256.
- Bad: treating a soft dependency such as Multiverse as a required deployment
  component, or applying keys read from a different release branch.

## 6. Tests required

Use existing fixtures and extend them only for new behavior/boundaries:

```sh
python -B -m unittest discover -s tests -p test_verify_runtime.py -v
python -B -m unittest discover -s tests -p test_install_runtime.py -v
python -B -m unittest discover -s tests -p test_apply_config.py -v
```

- `ClassificationTests` and the manifest refusal cases in
  `tests/test_apply_config.py`: newly identified state paths are rejected even
  if a manifest labels them source, including mixed-case plugin/directory/file
  aliases through catalog-selected check and write entry points. Refusal must
  leave existing native state unchanged.
- `RepositoryConfigTests.test_committed_bundle_preserves_instance_state_on_repeated_apply`:
  the real baseline renders, subsequent check reports only `UNCHANGED`, and
  representative nonempty plugin state/settings retain their exact bytes
  across repeated writes. For GP include claim, counter and extensionless player
  records; empty directories cannot establish state preservation.
- `tests/test_coreprotect_blacklist.py`: parse the vendored blacklist with
  CoreProtect's normalization/comment semantics and assert the trim policy,
  duplicate-free namespaced filters, reviewed counts, manifest `source` class,
  empty placeholders and exact-byte SHA-256. Re-run it after any CoreProtect
  upgrade or blacklist re-vendor.
- Runtime fixtures cover inventory and installation behavior. Downloads in
  installer tests use local fixtures; these tests do not enable the real plugin.
- In a disposable declared instance, verify plugin enablement on the pinned
  Paper/Java combination, non-op command/access behavior, operator operations,
  clean stop/restart and persistence for the feature being introduced. Inspect
  post-boot config drift. Report any unperformed gameplay checks explicitly.
- Smoke instructions must name required arguments, tools, budgets and player
  roles. For GP 16.18.7, `/claim 5` needs a GOLDEN_SHOVEL for a new survival
  player and at least 121 unused blocks; the initial 100 blocks are insufficient
  for that command. Test both trust and revocation, with spawn protection and
  fresh-spawn PvP immunity controlled so they cannot mask a failed claim rule.
  GP's surface explosion rules also protect unclaimed blocks: test explosions
  below the effective sea level minus 7 with claimed/unclaimed controls and
  confirmed vertical claim coverage. The unclaimed control must lose blocks.
- When a compatible headless client is available, run these checks against a
  disposable real Paper world before deferring them to manual gameplay. Use
  two non-op protocol clients and the pinned plugin stack, record fixture-only
  host differences, and keep listeners on loopback. A test observer may set up
  blocks/positions and read server state; it must not manufacture protection
  events or change cancellation, trust or immunity to make an assertion pass.
  Pair denials with successful controls (trusted break/chest access, unclaimed
  PvP damage and underground explosion damage) and correlate fresh events with
  actual block, inventory and health changes. Plugin enablement is distinct
  from an operational Geyser/Bedrock entry.
- With an anti-cheat plugin active, confirm the headless client completes
  loading and teleport acknowledgement before testing interactions. A packet
  discarded before its Bukkit event is not a protection assertion. Fix client
  protocol state instead of granting bypass or disabling anti-cheat. Keep TNT
  chunks loaded and associate fresh explosion events without assuming a primed
  entity retains its exact spawn coordinates. See the recorded
  [GP validation](../../../docs/GRIEFPREVENTION-VALIDATION.md) for evidence and
  the limits of the tested client.
- Use gameplay-generated nonempty state for the integration persistence check:
  stop, compare hashes across two selected config applies, then create and
  verify a real backup revision. Restore into a separate empty directory,
  compare the restored file set and hashes, and restart clients against the
  restored world to verify claim ownership and trust. Synthetic unit fixtures
  remain regression coverage; they are not evidence of this runtime sequence.

Do not create one test per untouched upstream default or rerun the complete
lifecycle suite for a documentation-only change. Broaden checks when shared
runtime/config/lifecycle behavior changes.

## 7. Wrong vs correct

Wrong: inspect every option on upstream `master`, install a release from
another major line into `server/plugins/`, edit its generated config and call
the plugin integrated because it appears in `/plugins`.

Correct: choose the release, answer the four bounded questions, update the
baseline lock/templates/command policy, verify the bundle, explicitly provision
the local profile, and check the requested feature in an isolated instance.
Store version-specific findings with the task; promote reusable integration
rules here.
