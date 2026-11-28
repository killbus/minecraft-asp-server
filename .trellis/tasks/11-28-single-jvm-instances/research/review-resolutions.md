# Design review dispositions

Date: 2026-11-28. First review: `design-review.md`. These are document fixes,
not claims of native implementation tests. A re-review follows these changes.

| Finding | Correction | Location |
| --- | --- | --- |
| DR-1 / P1 | Linux child retains both deployment and instance leases. Windows uses atomic Job association, intent-before-create and identity-before-resume; incomplete intent blocks starts. Crash termination/possible unsaved state is explicit. Helper spike injects each interval. | design section 4; implement step 1; AC1 |
| DR-2 / P1 | Reserve A+B before interruption, nonblocking ordering and same-root reuse. Capture immutable generation sources, snapshot them, verify runtime/semantic inputs before recovery. Drift refuses without auto-apply. | design sections 4–6; implement step 3; AC4/6 |
| DR-3 / P1 | Define digest-linked admission record/platform/readiness evidence and isolated bootstrap harness. One semantic reader uses pinned safe YAML parsing with strict rejection. Catalog mode requires current Geyser/NetherNet capabilities. | design section 2; implement step 2; AC8 |
| DR-4 / P2 | Exact root `profile: "."` sentinel and synthesized descriptor; mode matrix preserves legacy native first boot while catalog starts/switches require prepared saves. | design section 2; AC7 |
| DR-5 / P2 | Snapshot v2 separates data from provenance. Namespace owner UUID/ID marker and locking reject cross-deployment reuse. Old flat snapshots retain their restore procedure. | design section 6; AC6 |
| DR-6 / P2 | Root leases apply independently of local catalog; identity markers resolve registered raw paths. Managed overrides refuse; backup checks selected instance and preserves legacy semantics only for unmarked roots. Full entrypoint inventory includes pack serving. | design sections 3, 6, 7; implement steps 2/4 |
| DR-7 / P2 | Foreground console bridge and serialized transition behavior, graceful signal handling, background limitations, owner lifetime/exit code and scene wait behavior are explicit. | design sections 3/7; implement step 4; AC7 |

Latest user steering remains unchanged: Velocity has additional performance
cost and is deferred; do not research that cost. No live code/spec changes,
server operations or world migration are part of this delivery.

Re-review clarification: automatic `switch` requires explicit catalog adoption.
Implicit legacy retains manual stop/select/start, first boot and flat snapshots.
This avoids silently adding catalog admission/provenance requirements to the
existing no-catalog operation. Reviewer agreed with this boundary.
