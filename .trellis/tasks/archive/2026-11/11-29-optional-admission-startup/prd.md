# Optional admission evidence at startup

## Goal

Allow ordinary prepared instances to start before manual gameplay acceptance.
The user requested this correction and explicitly asked for lightweight handling:
one implementation/review cycle, no separate design project or policy framework.

## Requirements

- Remove affirmative admission from normal selection/run/start/switch, scene
  checks, installed semantics, readiness and generation provenance. Missing or
  safely readable invalid/stale/other-platform evidence is not a startup gate.
- Preserve catalog/profile/template/runtime/save/Java validation, adoption,
  process leases/ownership, ports, config semantics, backups and actual
  Paper/Geyser readiness. The implemented runtime contract selects the existing
  supported readiness adapter; never fabricate an Admission to make it run.
- Keep admission2, strict explicit prepare/publish validation and layout5
  preservation. Launch provenance truthfully freezes existing observations.
  Unsafe/unreadable files still refuse safe capture, as do source changes during
  capture. No archive version change or silent omission of known references.
- Report the captured acceptance status in successful preflight output or a
  concise launch diagnostic, reusing provenance rather than a new parser/state.
- Keep isolated native testing available; remove its synthetic admission
  workaround while preserving isolation and pending manual checks.
- Update current operator docs and specs. Historical archives/tasks stay intact.

## Acceptance Criteria

- No-admission prepared/adopted fixtures pass ordinary scene/lifecycle preflight,
  real readiness and generation snapshot verification with status absent. No
  normal startup creates admission.json.
- Safe invalid/stale/other-platform evidence is observed accurately without
  requiring manual startup approval; unsafe evidence still refuses capture.
- Bad runtime/config/save/Java and conflicting process/ports still refuse.
  Current-child logs, owned listeners and Minecraft status remain required.
- Explicit evidence validation/publication remains strict. Existing backup
  formats, source drift checks and owner-frozen generation records remain valid.
- Targeted tests and an independent review pass. Linux validation uses isolated
  code; deployed production receives read-only preflight, not an automatic JVM
  launch or an assertion of gameplay acceptance.

## Notes

Gate sites: DeploymentContext.select, paper_profile.validate_semantics,
instance_readiness.Readiness and capture_context_provenance. Reuse the existing
admission-observation helper and --check output. No strict mode, skip flag,
catalog field, permissions framework or mandatory client workflow is added.
No native/config/settings migration is needed. Existing startup command stays
the same. Scope includes verified code delivery to the stopped deployment under
the existing production-fix authorization; preserve recovery inputs and unrelated
local work. Older spec statements mandating admission are intentionally replaced
only for startup authorization; all other safety/observation contracts remain.
