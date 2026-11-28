# Independent design review — deployment backup policy

Date: 2026-11-28. Baseline supplied by the parent: `6581d90`.
Review scope: task PRD/design/implementation plan, applicable check.jsonl specs,
repository-evidence.md and static inspection of the real consumers. No product,
spec, host configuration, runtime or git changes were made by this reviewer.

## Initial verdict

**CHANGES REQUESTED before final design approval.** The chosen ownership,
explicit schema-v2 migration and layout-2 provenance approach are appropriate.
Three contracts below need tightening. They are design decisions, so this review
records them rather than changing the parent-owned design documents.

This verdict is about planning only. Passing a later design re-review will not
authorize implementation, native acceptance, Windows testing or rollout.

## Findings (fixed)

None in this review pass. Only this report was written.

## Findings (not fixed)

### D1 — High: the direct managed backup gateway can bypass the live owner's frozen policy

Design sections 3–4 require one policy throughout an owner lifetime, but the
manual operation row distinguishes IPC from an offline route without defining
which route the shell wrappers and registered raw roots must choose. The
existing route is materially different from serverctl's route:

- `scripts/serverctl.py:242` dispatches backup through live-owner IPC.
- `scripts/backup_instance.py:48` always resolves and directly calls
  `backup_selected`; `:57` loads a fresh deployment and `:61` resolves a raw root
  through its registration.
- `scripts/backup_instance.py:19` acquires only the selected root lease, and
  `:28` deliberately allows a different owned instance to run.
- `scripts/instance_guard.py:115` returns a live child identity; it does not
  establish equality with an owner's captured policy.

Consequently, A can run with policy P0, the catalog can be edited to P1, and a
wrapper/raw-root backup of stopped B can copy/prune using P1 even while
`serverctl backup B` is required to refuse. A preliminary status lookup alone
would also leave an owner-start race between the lookup and the offline copy.

Minimal fix: define a single managed dispatch boundary for serverctl, wrappers
and registered raw roots. Before acquiring B's root lease, authenticate and
dispatch to a live owner, whose serialized handler compares current policy to
the captured owner policy. Inconclusive liveness, missing/inconsistent ownership
evidence or failed live-owner IPC must refuse rather than silently select an
offline path. When genuinely offline, take the deployment lease and then B's
root lease, revalidate ownership/configuration, and retain both through copy and
pruning. An internal managed `backup_selected` must require the held offline
lease/capability instead of remaining an unrestricted alternative entrypoint.
Legacy behavior remains separate.

Required later regressions: edit P0→P1 while A runs, then invoke serverctl,
`--instance` wrapper and registered raw B; all refuse without destinations or
retention changing. Cover owner start racing the offline operation, unavailable
IPC with a live owner, indeterminate creation evidence, and normal stopped-B
backup through A's owner. Lock ordering must remain deployment before root.

### D2 — Medium: manual provenance needs one freshly checked instance selection, not only policy equality

Design section 4 specifies fresh policy comparison, and section 6 calls manual
evidence current/checked. It does not explicitly resolve the existing split
between cached context and live source files:

- `scripts/instance_lifecycle.py:451` selects manual backup from cached
  `self.deployment`, then captures source bytes at `:465`.
- `scripts/instance_backup.py:189` builds provenance with cached profile bytes
  and declaration, but reads current settings, locks and templates from disk
  (`:195` and `:211`).
- `scripts/instance_context.py:551` already owns source/context drift checks,
  but the present manual path does not call that validator before capture.

With unchanged backup policy, an edited B declaration or settings document can
therefore still mix a stale selected mapping/root with newer evidence. Comparing
only policy/bases does not close this gap. Outgoing running-generation snapshots
have a different intentional rule and must retain their captured bytes.

Minimal fix: explicitly give managed manual backup a fresh operation context
under its held leases. Check the selected deployment/control/instance/root
binding against the reserved context and the owner's ownership; refuse binding
drift. Validate the selected settings/bundle and capture the source bytes from
that same checked selection, with a drift check around capture where necessary.
Compatible offline configuration edits may be observed consistently, or may be
refused with restart guidance, but cached and current sources must not mix.
Keep the outgoing-generation capture path separate.

Required later regressions: unchanged backup policy with B's settings changed,
selected declaration/root changed, and a source edited during manual capture;
each produces one coherent offline observation or refuses before snapshot
publication. Include the same cases through live-owner and offline dispatch.

### D3 — Medium: candidate retention adds an unspecified destructive subsystem

Design section 8 and the implementation matrix currently require candidate
snapshots to honor keep/retention. This is more than replacing policy inputs:

- `tests/native_instance_acceptance.py:325` has no inventory, retention or
  freshness implementation. It writes `candidate-<uuid>` directories and a
  separate `candidate-snapshot.json` envelope (`:340`, `:354`).
- There is no chronological timestamp field or verifier defining old candidate
  directories as safe deletion candidates. A CANDIDATE-OWNER.json at `:336`
  proves namespace identity, not ownership/integrity of every child directory.
- Production inventory at `scripts/instance_backup.py:536` only recognizes
  timestamp directories and layout-2 metadata. Its verifier/cleanup must not be
  applied blindly to candidate envelopes.
- Candidate snapshot validation reloads mutable deployment configuration at
  `tests/native_instance_acceptance.py:310`, including again inside the target
  loop at `:333`. That coupling also needs separation to preserve the intended
  captured-policy rule after switch preflight.

Smallest scope-consistent fix: defer new candidate pruning/freshness entirely.
Have the harness share policy decoding, immutable captured bases/policy and the
primary/optional/required-mirror success rule, while always taking fresh test
snapshots and never deleting candidate history. Record keep and cold interval
as declared policy with explicit candidate applicability/limitations; do not
present those observations as validation of production retention/freshness.
Separate rechecking scratch/source/path/namespace safety from reloading mutable
policy into an already-captured snapshot. Production Linux fixture tests remain
responsible for retention and cold interval behavior.

If candidate retention is retained instead, it needs a separate complete design
for deterministic age ordering, candidate envelope verification, recognized
identity-bearing children, incomplete/unknown/foreign history, held namespace
leases, containment/link rechecks and completion-before-prune. That additional
subsystem is unnecessary for the stated policy-ownership objective.

Required later regressions for the smaller scope: candidate mirrors preserve
primary and require_all semantics, every candidate snapshot is fresh, no
existing child is deleted, observations disclose unapplied settings, and a
mid-switch policy edit never redirects an outgoing captured copy. Actual unsafe
path/isolation changes still refuse.

## Other reviewed boundaries

- Catalog v2 is a deliberate migration; keeping shared profile/admission and
  host-settings versions at 1 avoids broadening the shared `_version` helper.
  Rejecting per-instance backup sections avoids a stale second policy owner.
- Environment refusal includes nonempty `0` at both client and owner; the
  narrow control path must remain outside those checks.
- The design correctly separates pre-interruption drift refusal from an edit
  after preflight: captured outgoing snapshot first, then refusal to launch B
  or recover A using drifted inputs. Same-selection checks are included.
- The proposed control-reference loader has a bounded guarantee: duplicate-free
  valid JSON and intact control fields, without backup/settings/profile loads.
  It does not claim to recover arbitrary malformed JSON or moved control paths.
- Extending the hashed selected catalog mapping preserves the layout-2 file
  set and old envelope-reader compatibility. Keep v1 mapping acceptance and
  current exact manifest/identity checks. Pure historical path checks should
  recognize both supported absolute path syntaxes independent of the verifying
  host; do not apply current-host disk/path resolution to archived evidence.
- Legacy helper refusal for catalog/registered raw roots and existing
  backup_cleanup.ps1 catalog refusal avoid a competing managed policy/pruner.
- The dedicated source-v1 inventory for candidate isolation is necessary;
  control-only decoding would omit external source backup bases. No public
  admission/start validation bypass is warranted.
- Runtime specs should be synchronized only after implementation. Current
  planning documents correctly leave Windows/native admission pending.

## Verification

- Lint: not run; this is a design-only review with no implementation authorized.
- TypeCheck: not run; no product code changed.
- Tests: not run. Windows tests are paused; no runtime launches occurred.
- Static review: read check.jsonl context, PRD/design/plan/research and traced the
  relevant context, owner, backup gateway/core, guard, control and candidate code.
- Scope: reviewer wrote only `research/design-review.md`; no git mutations.

## Scope correction before re-review

The parent relayed the user's explicit correction during review:
“无清单的旧单服模式应该迁移而不是兼容。” New operational paths must require
catalog v2; preserving implicit legacy runtime/backup/environment behavior is no
longer a requirement. The initial pass above records the documents as reviewed,
not the final approved direction. Its statements recommending continued legacy
operation are superseded by this correction.

The user subsequently clarified: “历史备份只需产出一个legacy脚本就可以了，
不需要入core”. The final rewrite will therefore remove historical format,
control and inventory compatibility from core. Proposed revised boundary:
catalog v2 and snapshot layout 3 only in core; a standalone read-only historical
verifier handles flat/layout-2 history. Stop with the old release before
upgrading, and migrate source declarations before candidate isolation. An
explicit catalog root profile adapter remains a managed instance, not an
implicit legacy operating mode. D1–D3 remain relevant, while the original
layout-2/legacy-compatibility observations above are superseded.

## Final re-review — 2026-11-28

**PASS for design delivery. No unresolved blocking design findings.**

Reviewed the final rewritten `prd.md`, `design.md`, `implement.md`, both context
manifests, `review-resolutions.md` and the concise `current-evidence.md` against
the actual code paths inspected in the first pass. This verdict supersedes the
initial CHANGES REQUESTED verdict for the revised scope. Initial findings above
remain an audit record and are not current unresolved findings.

### Findings (fixed in design)

| Finding | Verified final disposition |
| --- | --- |
| D1 — managed gateway bypass/start race | Design §4 requires one dispatcher for serverctl, wrappers and originating-catalog raw roots before the root lease; live owner uses authenticated serialized IPC, uncertainty/failed IPC refuses, and offline holds deployment then root leases through copy/prune. Internal direct copy requires the held capability. Execution/test matrix covers both bypass and owner-start races. |
| D2 — cached/current manual provenance mixture | Design §4 defines a fresh checked operation selection under leases, compares binding/declaration/policy, validates sources and rechecks around capture. Declaration drift refuses; coherent stopped-instance settings edits can be observed. Running-generation outgoing evidence stays separate. |
| D3 — underdesigned candidate deletion/freshness | Design §9 explicitly defers pruning/freshness, always copies freshly including cold observation, discloses unapplied keep/cold policy and enforces only the shared mirror success contract. No new candidate deletion subsystem is introduced. |

Further review clarifications are also incorporated:

- Design §5 limits captured continuation to safe valid policy-only drift and
  rechecks current topology/protected paths before copy/prune. New overlaps,
  layout changes and invalid/unreadable declarations refuse; captured paths do
  not override present safety. Candidate isolation uses the same distinction.
- Snapshot options are projected by operation: cold may use its interval;
  switch/manual force zero. Keep/mirror/bases must equal the captured policy.
- Layout-3 evidence verification uses pure policy/path representation checks,
  supports Windows/POSIX recorded absolute paths on either verifier host, and
  does not require current catalogs or historical destination disks. Tests
  explicitly cover Windows evidence on Linux and removed/unavailable targets.
- Context manifest reasons identify which live specs are superseded, preventing
  the initial compatibility direction from being mistaken for final scope.

### Migration and scope verdict

The revised design consistently follows both user corrections. Core requires
catalog v2 for one or many instances, removes settings backup/environment
overrides and implicit runtime/copier behavior, and uses only snapshot layout 3.
Old flat/layout-2 handling is confined to one self-contained read-only legacy
verifier. Core does not call it, does not grant old history freshness/keep credit
and does not prune it. Current-format corrupt evidence refuses; unknown history
is left untouched. Existing namespace identity remains stable and aggregate
history exceeding keep is documented.

The migration is operationally explicit: use the prior release to stop and take
its offline backup before replacing code, preserve data/identity, reconcile one
policy, and adopt only the exact checked root adapter if necessary. New core
offers no absent/v1 control or candidate-inventory compatibility. The narrow v2
control loader continues to ignore backup/settings failures while preserving
control authentication and identity checks. Rollback after old-root adoption
accounts for the changed registration rather than deleting markers blindly.

Declared unmarked roots can still be prepared before runtime/admission, but raw
mutations cannot use an undeclared or nested root. Pure artifact checks remain
read-only and generic. Source/candidate v2 requirements, isolated candidate
evidence, and pending admission are explicit. This bounds the change without a
named-policy framework, backup service, automatic converter or restore system.

### Findings (not fixed)

None unresolved in the final design. No implementation fixes were attempted or
claimed. D1–D3 are resolved as planned contracts and still require implementation
and their listed regressions in the subsequent authorized task phase.

### Verification

- Lint: not run / not applicable to this planning-only review.
- TypeCheck: not run / not applicable; no product code changed.
- Tests: not run. Windows execution remains paused; no helper or native runtime
  was launched. Required future Linux gates are in `implement.md`.
- Static review: final requirements/acceptance/implementation gates are coherent
  with the revised contracts and cited consumer paths.
- Reviewer writes: only this report. No product/spec/configuration changes,
  live-data actions, git mutations or nested agents.

This is approval to deliver the reviewed design, **not** user implementation
approval, proof of passing tests, native admission, Windows acceptance or rollout
authorization. Product implementation remains pending the next approval gate.
