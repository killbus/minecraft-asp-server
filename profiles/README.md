# Paper instance profiles

Profiles declare immutable configuration and exact runtime artifacts. Instance
directories hold saves, player state, plugin databases and generated identity.
Only one managed Paper process may run in a deployment. Geyser-Spigot runs in
that Paper JVM. Velocity has additional performance cost and remains deferred.

The existing root bundle is the Paper 26.2 build 135 / Java 25 baseline. Catalog
instance `legacy`, with exactly `profile: "."` and `directory: "server"`, selects
this bundle in place. It synthesizes the descriptor below; no data is moved:

```json
{"schema_version":1,"engine":"paper","minecraft_version":"26.2","java_major":25,"jvm_args":["-Xms2G","-Xmx4G","-XX:+UseG1GC","-Dpaper.disableStartupVersionCheck=true"]}
```

Its admission descriptor digest uses UTF-8 JSON with sorted keys, compact
separators and ASCII escaping. Ordinary profile digests use the exact committed
`profile.json` bytes. An ordinary bundle at `profiles/<profile-id>/` contains
`profile.json`, `runtime.lock.json`, `config.lock.json`, all `config/` templates,
and `admission.json`. Root admission lives at `profiles/legacy-root/admission.json`.

`profiles/paper-26-2-b135/` provides the same pinned Paper 26.2 build 135 /
Java 25 baseline as a complete ordinary bundle, so an instance such as `main`
can use `instances/main/` and `settings/main.json` without the root adapter's
fixed `legacy` name. Its locks and templates are copied from the root baseline;
future changes must maintain the complete selected bundle. No admission is
included: native acceptance remains required before production startup.

No profile admission is shipped by this change. Unit fixtures cannot establish
native Java/Bedrock compatibility, and existing standalone acceptance does not
establish lifecycle readiness. Catalog startup refuses absent or stale admission.
Install the pinned `requirements.txt` dependency for safe YAML semantic checks.

Admission has exactly these fields:

- `schema_version`: integer 1.
- `profile_sha256`, `runtime_lock_sha256`, `config_lock_sha256`: lowercase SHA-256
  of the descriptor and exact manifest bytes.
- `platforms`: a nonempty unique array containing tested `linux` and/or `windows`.
- `readiness_adapter`: exactly `paper-geyser-nethernet-v1`.
- `evidence`: an object with exactly `build`, `java`, `plugins`, `save`,
  `java_login`, `bedrock_login`, `uuid`, `real_ip`, `packs`, and `readiness`.
  Each value is a repository-relative `.md`, `.txt` or `.json` native acceptance
  report. Categories can point to sections covered by the same complete report.
  Report existence and hashes are mechanical checks; a reviewer must establish
  that the native evidence supports the exact build and tested platforms.

No admission bypass is exposed by production commands. New releases need their
own exact pins, prepared saves, evidence and review. A release label, save marker
or matching artifact checksum does not prove version compatibility.

`settings/instances.example.json` illustrates the catalog, not a deployable host
configuration. Choose a new stable deployment UUID for an unrelated deployment,
set its real Java executable and public address, and prepare separate host
settings containing values/resource_packs for every instance, and one complete
backup policy in catalog v2. Related checkouts share the
same UUID and control directory. Never copy the example UUID to unrelated hosts.
Catalog profiles share public entry targets and use the admitted direct-Paper/
NetherNet forwarding/authentication contract. Missing, malformed and v1 catalogs
refuse with migration guidance; there is no implicit operating fallback.

Every server requires an explicit v2 catalog, including the root adapter.
Offline preparation/adoption can precede admission, but startup and snapshot
capture keep their admission/source requirements. Stop and back up with the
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
stopped instance and regain native admission. See the instance SOP for migration.
