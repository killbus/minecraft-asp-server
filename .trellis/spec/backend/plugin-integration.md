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
  (`scripts/apply_config.py:81`) and match them in `classify`
  (`scripts/apply_config.py:105`); do not widen the rule by file extension or
  plugin name.
- For a plugin that rewrites configuration, compare generated output in an
  isolated instance. Capture stable declarative output or document the precise
  post-boot drift and reapply behavior; never copy generated player state into
  the bundle just to make a directory match. Apply compares bytes, not YAML
  meaning. Do not promise post-boot `--check` cleanliness without checking it.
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
  if a manifest labels them source.
- `RepositoryConfigTests.test_committed_bundle_preserves_instance_state_on_repeated_apply`:
  the real baseline renders, subsequent check reports only `UNCHANGED`, and
  representative existing plugin state/settings retain their exact bytes.
- Runtime fixtures cover inventory and installation behavior. Downloads in
  installer tests use local fixtures; these tests do not enable the real plugin.
- In a disposable declared instance, verify plugin enablement on the pinned
  Paper/Java combination, non-op command/access behavior, operator operations,
  clean stop/restart and persistence for the feature being introduced. Inspect
  post-boot config drift. Report any unperformed gameplay checks explicitly.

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
