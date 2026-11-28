# Isolated Paper instances

The lifecycle controller runs one Paper game-server JVM per deployment. Each
instance owns its complete saves, player files, plugin databases, configuration
and runtime artifacts. Geyser-Spigot runs inside the selected Paper JVM. A switch
disconnects players; they reconnect through the same public Java/Bedrock entry
after the next instance becomes ready.

**No catalog profile is admitted by this implementation delivery.** The code and
fixture/process tests do not establish native Paper/Geyser gameplay acceptance.
Catalog startup refuses missing or stale admission, including the root baseline.
Native Java/Bedrock login, UUID/inventory, save round-trip, packs, real IP and
readiness checks remain outstanding. Do not create an admission record from
unit-test results. The implicit legacy `server/` path remains available without
an admission record, with runtime integrity and ownership checks.

## Requirements and files

Use Python 3.11+ on Linux or supported Windows 10/11 and install the pinned YAML
reader into the interpreter used by the launchers:

```sh
python -m pip install -r requirements.txt
```

Linux shell entrypoints use `python3`; Windows CMD entrypoints use `python`.
Activate the intended environment before launching. Process ownership supports
Linux and Windows; macOS refuses safely. Java is selected per instance and must
match its admitted major. The root baseline is Paper 26.2 build 135 and Java 25.

The layout separates reviewed source from mutable state:

```text
profiles/<profile>/profile.json         engine, exact release, Java major, JVM argv
profiles/<profile>/runtime.lock.json    exact artifacts/builds/checksums
profiles/<profile>/config.lock.json     template checksums and placeholders
profiles/<profile>/config/              complete template bundle
profiles/<profile>/admission.json       reviewed native evidence and source digests
settings/instances.json                 ignored host catalog
settings/<instance>.json                ignored host settings for that instance
instances/<instance>/                   ignored complete runtime and mutable state
server/                                existing legacy data, adopted in place
var/instance-control/                   private owner state and local IPC credentials
.tmp/startup/<instance>/                disposable native properties projection
```

The exact root adapter is `legacy` with `profile: "."` and `directory: "server"`.
It reads root `runtime.lock.json`, `config.lock.json` and `config/`; its admission
belongs at `profiles/legacy-root/admission.json`. The synthesized descriptor and
admission schema are documented in [profiles/README.md](../profiles/README.md).
Other profiles require complete independent bundles. No 26.3 or 1.21.x profile,
unverified build, compatibility claim or automatic data conversion is supplied.

## Prepare and adopt a catalog

1. Stop the old server using its actual console or supported scene teardown.
   Confirm process exit and make a verified offline backup before adoption.
   The controller does not adopt or kill externally launched Java processes.
2. Copy `settings/instances.example.json` to the ignored `settings/instances.json`
   only if it does not already exist. Set an operator-created deployment UUID,
   real Java executable, public advertised address and per-instance paths.
   Related checkouts share that UUID and the absolute control directory. An
   unrelated deployment must receive a new UUID and separate backup bases.
3. Prepare one host settings file per instance using the existing schema. Keep
   credentials as `env:NAME`; explicit configuration application resolves them.
   Set `backup.targets` for every catalog instance. Resource-pack policies keep
   their `default`/`worlds` behavior. Catalog startup does not resolve unrelated
   secrets, install artifacts or apply templates.
4. Install and apply a complete profile explicitly while its instance is stopped.
   For the root baseline use the existing root defaults. For an ordinary profile,
   pass all selected paths rather than relying on defaults:

   ```sh
   python -B scripts/install_runtime.py --lock profiles/baseline/runtime.lock.json --server-dir instances/trials
   python -B scripts/apply_config.py --config-dir profiles/baseline/config --lock profiles/baseline/config.lock.json --server-dir instances/trials --settings settings/trials.json --dry-run
   python -B scripts/apply_config.py --config-dir profiles/baseline/config --lock profiles/baseline/config.lock.json --server-dir instances/trials --settings settings/trials.json
   ```

   These example paths require a separately prepared profile; this repository
   does not create `profiles/baseline` for you. Registered raw-path writers must
   match their selected bundle/settings and acquire the same offline root lease.
   For registered catalog roots, `apply_config.py` requires the explicit selected
   `--settings` argument. A path inside an instance cannot act as a separate root.
5. Prepare or copy the entire compatible native save offline into its instance.
   Catalog startup requires an existing regular `level.dat`, even when selection
   comes from `level-name`. Explicit `--world` always requires that marker.
   Copies diverge after play; switching back neither downgrades nor merges saves.
6. Collect and review native acceptance for each exact profile/platform using an
   isolated test deployment and copied saves. Add the digest-bound admission only
   when that evidence exists. No production skip-admission switch exists.
7. Bind the selected instance identity explicitly while offline:

   ```sh
   python -B scripts/serverctl.py adopt legacy
   python -B scripts/serverctl.py list
   python -B scripts/serverctl.py --check run legacy
   ```

   `adopt` writes only the private identity binding. It does not move data or
   bypass startup admission. It can convert this checkout's implicit legacy
   identity to the declared catalog UUID; another deployment's identity refuses.

IDs are lowercase `[a-z0-9][a-z0-9_-]*` and exclude Windows device names. Paths
resolve from the deployment root, not caller cwd. Links/junctions, Windows path
aliases, nested data roots, shared settings and overlapping source/control/backup
paths refuse. Never remove identity or launch evidence to bypass a refusal.

## Collect isolated candidate evidence

`tests/native_instance_acceptance.py` is the test-only bootstrap for a profile
that has no admission yet. It does not copy saves, download or install artifacts,
or create an admission record. Prepare complete disposable copies before using
it. The scratch root must be outside the source repository and all its declared
data, profile, settings, control and backup paths. Every candidate path must
stay inside that scratch root. Use an independent deployment UUID, independent
listener ports and a separate test entry. Remove copied registration/admission
records from the disposable copy; links, hardlinks and special files refuse.

For example, with separately prepared `/tmp/asp-native/deployment` and the
original deployment at `/srv/minecraft`, read-only preflight is:

```sh
python -B tests/native_instance_acceptance.py /tmp/asp-native/deployment --source-root /srv/minecraft --scratch-root /tmp/asp-native --authorize-native-runtime --instance legacy --check
```

`--check` validates the candidate without executing Java, taking leases or
writing reports. It still requires the explicit authorization flag. Only after
separate native-test authorization, omit `--check` to run the foreground owner.
Use the same roots and authorization flag in a second terminal with
`--action status`, `--action switch --instance trials`, or `--action stop`.
`--world NAME` selects a prepared save. `--action backup --instance ID` captures
a stopped candidate while the test owner is available. The regular production
`serverctl.py` still refuses unadmitted catalog profiles.

The harness uses the real lifecycle owner, process leases and readiness checks.
Normal stop timeouts retain ownership and IPC; `status` and `stop` use a private
control binding so later source/runtime damage cannot prevent graceful shutdown.
Candidate snapshots require the held root lease and use a separate envelope:
`CANDIDATE-OWNER.json`, `candidate-snapshot.json`, `data/` and `provenance/` with
`candidate.json`. They are not layout-2 production snapshot evidence.

`<control_dir>/native-observations.json` records local lifecycle observations.
It leaves client login, save/identity, packs, real IP, reconnect and sidecar
lifetime pending. Review those observations together with actual native client
evidence before producing admission through the schema in `profiles/README.md`.
Helper-process tests of this harness do not establish native compatibility.

## Start, inspect, switch and stop

```sh
python -B scripts/serverctl.py list
python -B scripts/serverctl.py status
python -B scripts/serverctl.py run legacy
python -B scripts/serverctl.py start legacy
python -B scripts/serverctl.py switch trials --world Adventure_A
python -B scripts/serverctl.py stop
python -B scripts/serverctl.py backup legacy
```

Choose either foreground `run` or background `start`. `run` owns a serialized
console, remains alive across successful switches and recovered failures, and
propagates the final child's exit status. Console `stop`, Ctrl+C and normal close
request graceful shutdown. Commands are refused during transitions so queued
input cannot reach a different instance. Background mode records owner output at
`<control_dir>/owner.log` and exposes lifecycle commands only.

The familiar launchers delegate to `run`:

```sh
scripts/start.sh --instance legacy --world Adventure_A
scripts\start.cmd --instance legacy --world Adventure_A -pause
```

Omitting the instance selects the catalog default; omitting the world selects
that instance's native `level-name`. Without a catalog, implicit legacy retains
native first boot without an explicit world and flat snapshots. Automatic
`switch` requires explicit catalog adoption; legacy manual stop/select/start is
still supported. An invalid existing catalog never falls back to legacy.

Before interrupting A, switching reserves both A and B and checks B's installed
runtime, Java, existing save, admission, settings, entry semantics, listener
ownership and both instances' snapshot paths. It announces interruption, issues `save-all flush` and `stop`,
confirms actual exit, creates a fresh offline snapshot of A, then starts B.
Readiness requires fresh Paper/Geyser output plus live owned listeners and a
Minecraft status response with the required PROXY header. Local readiness is
separate from public client login acceptance.

Exit codes are `0` success, `1` runtime failure (including successful recovery
from a failed switch), `2` invalid or unsafe preflight, and `3` busy. Foreground
run additionally preserves final-child exit status after startup. If a command
connection is lost, inspect status before retrying.

## Entry processes and packs

Both scenes accept `--instance ID` and `--world NAME`; preflight runs before any
sidecar. The shared scene requires catalog Java/signalling targets to match its
arguments and requires `--proxy-protocol`. Catalog mode uses generated HAProxy
configuration; arbitrary custom HAProxy semantics are not validated by this
release. Keep these existing listener roles:

| Role | Existing local endpoint |
| --- | --- |
| Selected Paper target | `127.0.0.1:25565` |
| Geyser signalling/media | `127.0.0.1:19132`, TCP/UDP |
| Shared mux | `127.0.0.1:25566` |
| TLS internal stage | `127.0.0.1:25567` |
| LAN Java entry | `0.0.0.0:25564` |
| Pack HTTP | `127.0.0.1:8000` |

Switching does not down/up/reload frp, HAProxy, TLS or pack HTTP. Scene `down`
requests authenticated lifecycle stop and waits for the owner pane to finish
before teardown. If shutdown fails, the session, mux and entry state remain.
Serverless scenes and deferred server composition remain supported.

Catalog pack serving requires an explicit shared asset directory outside every
instance/source/control directory, for example `public-packs/`. Use immutable
uniquely named ZIPs and matching SHA-1 URLs; do not overwrite bytes behind a URL
used by another instance. Direct serving:

```sh
scripts/serve-packs.sh --directory public-packs --bind 127.0.0.1 --port 8000
```

For shared scenes using `--serve-packs`, set `MUX_PACKS_DIR` to that directory.
The default `server/packs` remains a standalone legacy default and is refused
for catalog shared serving. Startup pack projection is private to its instance
and always starts from canonical native properties.

## Snapshots and restoration

Catalog snapshots live under `<backup-base>/<instance>/<UTC-timestamp>/`.
`OWNER.json` and the namespace lease bind retention to deployment UUID and
instance ID. An occupied unmarked namespace, another deployment's namespace or
unsafe path refuses. Adoption creates a new `legacy/` namespace; historical flat
snapshots are neither moved nor pruned automatically.

```text
snapshot.json
data/<runtime-relative native state>
provenance/<profile, admission, locks, templates, settings, selected catalog>
manifest.sha256
COMPLETE
```

All native saves and non-regenerable player/plugin/identity state enter `data/`.
Runtime JARs and known caches remain reinstallable exclusions. Generation
provenance contains the captured sources used at launch; later source edits do
not silently replace it. A manual backup without a captured generation is
labelled `offline-observed`, checks installed locks and records current sources.
Secret references require separate operator secret backup.

The first target is primary; other targets are independent mirrors. Optional
mirror failures warn; `BACKUP_REQUIRE_ALL=1` makes them required. Retention stays
inside the owned namespace. Cold-start backups keep the 60-minute default and
warn-and-continue behavior; `ASP_SKIP_BACKUP=1` can skip that cold backup.
Switch snapshots always run fresh despite interval/skip settings. Catalog
backups refuse online and conflicting destination/settings overrides. A stopped
B can be backed up while the owned A runs.
Snapshots restrict their files to the current operator because native state and
rendered configuration may contain identity keys or credentials.

There is no automatic restore command. Restore is an explicit offline operation:

1. Stop the selected instance, prove exit and preserve its current state.
2. Verify `COMPLETE`, layout version 2, expected deployment/instance identity and
   the entire manifest. `instance_backup.verify_snapshot(Path(...),
   deployment_id=..., instance_id=...)` is the read-only Python verifier.
   Refuse unknown layouts, incomplete copies or any checksum mismatch.
3. Reinstall the original pinned runtime and review captured configuration and
   host settings. Re-provisioning inputs come from `provenance/`; they are not
   blindly copied into the runtime.
4. Restore only `data/` contents into the same stopped instance, preserving the
   intended identity. Verify the selected save and native client behavior before
   admitting players. Do not restore into another running instance.

Legacy flat snapshots keep their original `MANIFEST.txt` restore recipe in
[SINGLE-WORLD-SOP.md](SINGLE-WORLD-SOP.md). A newer engine belongs in a separate
prepared copy; an older engine must not open the upgraded copy as a rollback.

## Failure recovery

| Observed failure | Operator action |
| --- | --- |
| Target preflight fails | A keeps running; correct B's source/runtime/settings and retry. |
| Stop timeout or ambiguous identity | Inspect the actual process/console; no automatic forced kill or new launch. |
| `BACKUP_FAILED` | Deployment stays stopped; fix preservation failure and take a verified backup before explicit restart. |
| Target fails, original recovers | Caller receives exit 1 and `SWITCH_FAILED_RECOVERED`; inspect B's logs. |
| Recovery fails or source drifts | Explicit operator recovery; no restart loop or file rollback. |
| `RECOVERY_REQUIRED` after owner loss | Prove game exit using OS process evidence and its actual console before explicit start. |

Linux children inherit deployment and instance lifetime leases. Windows atomic
Job association kills the contained child when the owner is forcibly lost;
unsaved state can be lost in that crash-containment case. Normal stop timeouts
do not trigger forced killing. PID files or a free TCP port alone cannot prove
ownership or exit. Do not delete locks/state to force a second start.

## Future Velocity migration

Velocity adds performance cost and is deferred because there is no current need.
This release adds no proxy JVM, lobby or standalone Geyser process. A future
approved migration can retain instance IDs, directories, snapshot namespaces
and lifecycle commands while moving the entry to Velocity and Geyser-Velocity.
It must change both ends of forwarding together and repeat authentication,
UUID, Floodgate keys/linking, permissions, Java/Bedrock, real-IP and pack checks.
Current Paper uses `online-mode=false` and Geyser uses `auth-type: online`;
installed Floodgate does not establish active Floodgate authentication.
