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
acceptance remains required before adding admission and starting production.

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
  The decoder checks report existence, nonempty content and safe paths; it does
  not bind report content hashes. A reviewer must establish that the native
  evidence supports the exact build and tested platforms.

Keep deployment acceptance reports in the ignored `profiles/<profile-id>/evidence/`
directory, outside the locked `config/` tree. Their preservation is separate from
the snapshot provenance described below.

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

## Recovery and previously tracked profiles

Valid layout3 snapshots capture exact selected descriptor, admission, locks,
template and settings bytes, plus the selected catalog mapping. They do not
copy reports referenced by `admission.evidence`, the complete deployment catalog,
the implementation checkout, or environment secrets. Preserve those separately
with the backup; reinstall runtime JARs from the captured pinned lock. Snapshot
provenance is not a reason to publish operational profiles in this repository.

Before admission exists, current core backup refuses. Keep a separately verified
offline copy of local profile/settings and native state during preparation;
creating a local profile does not establish backup coverage or native acceptance.

Changing a previously tracked profile to ignored files needs a guarded rollout:
while stopped, hold the deployment/root leases and make a verified private copy
outside the repository before updating code. Git can delete files removed by
the incoming commit despite the new ignore rule. Restore the exact profile into
its ignored path and verify hashes before releasing the leases or using any
operational command. On the source checkout, `git rm --cached` removes only the
index entries and retains the local bundle. Never remove the working directory
to make it ignored.
