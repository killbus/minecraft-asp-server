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

The synthesized descriptor uses UTF-8 JSON with sorted keys, compact separators
and ASCII escaping. Ordinary profiles retain exact local `profile.json` bytes.
A complete bundle contains `profile.json`, `runtime.lock.json`, `config.lock.json`
and all `config/` templates.

For example, prepare a local `profiles/paper-26-2-b135/` from the descriptor and
complete baseline locks/templates, then select `instances/main/` and
`settings/main.json` in the catalog. This is explicit local provisioning. Normal
startup uses automatic preflight and readiness; there is no admission publication
or manual acceptance workflow. Install the pinned `requirements.txt` dependency
for safe YAML semantic checks.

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
Offline preparation/adoption can precede runtime installation. Startup and backup
require valid sources and matching installed runtime bytes. Stop and back up with
the previous release before migrating. An explicit `--world` requires an existing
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
Changing templates requires matching lock hashes. Stop/back up with the prior
sources before upgrade, then explicitly apply each stopped instance.

## Recovery and previously tracked profiles

Valid layout6 snapshots capture selected descriptor/locks/templates/settings
and selected and complete deployment catalogs. The full catalog describes the
deployment; only the selected instance's data and source files are covered. Hashed tooling and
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

Current core backup protects a safely stopped instance with valid sources and
matching runtime bytes. Damaged-source salvage is outside this command; retain a
separate verified copy when these prerequisites cannot be met.

Changing a previously tracked profile to ignored files needs a guarded rollout:
while stopped, hold the deployment/root leases and make a verified private copy
outside the repository before updating code. Git can delete files removed by
the incoming commit despite the new ignore rule. Restore the exact profile into
its ignored path and verify hashes before releasing the leases or using any
operational command. On the source checkout, `git rm --cached` removes only the
index entries and retains the local bundle. Never remove the working directory
to make it ignored.
