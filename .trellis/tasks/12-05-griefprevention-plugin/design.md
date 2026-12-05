# Design: Integrate GriefPrevention Plugin

## §1 Context

This task adds the official GriefPrevention 16.18.7 plugin to the
`paper-26-2-b135` baseline. The repository already has a lock-driven runtime
installer and a manifest-driven configuration renderer. GriefPrevention is a
plain Bukkit/Paper plugin: it ships no configuration resource, stores all state
under `plugins/GriefPreventionData/`, and rewrites `config.yml` on every enable
from its own defaults plus the values it reads.

The design therefore has two distinct problems:

1. deliver a reproducible plugin JAR into the instance;
2. deliver a declarative configuration that survives the plugin's own rewrite
   and does not accidentally become a carrier for claim/player state.

Upstream facts and verified URLs/hashes are in
`research/upstream-griefprevention.md`.

The repository's current plugin-integration contract is
`.trellis/spec/backend/plugin-integration.md` (added in `0ef01c0`). It owns the
four bounded upstream questions, the artifact/config file-owner map, the
generated-state rule, the LuckPerms/CommandWhitelist boundary and the
validation matrix. This design must be read as an application of that spec, not
as a second source of integration rules.

## §2 Scope and Non-Goals

### In scope

- `baselines/paper-26-2-b135/runtime.lock.json`: one pinned plugin artifact.
- `baselines/paper-26-2-b135/config/plugins/GriefPreventionData/config.yml`:
  the normalized declarative template.
- `baselines/paper-26-2-b135/config.lock.json`: the template hash.
- `baselines/paper-26-2-b135/config/plugins/CommandWhitelist/config.yml`:
  player command allowlist.
- `scripts/apply_config.py`: generic classification of GriefPrevention runtime
  data directories and path-specific generated files.
- `tests/test_apply_config.py`: classification/refusal and committed-template
  assertions.
- `docs/INSTANCE-SOP.md`: current operator documentation and smoke checklist.
  `docs/ASP-SOP.md` is historical and must not be modified.

### Non-goals

- A custom claim plugin in `extensions/`.
- GriefPrevention 17/18 (master) or a source build of 16.18.8.
- Message localization or a bundled `messages.yml`.
- Vault/economy, claim-block purchase/sale, or a second permission group.
- Per-world claim modes (the baseline has one native survival world).
- Changes to launch, lifecycle, backup, entry, resource-pack, or scene scripts.
- Modifying the historical `docs/ASP-SOP.md`, including its plugin table; current
  guidance is `docs/INSTANCE-SOP.md` plus
  `.trellis/spec/backend/plugin-integration.md`.
- Live deployment to `minecraft-server.lan`.
- Any change to `prd.md`, `.trellis/spec/`, or unrelated baseline files during
  implementation.

## §3 Module Boundaries and Responsibilities

| Module | Responsibility | Must not do |
| --- | --- | --- |
| `baselines/paper-26-2-b135/runtime.lock.json` | Declare the pinned plugin artifact, path, version, source URL, download URL and SHA-256. | Download, adopt a hash, or record `latest`/`lastStableBuild`. |
| `baselines/paper-26-2-b135/config/plugins/GriefPreventionData/config.yml` | Declarative server policy as template bytes. | Contain player data, claim data, `messages.yml`, schema markers, or lock files. |
| `baselines/paper-26-2-b135/config.lock.json` | Hash and declare the one GriefPrevention source template. | List runtime data paths or plugin JARs. |
| `baselines/paper-26-2-b135/config/plugins/CommandWhitelist/config.yml` | Player-visible command surface for the `default` group. | Grant admin commands to non-op players or duplicate permission logic in LuckPerms. |
| `scripts/apply_config.py` | Generic source/instance classification and byte rendering, including path-specific generated-state refusal. | Contain GriefPrevention-specific policy or read the plugin's runtime data. |
| `tests/test_apply_config.py` | Prove source/instance refusals and that the committed template carries the policy. | Require a running server, a live plugin, or network access. |
| `docs/INSTANCE-SOP.md` | Tell an operator the pinned version, data directory, policy, post-boot drift behavior, and smoke checks. | Invent a second source of truth for versions or hashes; restate the historical ASP plugin table. |

### §3.1 Plugin-owned runtime state

The plugin owns and may create:

```
plugins/GriefPreventionData/config.yml          # normalized by the plugin at enable
plugins/GriefPreventionData/messages.yml        # generated English messages
plugins/GriefPreventionData/PlayerData/         # per-player claim blocks and state
plugins/GriefPreventionData/ClaimData/          # claim records and _nextClaimID
plugins/GriefPreventionData/_schemaVersion
plugins/GriefPreventionData/softMute.txt
plugins/GriefPreventionData/bannedWords.txt
```

Only `config.yml` is a source template. Everything else is instance state:
never copied into `config/`, never listed in `config.lock.json`, and preserved
by the existing backup target rather than by the configuration bundle. The
`plugin-integration.md` §3 rule applies: generated state is instance state even
when its extension is `.yml`, and the classifier must refuse these paths if a
manifest labels them source.

### §3.2 Configuration ownership boundary

GriefPrevention normalizes `config.yml` at enable time. That is acceptable and
expected: the plugin owns its native YAML semantics, exactly like Geyser. The
repository owns the **input** policy bytes; the plugin owns the **post-boot
normalized** bytes. `apply_config.py` is a pre-boot renderer, so its `--check`
contract is evaluated against the last applied template, not against a file the
plugin rewrote while running. The implementation must **measure** post-boot
`--check` behavior in the disposable instance and record the exact result
(`UNCHANGED` or the byte differences that produce `UPDATE`); the design does not
promise post-boot cleanliness.

## §4 Dependency Direction

```
baselines/<profile>/runtime.lock.json
        │  (explicit --lock)
        ▼
scripts/verify_runtime.py  ──read-only──►  instance/plugins/*.jar
scripts/install_runtime.py ──write──────►  instance/plugins/*.jar

baselines/<profile>/config/ + config.lock.json
        │  (explicit --config-dir / --lock / --settings)
        ▼
scripts/apply_config.py  ──write──►  instance/plugins/GriefPreventionData/config.yml

GriefPrevention (third-party) ──reads/writes──► instance/plugins/GriefPreventionData/

tests/  ──reads──►  baselines/ + scripts/ (no reverse dependency)
docs/   ──describes──►  the above (no runtime dependency)
```

Rules:

- No production script imports or calls GriefPrevention code.
- No baseline file reads instance state; the flow is one-way.
- No plugin-specific branch is added to `install_runtime.py` or
  `verify_runtime.py`; the lock already drives both.
- `apply_config.py` only gains generic classification patterns (directory names
  and a path-specific generated-file set). It does not gain GriefPrevention
  policy logic beyond naming the state paths the plugin actually creates.
- `.trellis/spec/backend/plugin-integration.md` governs the integration
  workflow; it is read-only in this task. `docs/INSTANCE-SOP.md` is the current
  operator entry point; historical `docs/ASP-SOP.md` is not a dependency.
- Tests may import `apply_config` and read baseline bytes; the baseline must not
  import tests.

## §5 Artifact Contract

### §5.1 Version decision

Pin **16.18.7** from Modrinth.

- Upstream `README.md` marks version 16 as the production-recommended line and
  says 17+ contains breaking changes not for production.
- 16.18.8 exists as a GitHub tag but publishes no binary asset; building it
  would introduce a Maven toolchain and an unreviewed build provenance.
- Modrinth 16.18.7 metadata includes Minecraft `26.2` and Paper-compatible
  loaders.

[ASSUMPTION] 16.18.7 actually enables on Paper 26.2 build 135. This is not
guaranteed by metadata; AC2 is the gate. If it fails, stop and escalate rather
than silently moving to 18.x.

### §5.2 Lock entry

Add exactly one artifact:

```json
{
  "id": "griefprevention",
  "kind": "plugin",
  "path": "plugins/GriefPrevention-16.18.7.jar",
  "version": "16.18.7",
  "source": "https://modrinth.com/plugin/griefprevention",
  "download_url": "https://cdn.modrinth.com/data/O4o4mKaq/versions/dGfCZHqk/GriefPrevention.jar",
  "notes": "Modrinth 16.18.7 release; SHA-512 verified against Modrinth; sha256 computed from the pinned bytes.",
  "sha256": "<computed from the downloaded JAR>"
}
```

- The path is explicit about the version so a future upgrade cannot silently
  reuse the old filename.
- `download_url` is build-specific; no `latest` endpoint.
- `install_runtime.py` must remain the only writer. Verification must run
  against a directory where the JAR is already installed.
- `runtime.lock.json` describes inventory, not enablement or compatibility.

### §5.3 Provenance

The implementer downloads the Modrinth file once, verifies the Modrinth SHA-512
from `research/upstream-griefprevention.md`, computes SHA-256, and records it.
The locked bytes are then verified by `install_runtime.py` and
`verify_runtime.py`; no hash is adopted from a running server.

## §6 Configuration Contract

### §6.1 Template path

The only GriefPrevention entry in `config.lock.json` is:

```json
{
  "path": "plugins/GriefPreventionData/config.yml",
  "class": "source",
  "sha256": "<sha256 of the committed template>",
  "placeholders": []
}
```

The path comes from `DataStore.java` in 16.18.7 (`plugins/GriefPreventionData`),
not from the plugin name. `plugins/GriefPrevention/config.yml` would be ignored
by the plugin.

### §6.2 Template generation

1. In a disposable `.tmp/` scratch server, install the Paper 26.2 runtime and
   the pinned GriefPrevention 16.18.7 JAR.
2. Enable the plugin with no pre-existing `config.yml`, let it reach `Done`,
   and stop the server.
3. Capture the plugin-written `plugins/GriefPreventionData/config.yml`.
4. Apply the explicit policy values from §7 to that captured document.
5. Boot the scratch server a second time and confirm every explicit value is
   preserved in the rewritten `config.yml`.
6. Commit the second-boot output as the baseline template, compute its SHA-256,
   and write the `config.lock.json` entry.
7. Run `apply_config.py --check` twice without a boot in between; both passes
   must be `UNCHANGED`.

[ASSUMPTION] The plugin's writer is stable enough that the second-boot output
is a suitable source template. Byte-level round-trip is preferred. If the
plugin reorders keys between boots, the committed template is still the
post-edit second-boot output, and AC4 verifies value preservation rather than
byte identity.

### §6.3 Why the full normalized document

A partial template would be expanded by the plugin at enable, so the committed
bytes and the runtime bytes would diverge immediately. Using the plugin's own
normalized document keeps the explicit policy visible, keeps comments/headers
consistent with the plugin's expectations, and makes the diff reviewable.

### §6.4 Excluded files

Do not add any of these to `config/` or `config.lock.json`:

- `plugins/GriefPreventionData/messages.yml`
- `plugins/GriefPreventionData/PlayerData/**`
- `plugins/GriefPreventionData/ClaimData/**`
- `plugins/GriefPreventionData/_schemaVersion`
- `plugins/GriefPreventionData/softMute.txt`
- `plugins/GriefPreventionData/bannedWords.txt`

The plugin generates them. The existing backup target captures them as instance
state. `messages.yml` stays English by decision R7.

Per `plugin-integration.md` §3, these are generated state even when their
extension is `.yml`; the classifier and refusal tests must reject them if a
manifest labels them source. `plugins/GrimAC/messages.yml` remains a legitimate
source template, so the rule is path-specific to
`plugins/GriefPreventionData/`, not a global `messages.yml` rule.

## §7 Basic Policy

Only the keys below are deliberate policy. The template will contain the
plugin's full key set, but these are the values the task owns and verifies.

| Key | Value |
| --- | --- |
| `GriefPrevention.Claims.Mode.world` | `Survival` |
| `GriefPrevention.Claims.InitialBlocks` | `100` |
| `GriefPrevention.Claims.BlocksAccruedPerHour` | `100` |
| `GriefPrevention.Claims.MaxAccruedBlocks` | `80000` |
| `GriefPrevention.Claims.MaximumNumberOfClaimsPerPlayer` | `0` |
| `GriefPrevention.Claims.AutomaticNewPlayerClaimsRadius` | `4` |
| `GriefPrevention.Claims.PreventTheft` | `true` |
| `GriefPrevention.Claims.PreventButtonsSwitches` | `true` |
| `GriefPrevention.Claims.LockWoodenDoors` | `false` |
| `GriefPrevention.Claims.LockTrapDoors` | `false` |
| `GriefPrevention.Claims.LockFenceGates` | `true` |
| `GriefPrevention.Claims.ProtectCreatures` | `true` |
| `GriefPrevention.Claims.ProtectHorses` | `true` |
| `GriefPrevention.Claims.ProtectDonkeys` | `true` |
| `GriefPrevention.Claims.ProtectLlamas` | `true` |
| `GriefPrevention.Claims.VillagerTradingRequiresPermission` | `true` |
| `GriefPrevention.Claims.EnderPearlsRequireAccessTrust` | `true` |
| `GriefPrevention.Claims.RaidTriggersRequireBuildTrust` | `true` |
| `GriefPrevention.Claims.PreventGlobalMonsterEggs` | `true` |
| `GriefPrevention.PvP.RulesEnabledInWorld.world` | `true` |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.PlayerOwnedClaims` | `true` |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeClaims` | `true` |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeSubdivisions` | `true` |
| `GriefPrevention.BlockLandClaimExplosions` | `true` |
| `GriefPrevention.BlockSurfaceCreeperExplosions` | `true` |
| `GriefPrevention.BlockSurfaceOtherExplosions` | `true` |

Rationale is recorded in `prd.md` under "Basic policy values". Values outside
this table are upstream defaults, not policy.

## §8 Command Surface Contract

`CommandWhitelist` is the visibility gate. `LuckPerms` is not changed: the
GriefPrevention player permissions already default to `true`, and admin
permissions default to `op`. Operators have `commandwhitelist.bypass` because
CommandWhitelist declares it with `default: op`.

Add these command names to `groups.default.commands` in
`config/plugins/CommandWhitelist/config.yml`:

```
claim, createclaim, makeclaim, newclaim,
abandonclaim, unclaim, declaim, removeclaim, disclaim,
abandontoplevelclaim, abandonallclaims,
basicclaims, bc, extendclaim, expandclaim, resizeclaim,
subdivideclaims, sc, subdivideclaim, restrictsubclaim, rsc,
trust, tr, untrust, ut, trustlist,
containertrust, ct, accesstrust, at, permissiontrust, pt,
claimslist, claimlist, listclaims,
claimexplosions, claimexplosion,
trapped, siege, unlockdrops, givepet,
ignoreplayer, ignore, unignoreplayer, unignore,
ignoredplayerlist, ignorelist, ignores, ignored, ignoredlist,
listignores, listignored, ignoring
```

Do not add `adminclaims`, `deleteclaim`, `deleteallclaims`,
`adjustbonusclaimblocks`, `restorenature*`, `gpreload`, `ignoreclaims`,
`transferclaim`, or `softmute`. Those remain operator-only through
`commandwhitelist.bypass`/op.

The list is derived from `plugin.yml` in 16.18.7; aliases are included because
CommandWhitelist matches command labels. GriefPrevention's commands are
single-level (no subcommands), so no `groups.default.subcommands` entries are
added. The operator smoke checklist also checks a namespaced form
(`/griefprevention:claim`); if the pinned CommandWhitelist treats the namespace
as a separate label, add the namespaced forms to the same list rather than
assuming they are normalized. Do not assume `subcommands` grants permissions.

`plugin-integration.md` §3 also requires preserving existing explicit LuckPerms
denials. The baseline `default.yml` has no `griefprevention.*` entry; do not add
positive nodes for upstream default-true permissions. Admin operations remain
operator-only.

## §9 Runtime Data Boundary

Extend `scripts/apply_config.py` classification with generic, path-specific
state rules:

- add `ClaimData/` and `PlayerData/` to `INSTANCE_PLUGIN_DIRS`;
- add a `INSTANCE_PLUGIN_PATHS` set containing
  `GriefPreventionData/messages.yml`,
  `GriefPreventionData/_schemaVersion`,
  `GriefPreventionData/softMute.txt`, and
  `GriefPreventionData/bannedWords.txt`;
- in `classify()`, for `plugins/<plugin>/<inside>`, return `instance` when
  `<plugin>/<inside>` is in that set;
- keep `plugins/GriefPreventionData/config.yml` source.

Resulting boundary:

| Path | Class |
| --- | --- |
| `plugins/GriefPreventionData/config.yml` | `source` |
| `plugins/GriefPreventionData/ClaimData/<id>.yml` | `instance` |
| `plugins/GriefPreventionData/ClaimData/_nextClaimID` | `instance` |
| `plugins/GriefPreventionData/PlayerData/<uuid>.yml` | `instance` |
| `plugins/GriefPreventionData/messages.yml` | `instance` |
| `plugins/GriefPreventionData/_schemaVersion` | `instance` |
| `plugins/GriefPreventionData/softMute.txt` | `instance` |
| `plugins/GriefPreventionData/bannedWords.txt` | `instance` |

The rule is data-driven, not a GriefPrevention code branch. It satisfies
`plugin-integration.md` §3: a manifest that labels a generated state path
`source` is refused. `plugins/GrimAC/messages.yml` is unaffected.

This hardens the existing "manifest cannot smuggle instance state" contract
without changing `apply_config.py`'s rendering behavior.

## §10 Failure Handling and Escalation

| Condition | Action |
| --- | --- |
| 16.18.7 fails to load on Paper 26.2 | Stop. Capture the boot log. Write `review/blocked.md`. Do not switch to 18.x or build 16.18.8 without a new user decision. |
| `plugins/GriefPreventionData/config.yml` is not created at boot | Verify the JAR is loaded and the data folder name. Do not guess a second path. |
| An explicit key disappears from the normalized config | The key is unsupported by 16.18.7. Remove it from the policy and record the change in the PRD/response, or escalate if the requirement depends on it. |
| `apply_config --check` reports `UPDATE` after a boot | Expected: the plugin rewrote its native config. Re-apply before the next boot. Document this as pre-boot semantics. |
| Modrinth bytes differ from the recorded SHA-512 | Stop. Do not rewrite the lock to make the download pass. |
| A claim/player data path appears in `config.lock.json` | Stop. Remove it; it is instance state. |

## §11 Verification Plan

### §11.1 Artifact and configuration

Use a disposable **declared** instance under `.tmp/`, modeled on
`tests/test_instance_context.py::declare`: copy `baselines/paper-26-2-b135` to a
local `profiles/paper-26-2-b135`, add a v2 catalog with one instance pointing at
a disposable directory and settings file, and use `--instance` so the catalog
provides all paths. Do not use raw path flags against `instances/main`.

1. Download the pinned Modrinth JAR, verify SHA-512, compute SHA-256.
2. Add the lock entry, then run
   `python -B scripts/install_runtime.py --instance <scratch-id>` (or the
   documented `--lock`/`--server-dir` pair against the declared root) with
   `--dry-run` first, then install.
3. Run `python -B scripts/verify_runtime.py --instance <scratch-id>`.
   Expect `OK` for the GriefPrevention artifact.
4. Run `apply_config.py --instance <scratch-id>` to render, then `--check`
   twice without a boot. Expect all `UNCHANGED`.
5. Read the rendered `plugins/GriefPreventionData/config.yml` and assert every
   §7 value.

### §11.2 Boot

1. Start the disposable declared Paper 26.2 instance with the pinned JAR and
   rendered config.
2. Wait for `Done (`. Confirm the log has a GriefPrevention enabling line.
3. Confirm no `Failed to load plugin`, `NoClassDefFoundError`,
   `UnsupportedClassVersionError`, or GriefPrevention stack trace.
4. Confirm `/plugins` output includes GriefPrevention (console command or log).
5. Stop the server and confirm exit code `0`.
6. Run `apply_config.py --instance <scratch-id> --check` after the stop and
   record the exact result. If it reports `UPDATE`, capture the changed bytes
   and document the post-boot normalization; do not claim post-boot cleanliness
   without this measurement.

### §11.3 Tests

Run the targeted tests required by `plugin-integration.md` §6:

```sh
python -B -m unittest discover -s tests -p test_verify_runtime.py -v
python -B -m unittest discover -s tests -p test_install_runtime.py -v
python -B -m unittest discover -s tests -p test_apply_config.py -v
```

Then run the full suite:

```sh
python -B -m unittest discover -s tests -v
```

The new assertions must cover:

- `plugins/GriefPreventionData/config.yml` classifies as `source`;
- `plugins/GriefPreventionData/PlayerData/<uuid>.yml`,
  `plugins/GriefPreventionData/ClaimData/<id>.yml`,
  `plugins/GriefPreventionData/ClaimData/_nextClaimID`,
  `plugins/GriefPreventionData/messages.yml`,
  `plugins/GriefPreventionData/_schemaVersion`,
  `plugins/GriefPreventionData/softMute.txt`, and
  `plugins/GriefPreventionData/bannedWords.txt` classify as `instance`;
- a manifest entry that labels one of those generated paths `source` is
  refused;
- the committed manifest contains the config template and not messages/claim
  data;
- the committed template carries every §7 value.

### §11.4 Operator smoke checklist

Documented in `docs/INSTANCE-SOP.md`; not an automated gate. With two accounts on
the survival world:

1. Player A runs `/claim` on a small area and places a chest. `/trustlist`
   shows the claim.
2. Player B cannot break a block in the claim and cannot open the chest.
3. Player A runs `/trust B`; Player B can now break a block and open the chest.
4. Player A and B stand in the claim and hit each other; no damage is applied.
5. An explosion inside the claim leaves claimed blocks intact.
6. A non-op player runs `/claim`, `/trust`, `/untrust`, `/trustlist`,
   `/abandonclaim`, `/claimslist`, `/trapped` and `/griefprevention:claim`;
   all resolve (no unknown-command response).
7. An operator runs `/adminclaims` and `/deleteclaim`; both resolve.

If step 6 shows the namespaced form is filtered, add the namespaced forms to
the `default` list and record it in the docs.

## §12 Acceptance Mapping

| Acceptance | Design section | Mechanical evidence |
| --- | --- | --- |
| AC1 | §5.2, §5.3 | `install_runtime.py` / `verify_runtime.py` output |
| AC2 | §5.1, §11.2 | Boot log with enabling line and no load failure |
| AC3 | §6.2, §6.3, §7, §11.1 | Rendered config values; two `--check` passes |
| AC4 | §6.2, §7, §11.2 | Second-boot config values; no config error/stack trace; measured post-boot `--check` result |
| AC5 | §8, §9 | CommandWhitelist diff; manifest excludes data paths; classifier refusal test; operator smoke |
| AC6 | §3.1, §6.4 | Config manifest path list; backup manifest includes plugin data |
| AC7 | §9, §11.3 | Targeted and full `unittest` results |
| AC8 | §3, §11.4 | `docs/INSTANCE-SOP.md` diff; `docs/ASP-SOP.md` unchanged; task archive |

## §13 Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| 16.18.7 is not binary-compatible with Paper 26.2 despite metadata | Boot gate before any policy work; escalate with log evidence. |
| Wrong data folder (`plugins/GriefPrevention` instead of `plugins/GriefPreventionData`) | Path verified against `DataStore.java`; boot must create the expected file. |
| Plugin rewrite drops a policy key | Second-boot value check; unsupported key is removed or escalated. |
| Post-boot config drift breaks `--check` | Measured post-boot in §11.2; documented as pre-boot semantics; re-apply before boot. Do not promise cleanliness. |
| Claim data accidentally bundled | Path-specific `classify` hardening plus manifest refusal/assertion tests. |
| Docs updated in the wrong place | Current operator entry point is `docs/INSTANCE-SOP.md`; `docs/ASP-SOP.md` is historical and remains unchanged. |
| CommandWhitelist blocks player commands | Explicit alias list; non-op smoke check. |
| Admin commands blocked by CommandWhitelist | Ops have `commandwhitelist.bypass`; operator smoke check. |
| Backup misses claim data | AC6 checks the snapshot contains `plugins/GriefPreventionData/`; no backup filter change is needed. |
