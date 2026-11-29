# Paper instance profiles

Profiles declare immutable configuration and exact runtime artifacts. Actual
`profiles/<profile-id>/` bundles are deployment-local and ignored by Git;
`profiles/README.md` is the public guide. The public root `config/`,
`config.lock.json` and `runtime.lock.json` remain a finite baseline from which
an operator can prepare a complete local bundle. A repository update does not
copy baseline changes into existing local profiles. Review and update the
selected bundle explicitly; a separate private repository is optional.

Instance directories hold saves, player state, plugin databases and generated identity.
Only one managed Paper process may run in a deployment. Geyser-Spigot runs in
that Paper JVM. Velocity has additional performance cost and remains deferred.

The existing root bundle is the Paper 26.2 build 135 / Java 25 baseline. Catalog
instance `legacy`, with exactly `profile: "."` and `directory: "server"`, selects
this bundle in place. It synthesizes the descriptor below; no data is moved:

```json
{"schema_version":1,"engine":"paper","minecraft_version":"26.2","java_major":25,"jvm_args":["-Xms2G","-Xmx4G","-XX:+UseG1GC","-Dpaper.disableStartupVersionCheck=true"]}
```

Its admission descriptor digest uses UTF-8 JSON with sorted keys, compact
separators and ASCII escaping. Ordinary profile digests use the exact local
`profile.json` bytes. An ordinary bundle at `profiles/<profile-id>/` contains
`profile.json`, `runtime.lock.json`, `config.lock.json`, all `config/` templates,
and, after native acceptance, `admission.json`. Root admission lives at
`profiles/legacy-root/admission.json`.

For example, an operator can prepare a local `profiles/paper-26-2-b135/`
using the descriptor above and copies of the root locks and complete template
tree. An instance such as `main` can then use `instances/main/` and
`settings/main.json` without the root adapter's fixed `legacy` name. This is
local provisioning, not a shipped profile or automatic synchronization. Native
acceptance is required only when publishing an optional acceptance record; normal
startup uses automatic preflight and readiness without that record.

No profile admission is shipped by this change. Unit fixtures cannot establish
native Java/Bedrock compatibility, and existing standalone acceptance does not
establish lifecycle readiness. Catalog startup observes absent or stale admission without requiring approval.
Install the pinned `requirements.txt` dependency for safe YAML semantic checks.

Admission has exactly these fields:

- `schema_version`: integer 2.
- `profile_sha256`, `runtime_lock_sha256`, `config_lock_sha256`: lowercase SHA-256
  of the descriptor and exact manifest bytes.
- `platforms`: a nonempty unique array containing tested `linux` and/or `windows`.
- `readiness_adapter`: exactly `paper-geyser-nethernet-v1`.
- `evidence`: an object with exactly `build`, `java`, `plugins`, `save`,
  `java_login`, `bedrock_login`, `uuid`, `real_ip`, `packs`, and `readiness`.
  Each value is exactly `{"path":"profiles/<id>/evidence/native.md","sha256":"<64 lowercase hex>"}`.
  Paths are repository-relative `.md`, `.txt` or `.json` native acceptance reports.
  Categories may share the same exact path and digest. The decoder checks safe
  regular unlinked files, nonempty bytes and the declared SHA-256. Each report is
  limited to 8 MiB, with 64 MiB total unique archived payloads. A reviewer must
  still establish that the evidence supports the exact build and tested platforms;
  content integrity alone does not establish compatibility or trusted authorship.

Keep deployment acceptance reports in the ignored `profiles/<profile-id>/evidence/`
directory, outside the locked `config/` tree and all protected data/settings/control
paths. Layout5 captures safe available report bytes and their admission observation.
To update an optional schema1 record, use the reviewed
[offline migration](../docs/INSTANCE-SOP.md#migrate-existing-admission). Publishing
missing or stale evidence requires review; normal startup never seals it automatically.

Use the reviewed [prepare/publish procedure](../docs/INSTANCE-SOP.md#prepare-and-publish-reviewed-admission)
to create a new admission. Stage reviewed reports first, prepare a private bundle
with actual per-platform native observations and exact source correspondence, then
publish its explicitly reviewed manifest digest while the deployment is stopped.
Preparation does not modify active admission. Publication installs only the exact
candidate; it does not copy reports, start Java or infer passing gameplay from prose.

No admission bypass is needed: normal startup does not require manual evidence.
New releases still need exact pins, compatible prepared saves and automatic
validation; gameplay claims require real evidence and review. A release label, save marker
or matching artifact checksum does not prove version compatibility.

`settings/instances.example.json` illustrates the catalog, not a deployable host
configuration. Choose a new stable deployment UUID for an unrelated deployment,
set its real Java executable and public address, and prepare separate host
settings containing values/resource_packs for every instance, and one complete
backup policy in catalog v2. Related checkouts share the
same UUID and control directory. Never copy the example UUID to unrelated hosts.
Catalog profiles share public entry targets and use the supported direct-Paper/
NetherNet forwarding/authentication contract. Missing, malformed and v1 catalogs
refuse with migration guidance; there is no implicit operating fallback.

Every server requires an explicit v2 catalog, including the root adapter.
Offline preparation/adoption and valid-source offline backups can precede
admission. Startup requires automatic checks; backup and launch provenance
preserve actual admission status and require matching installed runtime bytes. Stop and back up with the
previous release before migrating. An explicit `--world` requires an existing
native `level.dat`. Starts require prepared native saves even when selected
from `server.properties`; selection never upgrades, imports or downgrades saves.

All catalog paths resolve from the deployment root. IDs use lowercase ASCII
letters/digits, `_` or `-`, begin with a letter/digit, and exclude Windows device
names. Profile and host-setting documents reject unknown and duplicate keys.
JVM arguments allow only heap sizes, one approved GC and the approved Paper
startup version-check property. No shell, classpath, agent or argument-file
injection is supported. Links/junctions, nested data roots, shared settings,
hard-linked runtime state and source/control/backup overlaps are refused.

## Entry template contract

Each complete profile supports catalog-owned entry generation with exactly one
occurrence and manifest declaration of each token in its owning native slot:
`PAPER_SERVER_PORT` in `server.properties` server-port; `GEYSER_SIGNAL_PORT` and
`GEYSER_MEDIA_PORT` in Geyser bedrock.port/webrtc-port; and
`GEYSER_ADVERTISE_ADDRESS` in its singleton bedrock.signaling.advertise-addresses.
No default supplies these values. Raw effective slots and the entire rendered
Paper/Geyser/Spigot semantic contract are validated before application.

Keep bind/authentication/forwarding/trust settings in the profile; targets do
not imply bind addresses. A profile must remain compatible with the supported
semantic reader. A new version label or fixture does not establish compatibility.
Changing templates requires matching lock hashes and invalidates old admission;
stop/back up with the prior sources before upgrade, then explicitly apply each
stopped instance. Existing optional evidence becomes stale until reviewed again. See the instance SOP for migration.

## Recovery and previously tracked profiles

Valid layout5 snapshots capture selected descriptor/locks/templates/settings,
selected and complete deployment catalogs, admission observations and safe available
report bytes. A present admission is retained exactly; an absent record stays absent. The full catalog describes the deployment;
only the selected instance's data and source files are covered. Hashed tooling and
recovery metadata identify external prerequisites without embedding a checkout or
reading environment secrets. Obtain matching tools, Python/dependencies, Java,
pinned runtime JARs and required secret sources separately. Enabled resource-pack
ZIPs explicitly linked by asset are included for all selected-instance worlds;
remote-only packs and scene/frpc/HAProxy/TLS configuration remain external. See the
[recovery procedure](../docs/INSTANCE-SOP.md#snapshots-and-restoration), including
selected-only recovery when other catalog instances' sources are unavailable.

Historical layout3 contains selected sources and catalog mapping, but lacks the
full catalog and report bytes. Verify it with `scripts/legacy_backup.py` and retain
those missing inputs separately. Never assume the new format retroactively closes
the gaps in old archives. Snapshot provenance is not a reason to publish local
profiles in this repository.

Before admission exists, current core backup can protect a safely stopped instance
with valid sources and matching runtime bytes. Inspect its admission observation:
verified archive integrity does not establish gameplay acceptance. Damaged-source salvage
is outside this command; retain a separate verified copy when its prerequisites
cannot be met.

Changing a previously tracked profile to ignored files needs a guarded rollout:
while stopped, hold the deployment/root leases and make a verified private copy
outside the repository before updating code. Git can delete files removed by
the incoming commit despite the new ignore rule. Restore the exact profile into
its ignored path and verify hashes before releasing the leases or using any
operational command. On the source checkout, `git rm --cached` removes only the
index entries and retains the local bundle. Never remove the working directory
to make it ignored.
