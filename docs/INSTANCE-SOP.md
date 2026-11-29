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
unit-test results. Every server requires catalog v2, including the existing
`server/` root adapter. No-catalog operation must migrate; there is no admission
fallback. Offline configuration preparation/adoption remains possible before
admission, but startup and current backup retain their evidence requirements.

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

The layout separates reviewed profile inputs from mutable state. Actual
`profiles/<profile>/` bundles, like host settings, are deployment-local and
ignored by Git. Only `profiles/README.md` is public under that directory. Root
templates and locks remain the public baseline; operators explicitly provision
and update complete local profiles. A Git pull never synchronizes their contents.

```text
profiles/<profile>/profile.json         local engine/release/Java/JVM declaration
profiles/<profile>/runtime.lock.json    exact artifacts/builds/checksums
profiles/<profile>/config.lock.json     template checksums and placeholders
profiles/<profile>/config/              complete template bundle
profiles/<profile>/admission.json       reviewed native evidence and source digests
settings/instances.json                 ignored v2 catalog and shared backup policy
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
2. Copy the v2 `settings/instances.example.json` to ignored `settings/instances.json`
   only if it does not already exist. Set an operator-created deployment UUID,
   real Java executable, public advertised address and per-instance paths.
   Related checkouts share that UUID and the absolute control directory. An
   unrelated deployment must receive a new UUID and separate backup bases.
3. Prepare one host settings file per instance using the existing schema. Keep
   credentials as `env:NAME`; explicit configuration application resolves them.
   Entry ports and the advertised address belong only to catalog entry; remove
   all four reserved entry names from settings and the rendering environment.
   Remove any old settings `backup` section; configure one complete top-level
   backup policy in the catalog (below). Resource-pack policies keep
   their `default`/`worlds` behavior. Catalog startup does not resolve unrelated
   secrets, install artifacts or apply templates.
4. Install and apply a complete profile explicitly while its instance is stopped.
   Select its ID for application so the catalog provides all profile/settings
   paths. For an ordinary profile with a prepared declaration:

   ```sh
   python -B scripts/install_runtime.py --lock profiles/baseline/runtime.lock.json --server-dir instances/trials
   python -B scripts/apply_config.py --instance trials --dry-run
   python -B scripts/apply_config.py --instance trials
   ```

   These paths require a prepared v2 declaration/profile; this repository does
   not create `profiles/baseline` for you. Unmarked roots resolve to an exact
   catalog declaration before writes, so installation can precede adoption.
   Undeclared roots refuse. Registered raw-path writers must
   match their selected bundle/settings and acquire the same offline root lease.
   Raw apply/check/dry-run requires explicit selected `--settings`; `--instance`
   instead derives it and refuses explicit raw path flags. A path inside an
   instance cannot act as a separate root. Previews create no files or leases;
   apply alone takes the existing offline lease. Installed semantics/admission
   remain startup gates, never an implicit request to apply.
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

## Migrate configuration and policy

Stop and take a verified offline backup with the previous release before
replacing code. Save the previous code/configuration references. New commands,
including status/stop, refuse missing/v1 catalogs; do not upgrade under a live
owner. Never automatically overwrite host files with examples.

For a no-catalog source, declare the exact root adapter with existing server/
and settings paths, stable UUID, Java executable and entry. For catalog v1,
preserve UUID/control directory/instance IDs/data paths. Reconcile all previous
per-instance targets and effective environment into one deliberate policy:

```json
{
  "backup": {
    "targets": ["backups"],
    "keep": 5,
    "require_all": false,
    "cold_start": {"enabled": true, "min_interval_minutes": 60}
  }
}
```

All fields are required. Targets are repository-relative or absolute literal
bases, first primary, others mirrors. Every instance derives its own namespace.
Keep is >=1, interval >=0, flags actual booleans. Remove backup from instance
settings and unset KEEP, BACKUP_REQUIRE_ALL, BACKUP_MIN_INTERVAL, ASP_SKIP_BACKUP,
ALLOW_ONLINE, SETTINGS_DIR, BACKUP_ROOT and BACKUP_TARGETS. Nonempty values,
including `0`, refuse mutations rather than override the catalog.

List shows declared policy/bases; status identifies the running owner's policy.
Policy is frozen for that owner's lifetime: stop/prove exit, edit, start a new
owner. Safe edits never redirect an already captured outgoing snapshot; layout/
protected-path changes refuse writes. Changed policy prevents new switch/manual
operations until restart. V2 status/stop ignores malformed backup/settings and
backup-media errors as long as catalog JSON/control fields remain intact.
Arbitrary JSON/control corruption requires existing console/process recovery.

Existing native saves are not moved. Old flat snapshots remain at their old
base/timestamps; managed histories retain namespaces and OWNER identity. New
core creates layout4 only. No automatic format conversion, historical cleanup,
restore, save upgrade/downgrade or admission creation occurs.

Rollback requires stop and coordinated code/configuration restore. After an
implicit root has been adopted, do not delete/restore markers or control trees
to force implicit operation. The prior release can use an explicit v1 root
adapter with the adopted identity and its admission requirements; any other
identity rollback needs separate offline review. Old core cannot read layout4;
leave those archives intact and retain the matching verifier.

## Migrate entry inputs

The catalog entry now generates Paper's server port, Geyser's signalling and
explicit media ports, and its advertised-address singleton. These correspond to
reserved `PAPER_SERVER_PORT`, `GEYSER_SIGNAL_PORT`, `GEYSER_MEDIA_PORT` and
`GEYSER_ADVERTISE_ADDRESS`. Duplicate settings/CLI/render-environment inputs
refuse even when equal, empty or unused. Listener binds and forwarding/trust
options remain profile-owned; an incompatible bind refuses before application.

1. Stop the owner and take/verify any required backup using the prior matching
   code, settings, templates/locks and admission. Preserve those sources and
   native files before upgrading: the new config-lock invalidates old admission,
   and current backup itself requires valid admission.
2. Update code and every affected profile's complete templates/lock. Keep
   catalog2, deployment/instance identities, paths and backup policy. Remove the
   four reserved names from every instance settings file, CLI snippets and
   render-command environment; configure their values only in entry.
3. Run selected dry-run, apply and check for each affected stopped instance.
   The full rendered semantic contract is checked before native replacement.
   Each file replacement is atomic, but a later write failure/source edit may
   leave partial application. Correct the cause, explicitly reapply and check.
   Stop/status remain usable with retired settings; they do not render.
4. Review external scene target arguments and media relay/public routing
   separately. No frpc/HAProxy/DNS/TLS configuration is generated by apply.
   Obtain reviewed native evidence and matching admission before run/switch.
   Unit tests and successful byte comparison are not native acceptance.

An entry-only change still requires stopped explicit apply and native/network
checks appropriate to its new coordinates, even if no lock digest changes.
Rollback restores compatible code, profile/locks, settings, native files and
admission together; putting a retired settings key back under new code refuses.
This migration does not rewrite backup history: the standalone legacy verifier
checks old valid layout3 settings as captured evidence, without the new
current-settings decoder.

Generic file comparison requires explicit `--artifact --check` or
`--artifact --dry-run`. It accepts only bundles without reserved entry inputs,
never writes or makes a deployment/admission claim, and does not depend on a
catalog. It cannot apply or silently replace failed selected validation.

## Migrate existing admission

Admission1 has no report digests. Migration binds the exact reports that a reviewer
has established were the original supporting evidence; hashing whichever files
happen to exist today cannot establish that history. Missing/stale/uncertain reports
require acceptance review or retesting. An instance with no admission cannot use
this procedure to create one.

1. Before replacing code, stop the owner and prove child exit with the old tools.
   Under deployment/root leases, run the old `validate_profile_bundle(context)` and
   `validate_admission(context)` for the actual platform. Review all ten reports
   against the native acceptance record. Take and verify an old-format backup with
   that version. Retain a private complete old tool copy and exact catalog, settings,
   descriptor (if ordinary), locks, templates, admission1 and reports outside active
   paths. Record a source-path to saved-file mapping and SHA-256 for every copy;
   read both sides and compare. Keep the old profile/source hashes unchanged.
2. Update tools while stopped. In a fresh maintenance Python process, load the new
   selected context with `load_deployment(root).select(ID, for_start=False)`. Build
   `reviewed` as a dictionary whose keys are canonical original `Path` objects and
   whose values are bytes read from the verified, reviewed old copies. Include exactly
   the selected catalog/settings/descriptor/locks/templates, admission1 and unique
   reports. Do not regenerate this approval baseline by rereading current live files.
3. Execute the bounded recipe below from the new tools, keeping its maintenance
   process alive through candidate review. `retained` must be a new private directory
   outside the repository, all declared protected paths and backup bases. The
   `approve_candidate(path)` callback must review the private candidate diff and
   return exactly `True` only after operator approval. It must never log report or
   secret contents. The recipe retains the original bytes and a private source index,
   holds both leases, rechecks source bytes after review, and atomically installs only
   admission2. It introduces no reusable production admission-writer command.

<!-- admission-migration-recipe:start -->
```python
def migrate_reviewed_admission(context, retained, reviewed, approve_candidate):
    import hashlib
    import json
    import os
    import tempfile
    from pathlib import Path
    from admission_evidence import (EVIDENCE_CATEGORIES, TOTAL_REPORT_LIMIT,
                                    decode_admission, read_regular_bytes, report_path)
    from apply_config import capture_sources, recheck_sources
    from instance_context import (_read_report, checked_path, overlaps,
                                  validate_admission, validate_profile_bundle)
    from instance_inspect import assert_no_foreign_game
    from instance_private import private_directory, protect
    from instance_process import (Lease, deployment_lease_path,
                                  ensure_previous_exited, root_lease_path)
    from verify_runtime import VerificationError, unique_json_object

    def refuse(message):
        raise VerificationError(message)

    def exclusive_private(path, payload):
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            protect(path)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if read_regular_bytes(path) != payload:
            refuse("private migration copy differs")

    def replace_bytes(payload):
        # Same directory/filesystem; protect before publishing either version.
        descriptor, name = tempfile.mkstemp(prefix=".admission-review-", dir=context.admission_path.parent)
        temporary = Path(name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                protect(temporary)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            if os.name == "nt":
                from instance_process_windows import durable_replace
                durable_replace(temporary, context.admission_path)
            else:
                os.replace(temporary, context.admission_path)
                descriptor = os.open(context.admission_path.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
        finally:
            temporary.unlink(missing_ok=True)  # Only this process's temporary file.

    retained = checked_path(retained)
    if any(overlaps(retained, path) for path in (
            context.repository, *context.protected_paths, *context.backup_bases)):
        refuse("migration checkpoint overlaps active paths")
    with Lease(deployment_lease_path(context.control_dir)), Lease(root_lease_path(context.data_dir)):
        ensure_previous_exited(context.control_dir / "launch.json")
        ensure_previous_exited(context.data_dir / ".instance-control/launch.json")
        assert_no_foreign_game()
        validate_profile_bundle(context)
        sources = capture_sources(context)
        original = read_regular_bytes(context.admission_path, label="original admission")
        old = json.loads(original, object_pairs_hook=unique_json_object)
        if not isinstance(old, dict) or type(old.get("schema_version")) is not int or old["schema_version"] != 1:
            refuse("migration requires an existing reviewed admission1")
        evidence = old.get("evidence")
        if not isinstance(evidence, dict) or set(evidence) != EVIDENCE_CATEGORIES:
            refuse("original admission evidence categories differ")
        reports = {}
        candidate = {**old, "schema_version": 2, "evidence": {}}
        for category, relative in evidence.items():
            report_path(relative)
            report = _read_report(context, relative)
            reports[context.repository / relative] = report
            candidate["evidence"][category] = {
                "path": relative, "sha256": hashlib.sha256(report).hexdigest()}
        candidate_bytes = json.dumps(candidate, sort_keys=True, separators=(",", ":")).encode() + b"\n"
        document = decode_admission(candidate_bytes)
        unique_reports = {(hashlib.sha256(payload).hexdigest(), path.suffix.lower()): payload
                          for path, payload in reports.items()}
        if sum(map(len, unique_reports.values())) > TOTAL_REPORT_LIMIT:
            refuse("reviewed evidence exceeds the total byte limit")
        if document["profile_sha256"] != context.profile_sha256:
            refuse("original admission descriptor digest is stale")
        # Validate both unchanged lock hashes; the descriptor check above covers
        # the synthesized root descriptor without writing a synthetic source file.
        for name, path in (("runtime_lock_sha256", context.runtime_lock_path),
                           ("config_lock_sha256", context.config_lock_path)):
            if document[name] != hashlib.sha256(sources.files[path]).hexdigest():
                refuse("original admission lock digest is stale")
        expected = {**sources.files, **reports, context.admission_path: original}
        if expected != reviewed:
            refuse("current sources differ from the reviewed old copies")

        def recheck():
            recheck_sources(context, sources)
            for path, payload in expected.items():
                if read_regular_bytes(path) != payload:
                    refuse("reviewed source changed during migration")

        recheck()
        retained.mkdir(mode=0o700)  # Exclusive checkpoint; never reuse/overwrite.
        private_directory(retained)
        index = []
        for number, (path, payload) in enumerate(sorted(expected.items(), key=lambda item: str(item[0]))):
            name = f"source-{number:04d}.bin"
            exclusive_private(retained / name, payload)
            index.append({"source": str(path), "file": name, "sha256": hashlib.sha256(payload).hexdigest()})
        exclusive_private(retained / "sources.json", json.dumps(index, sort_keys=True).encode())
        exclusive_private(retained / "admission1.json", original)
        exclusive_private(retained / "candidate.json", candidate_bytes)
        if approve_candidate(retained / "candidate.json") is not True:
            refuse("candidate has not been approved")
        if read_regular_bytes(retained / "candidate.json") != candidate_bytes:
            refuse("candidate changed after review")
        recheck()
        try:
            replace_bytes(candidate_bytes)
            validate_admission(context)  # New read-only platform/report/hash checks.
            recheck_sources(context, sources)
            for relative in evidence.values():
                if _read_report(context, relative) != reports[context.repository / relative]:
                    refuse("report changed during publication")
        except BaseException:
            if read_regular_bytes(context.admission_path) != original:
                replace_bytes(original)
            if read_regular_bytes(context.admission_path) != original:
                refuse("rollback could not restore original admission; remain stopped")
            raise
        return retained / "candidate.json"
```
<!-- admission-migration-recipe:end -->

4. While still stopped, rerun read-only profile/admission validation and review the
   retained diff: only schema_version and evidence path-to-object wrapping may
   change; paths, source hashes, readiness adapter and platforms stay identical.
   Run the current backup and `verify_backup.py` when its other prerequisites are
   met. No native apply, save write, startup or new-platform admission is implicit.
5. Failure retains the private checkpoint. The recipe restores exact admission1
   bytes on post-replacement validation failure. If replacement/rollback itself
   fails, remain stopped and inspect the active bytes; do not delete control state
   or report success. For a later rollback, stop updated owners, hold the same
   leases, atomically restore retained admission1 and the matching old tools/source
   set, then use the old validator. Leave layout4 archives unchanged. A changed
   report/source requires review; never update its hash just to clear a refusal.

`tests/test_admission_migration_recipe.py` executes this exact code fence against
disposable fixtures, including busy leases, stale/missing originals, source drift,
private copy failures, atomic replacement failure and validation rollback. Those
fixtures validate the maintenance transaction, not any native admission evidence.

## Collect isolated candidate evidence

`tests/native_instance_acceptance.py` is the test-only bootstrap for a profile
that has no admission yet. It does not copy saves, download or install artifacts,
or create an admission record. It also never renders configuration during
prepare/start/check. Prepare complete disposable copies before using
it. Both source and candidate must have v2 catalogs before scratch writes;
missing/v1 source configuration must migrate first. The scratch root must be outside the source repository and all its declared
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
`candidate.json`. Their catalog provenance records the candidate entry. They
are not production snapshot evidence. Copies are always
fresh (including cold observation), apply primary/optional/required mirror
outcomes, and never prune candidate history. Observations label keep and cold
enable/interval as declared but unapplied; production tests cover those rules.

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
that instance's native `level-name` from prepared properties and a complete
existing save. Missing/v1/invalid catalogs refuse with migration guidance.
Automatic switch requires explicit instance identity and native admission.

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
The old `server/packs` default is inside instance data and is refused for
shared serving; explicitly choose the shared asset directory. Startup pack projection is private to its instance
and always starts from canonical native properties.

## Snapshots and restoration

Current layout4 snapshots live under `<backup-base>/<instance>/<UTC-timestamp>/`.
`OWNER.json` and the namespace lease bind retention to deployment UUID and
instance ID. An occupied unmarked namespace, another deployment's namespace or
unsafe path refuses. Adoption creates a new `legacy/` namespace; historical flat
snapshots are neither moved nor pruned automatically.

```text
snapshot.json                         layout_version: 4
data/<runtime-relative native state>
provenance/profile.json
provenance/admission.json             schema_version: 2
provenance/runtime.lock.json
provenance/config.lock.json
provenance/config/<locked templates>
provenance/settings.json              exact unresolved settings
provenance/catalog.json               selected resolved mapping
provenance/deployment.json            exact complete catalog
provenance/evidence/<sha256>.<suffix>  all referenced report bytes
provenance/tooling.json               external tools/dependencies identity
provenance/recovery.json              scope, bindings and input requirements
manifest.sha256
COMPLETE                             empty, published last
```

All native saves and non-regenerable player/plugin/identity state enter `data/`.
Runtime JARs and known caches remain reinstallable exclusions. Generation
provenance contains the captured sources used at launch; later source edits do
not silently replace it. A manual backup without a captured generation is
labelled `offline-observed`, checks installed locks and records current sources.
All provenance files are hashed in both source metadata and the payload manifest.
Verification checks their semantic relations as well as file hashes.

The complete catalog preserves other declarations, default, control directory,
timeouts and shared policy. Only the selected instance's data/profile/settings
are backed up. Report bytes are deduplicated by SHA-256 and lowercase suffix;
each admission path identifies the payload from which to recreate its report.
Local profiles do not need public Git tracking for capture.

The archive does not embed the implementation checkout, Python, Java, runtime
JARs, environment secrets, pack ZIPs or scene/frpc/HAProxy/TLS configuration.
`tooling.json` inventories exactly operational `.py`, `.sh` and `.cmd` files under
`scripts/`, plus `requirements.txt`, with a digest for each and exact dependency
text. A Git revision is a locator only: `git_match: matched` proves the observed
tree matched that commit at capture; `modified` or `unavailable` requires an
independently retained matching source copy. Extra operational files also change
the identity. Stop owners before updating sources; fresh operations refuse
observed tooling drift while stop/status and frozen outgoing snapshots remain
available. The archive itself cannot prove remote Git/source availability.

`recovery.json` identifies literal and environment input requirements by name,
without reading process values or storing their hashes. Existing exact settings
and rendered native data may already contain secrets and remain private. A default
does not prove that no environment/CLI override was used. Explicit `env:NAME`
references remain required even when a later CLI override masked them. Restoring
native bytes and rerendering from declared inputs are separate operations.
Catalog-generated entry and policy-managed PACK_URL do not appear as ambient
inputs. Recover enabled pack ZIPs from the recorded URL/SHA-1 policy or a retained
copy; disabled policy requires no pack. Root `packs/` and shared served packs are
not copied. Legacy PACK_URL must be reconciled with recorded input/native state.

An unadmitted instance cannot yet produce a current core snapshot. During
offline preparation, maintain a separately verified copy of its local profile,
settings and native state; successful apply/check alone is not backup coverage.
When an incoming source update removes a formerly tracked profile, first save
and verify that bundle outside the repository under deployment/root leases,
then restore its exact bytes to the ignored path before releasing the leases.
See [profiles/README.md](../profiles/README.md#recovery-and-previously-tracked-profiles).

The first target is primary; mirrors are independently attempted. Optional
failures warn; catalog require_all=true makes every copy required. Keep applies
only to verified complete layout4 snapshots in that owned namespace, after a
successful new copy. Flat/layout2/layout3 and unknown history is never counted/pruned and can make
total directories exceed keep. It does not satisfy cold freshness. Removing a
destination from policy never cleans it.

Cold backups use catalog enabled/interval and retain copy-failure warning-and-
continue; invalid policy/unsafe paths still fail preflight. Switch/manual always
use interval zero. Selected instance must be offline. A stopped B may be backed
up through A's live owner; every CLI/wrapper/raw root shares authenticated owner
dispatch. Truly offline copy holds deployment then root leases throughout copy/
retention. Failed or uncertain live IPC never falls back to a direct copy.
Snapshots restrict their files to the current operator because native state and
rendered configuration may contain identity keys or credentials.

There is no automatic restore command. Restore is an explicit offline operation:

1. Stop the owner/child, prove exit, preserve current state, and hold deployment
   then canonical instance root leases throughout restoration. A free lock or port
   alone does not prove exit; check durable launch evidence and actual processes.
2. Run `python -B scripts/verify_backup.py /path/to/snapshot --json`. Exit 0 means
   archive integrity and contract checks passed; exit 1 means refusal, exit 2 usage.
   Review the selected deployment/instance identity, scope and external requirements.
   This read-only command does not mount recorded disks, resolve secrets, restore,
   acquire locks, or establish readiness. Optional expected-identity assertions are
   available through `instance_backup.verify_snapshot(Path(...), deployment_id=...,
   instance_id=...)`. Preserve the snapshot and its directory timestamp unchanged.
3. Obtain external tools matching `tooling.json` and verify the exact operational
   membership and every digest before invoking that tree. With the trusted verifier
   checkout's `scripts/` on `sys.path`, the following read-only comparison includes
   extra-file rejection; it does not import code from the external candidate:

   ```python
   import json
   from pathlib import Path
   from tooling_provenance import validate_tooling, validate_tooling_current

   recorded = validate_tooling(json.loads(Path("/private/snapshot/provenance/tooling.json").read_bytes()))
   validate_tooling_current(Path("/private/recovered-tools"), recorded)
   ```

   Supply a compatible Python and the recorded dependency requirements, the profile's
   required Java major, and exact runtime artifacts from `runtime.lock.json`. Restore
   required environment secrets through the operator's existing secret source.
   Independently recover packs and external entry services as required.
4. Keep `provenance/deployment.json` untouched as historical evidence. For a same-root
   recovery, review every declaration and backup destination before restoring a
   working catalog. When other declared instances' sources are unavailable, derive
   a separate selected-only catalog: retain UUID, selected ID, entry, backup policy
   and timeouts; set `default_instance` to the selected ID and remove other entries.
   Review its data/profile/settings/control paths and backup disks for the destination.
   The normal loader otherwise requires all declared profiles/settings. A derived
   catalog does not alter the archive or provide coverage for removed instances.
5. Restore selected descriptor/locks/templates/settings from exact provenance bytes.
   For each admission evidence object, recreate its reviewed repository-relative
   `path` from `evidence/<sha256>.<lowercase original suffix>`; shared payloads can
   restore several original report paths. Use the recorded recovery bindings to
   understand original locations, never as automatic write destinations. The root
   adapter has a synthesized descriptor and admission at
   `profiles/legacy-root/admission.json`; ordinary profiles use `profile.json` and
   `admission.json` inside their local bundle. Protect all restored private files.
6. Restore only `data/` into the intended stopped instance. A surviving same-root
   identity marker remains authoritative. Lost/relocated roots need explicit offline
   `serverctl.py adopt ID` and identity/path review; an existing mismatched marker
   refuses and must not be deleted to force adoption. Never restore old PID/IPC/lease
   state, automatically rebind identity, or run two copies of one deployment identity.
7. Validate the restored profile/admission and pinned runtime, then run selected
   `apply_config.py --instance ID --check`. If rerendering would differ, compare
   against archived native bytes and supply missing inputs before any explicit apply.
   Prior reports prove earlier acceptance, not a new platform/host. Complete the
   appropriate readiness, save/UUID, native Java/Bedrock and entry checks before
   reopening service. Fixture reconstruction does not satisfy native acceptance.

Old flat/layout2/layout3 snapshots are checked separately:

```sh
python -B scripts/legacy_backup.py /path/to/old/snapshot --json
```

For layout2/layout3, optional --deployment-id and --instance-id assert expected identity.
Flat history has no deployment identity or retention provenance. The script is
read-only, uses only standard-library modules and never creates locks, copies,
prunes or restores files. It rejects corruption/incomplete or unsafe trees and
unsupported formats, including current layout4. Core never calls it. Layout3
checks the historical policy, timestamp and empty COMPLETE, while old settings
and admission remain hashed captured bytes; it cannot establish the new recovery
contract. Its missing full catalog/report bytes and tooling must be recovered
separately. Flat history follows its historical MANIFEST.txt/data layout; inspect
format before manual restore. All restored servers require catalog2 and current
admission before running. No history is converted or assigned new freshness credit.

A newer engine belongs in a separate prepared copy; an older engine must not
open the upgraded copy as a rollback.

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
