# Independent design review

Review date: 2026-11-28. Scope: planning artifacts for
`11-28-single-jvm-instances` against the existing `feat/single-world-start`
contracts and source. No product code was changed, no live service was
controlled, and no runtime or compatibility tests were run. No Velocity
performance research was performed.

## Initial verdict

**Changes requested before implementation planning approval.** The overall
direction is appropriate: one game JVM, isolated data, explicit preparation,
outgoing offline snapshots, stable entry sidecars, and deferred Velocity.
The following gaps concern executable ownership and compatibility contracts,
not a request to add a generic orchestration framework.

Anchors below refer to the initial reviewed design, before corrections.

## Findings, ranked by severity

### DR-1 — P1: Crash containment leaves important ownership intervals unspecified

**Anchors:** `design.md:156`, `design.md:170`, `design.md:178`,
`design.md:184`; `implement.md` step 1; PRD AC1/AC4.

The design names deployment and instance leases but then says that POSIX
inherits a single "dedicated lifetime lock descriptor." It does not state
whether both required exclusions survive the owner. If only the instance
lease survives, another owner can start a different instance while the old
game still runs. The Windows sequence also needs a defined answer for owner
death between process creation, Job assignment, child identity persistence,
and resume. A recorded-child check cannot cover an unrecorded creation window.
Kill-on-close Job Objects forcibly terminate their members on owner loss,
which conflicts with an unqualified "no automatic forced kill" claim.

**Resolution:** State the concrete Linux and Windows lease primitives and
their lifetime. POSIX must retain both deployment-wide exclusion and the
current instance exclusion in the child. Document the Windows creation/journal
ordering and how every incomplete launch is blocked until absence of the
possible child is proven, including the pre-Job suspended-child interval.
Either use atomic Job association on supported Windows or explicitly close
that interval with a fail-closed recovery protocol. Define kill-on-close as
crash containment with possible unsaved state, distinct from normal stop
timeout policy. The proof spike must inject failure at each boundary, not
only after a healthy child is already running.

### DR-2 — P1: Target preflight is not reserved, and recovery provenance is mutable

**Anchors:** `design.md:146`, `design.md:201`, `design.md:214`,
`design.md:221`, `design.md:251`; PRD AC2/AC4/AC6.

B's instance lease is acquired only after A has stopped and been snapshotted.
A supported `install_runtime` or `apply_config` operation can therefore hold
or change B after its preflight and before launch, needlessly interrupting A.
Digest revalidation detects some changes but does not reserve B or guarantee
that all mutations are complete. A's running generation also points at mutable
profile/settings source files outside the instance: copying whatever those
files contain at snapshot time can attribute the just-stopped data to a runtime
or configuration it never used. Restarting A from current sources can silently
turn "recover the original selection" into a changed launch.

**Resolution:** Reserve B before the interrupting preflight and retain that
lease through launch/failure resolution; retain A's lease through snapshot
and any recovery. Define same-instance switching and a nonblocking lock order
so it cannot self-deadlock. Capture the running generation's exact profile,
locks/templates, selected host-settings input and launch argv/digests at
admission/start. Snapshot those captured sources alongside actual mutable
data. Recovery reuses the captured selection only after proving installed
runtime and relevant launch inputs still match; changed/ambiguous state
requires explicit operator recovery, never silent application/restoration.

### DR-3 — P1: "Admitted compatibility" has no enforceable representation

**Anchors:** `design.md:48`, `design.md:64`, `design.md:150`,
`design.md:201`, `design.md:216`, `design.md:266`; PRD AC8.

The allowed profile keys contain engine, display version, Java major and
arguments, but no compatibility/admission record. A newly copied profile with
valid artifact hashes is indistinguishable from a tested one, despite AC8
requiring independent admission. Readiness and semantic validation also rely
on version-specific Paper/Geyser behavior without naming their decoder or
adapter owner. Python's standard library does not parse YAML; grepping the
native YAML fields cannot safely establish their effective values.

**Resolution:** Define a small reviewed admission artifact tied to exact
profile/runtime/config digests, supported platform/Java, explicit native
readiness adapter ID and the required recorded native checks. Missing or
stale admission refuses managed starts; profile labels do not admit versions.
Identify the semantic configuration reader and its supported grammar or
dependency, with duplicate/type/alias/error policy and the actual fields
checked. State whether this release requires the current Geyser/NetherNet
capability set; do not silently treat a disabled/missing Geyser as ready or
introduce optional capabilities without a concrete current need. Native tests
are future admission evidence, not tests this document review can claim.

### DR-4 — P2: Legacy adoption and implicit save creation contradict strict preflight

**Anchors:** `design.md:82`, `design.md:100`, `design.md:104`,
`design.md:131`, `design.md:201`; existing
`.trellis/spec/backend/single-world-start.md`, "Entry points" and "Policy
signatures and validation".

The catalog example points at an unshipped `profiles/paper-26.2`, while root
profile adoption is described only as a "documented compatibility resolver."
There is no valid on-disk value telling the decoder to use that resolver.
Also, the current no-`--world`, no-policy path intentionally permits absent
properties and native first-run save creation. Requiring a complete save
marker for every target and adding strict startup semantics would break the
promised legacy behavior without declaring the change. An existence marker
also does not establish whole-save compatibility.

**Resolution:** Provide one exact, strict catalog representation for adopting
the root bundle, such as a reserved `profile: "."` with a synthesized baseline
descriptor; show a valid example and reject other incomplete profiles.
Publish a mode matrix for implicit legacy first boot, explicit `--world`,
catalog starts and switches. Preserve the known native legacy behavior or
clearly declare its deliberate change rather than claiming all legacy
regressions remain unchanged. Explicit world selection always requires its
existing native marker; managed cross-instance preparation needs an explicit
save/version admission responsibility.

### DR-5 — P2: Snapshot metadata can collide with valid native save names

**Anchors:** `design.md:251`, `design.md:259`; `scripts/backup.sh:155`,
`scripts/backup.sh:168`, `scripts/backup.sh:215`; `scripts/backup.cmd:57`;
PRD AC5/AC6.

The new snapshot adds a profile, manifests, template tree and a catalog
mapping alongside saves, but assigns no layout. Existing snapshots place
saves directly at the snapshot root and reserve only `config`, `plugins` and
`settings`. A valid save named `profiles` or a proposed metadata directory
could be merged with provenance during implementation. Retention isolation is
well specified, but namespace identity is only unique within a catalog, so
two deployments using a shared target and the ID `legacy` could prune one
another unless the operator ownership boundary is explicit.

**Resolution:** Specify the exact versioned snapshot layout and reserved-name
validation before any copying. Prefer a metadata envelope outside the save
namespace rather than an ever-growing set of reserved save names. State the
compatibility of existing unnamespaced snapshots and how manual restore reads
each layout. Require exclusive ownership of each `<backup-base>/<instance>`
namespace (or an explicit deployment namespace), persist/check that identity,
and refuse ambiguous reuse before freshness checks or pruning.

### DR-6 — P2: Registered raw-path tools and backup overrides need a migration contract

**Anchors:** `design.md:146`, `design.md:227`, `design.md:244`;
`implement.md` step 4; `scripts/backup_settings.py:68`,
`scripts/backup.sh:103`, `scripts/backup.cmd:28`.

Install/apply are said to detect registered raw paths, but catalog discovery
is otherwise cwd/repository-local. A path from a different worktree or a
missing catalog can bypass that registration test unless the root lease is
checked unconditionally. The backup wrappers currently accept a raw server
directory, read root settings, support `ALLOW_ONLINE`, and copy a whole
`SETTINGS_DIR`. The new managed snapshot promises selected-instance settings
and offline consistency. "Update wrappers" does not resolve those conflicting
inputs or the current global `paper-server.jar` process detection, which would
refuse backing up stopped B while A is running.

**Resolution:** Enumerate all affected entrypoints and resolve raw registered
paths to the same context without guessing from a different checkout; root
lease enforcement must not depend only on finding one local catalog. Define
unknown raw-path behavior. In managed mode refuse `ALLOW_ONLINE` and conflicting
settings/target overrides, scope offline checks to the selected instance,
and retain root-settings/whole-directory behavior only in the documented
legacy mode. Ensure `backup-debug.cmd` remains a delegate and cleanup receives
only validated namespace data. Include pack-service wrappers/scene arguments
in the inventory: shared public packs require an explicit immutable directory
and must not accidentally remain tied to the currently selected data root.

### DR-7 — P2: Foreground ownership does not preserve the existing console contract

**Anchors:** `design.md:19`, `design.md:127`, `design.md:141`,
`design.md:163`, `design.md:291`; existing direct-Java launchers and tmux
server panes.

The owner keeps Java stdin and IPC permits bounded lifecycle actions, but no
foreground console bridge is defined. Operators currently type commands in
the launcher or tmux pane. Delegation to an owner can silently remove console
input, duplicate/interleave writes with a switch, or turn Ctrl+C into an
owner crash (and Windows Job termination). A persistent owner across switches
also needs a defined `run` lifetime and exit status after multiple generations.

**Resolution:** Keep an explicit foreground stdin/output bridge to the active
child, serialize console writes with lifecycle operations, and suspend/refuse
interactive forwarding during transitions. Route Ctrl+C/terminal termination
through graceful shutdown where possible; distinguish an unavoidable abrupt
owner loss from an ordinary operator stop. Keep IPC restricted and document
background console availability. Define when foreground `run` exits, which
child status it propagates after switching, and how scene teardown waits for
owner completion before destroying the pane.

## Strengths and scope retained

- Outgoing mandatory backup, stop timeout refusal and one bounded recovery
  attempt are appropriate. Preserve successful-recovery exit 1 and avoid file
  rollback claims, particularly for same-instance save switches.
- Native world isolation, explicit install/apply, unrelated secret handling,
  pack URL immutability, current authentication facts and the occupied TLS
  port are accurately separated from future proxy migration.
- The fixed Python owner plus small OS adapters is bounded enough for the
  requested feature. Do not add a scheduler, general plugin system, arbitrary
  launch engines, public API, database or Velocity placeholder mode to solve
  these findings.

## Verification boundary

The design should resolve the contractual choices above now. It need not
claim or fabricate their future execution results. The implementation gate
must still prove Linux/Windows ownership intervals with real disposable helper
processes, failure-state transitions, backup containment/retention, wrapper and
scene behavior, and exact native Paper/Geyser/client compatibility for every
admitted profile. Those future gates remain open after a successful design
re-review.

## Final re-review — 2026-11-28

**Verdict: ready for user design approval. No unresolved blocking design
findings remain in the reviewed scope.** This verdict supersedes the initial
changes-requested verdict above; the initial findings remain as review history.

Re-read the revised `prd.md`, `design.md`, `implement.md`, and
`research/review-resolutions.md`, including the final catalog-only switch
clarification. The seven initial findings are closed at the design-contract
level:

| Finding | Re-review result |
| --- | --- |
| DR-1 | Closed: Linux explicitly inherits both lifetime leases; Windows requires atomic Job association and ordered launch intent/identity publication, with fail-closed incomplete launches. Crash termination is explicitly distinguished from normal timeout handling. |
| DR-2 | Closed: A and B remain reserved across interruption, snapshot and recovery, with nonblocking conflict handling and same-root reuse. Captured generation provenance and recovery input validation prevent silent substitution by changed sources. |
| DR-3 | Closed: an exact digest-bound, platform-scoped admission record and enumerated readiness adapter are required. Native evidence collection has an isolated bootstrap route. One strict safe YAML reader owns semantic checks, and required Geyser/NetherNet capability is explicit. |
| DR-4 | Closed: the exact root-profile sentinel and synthesized descriptor are specified. The mode matrix preserves legacy first boot; automatic switch requires catalog adoption and prepared saves, avoiding mixed legacy/switch backup contracts. |
| DR-5 | Closed: snapshot v2 separates runtime data from provenance and metadata; namespace UUID/instance ownership and locking precede freshness and pruning. Historical flat snapshots retain their restore procedure. |
| DR-6 | Closed: canonical root leases and identity markers govern raw writers independently of local catalog discovery. Managed backup overrides, selected-instance offline checks, debug delegation and the complete auxiliary-entrypoint inventory are explicit. |
| DR-7 | Closed: foreground console serialization, transition refusal, graceful signal handling, background limitations, owner lifetime/exit behavior and scene teardown waiting are now defined. |

The corrections did not introduce a new blocking contradiction in these
contracts. The additional admission record, snapshot envelope and small OS
adapters directly support the requested guarantees; no Velocity runtime,
performance investigation or general orchestration framework was added.

This is approval readiness for the design, **not runtime readiness or a claim
that implementation tests passed**. Before rollout, the implementation still
must pass its real-process Linux/Windows ownership spike (including creation
boundaries), recovery and backup tests, entrypoint regressions, and exact
native Paper/Geyser/client admission checks. Unsupported Windows primitives
must refuse safely; failure of the ownership spike returns to design review.
Task status remains planning until the user approves the reviewed design.
