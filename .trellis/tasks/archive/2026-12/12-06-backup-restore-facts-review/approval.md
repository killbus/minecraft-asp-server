# Approval — Design Gate Lock (12-06 Per-World Per-Instance & Safe Instance Restore)

- task: `.trellis/tasks/12-06-backup-restore-facts-review`
- base_commit: `826903651506d5dc7b0d64b0550ca8f4a4c1cf29`
- branch: `feat/griefprevention-plugin`
- design: `design.md`
- design_sha256: `e8a92c9931e2fde4b66648e92beeb66fa9b2e1a2c83b8275b221b0538878a4f3`
- prd: `prd.md`
- prd_sha256: `113fc6075b2f674062257c1c4ef28e19dacb2a1712de3cdf0903565c5752195b`
- approved_round: 1
- verdict: `PASS`, `done=true`, `D1-D8` all `met`, `blocking_findings=[]`
- reviewer: configured `Design Reviewer` profile (`codex/remote-magpie/auto/qwen3.8-27b`, `auto-review`, `xhigh`), agent `e7610290-deaa-4f77-83fc-3d7977240793`
- findings: `review/design-findings.json`
- recorded_at: `2026-12-06`

`design.md` bytes are locked without modification. Implementer and Reviewer must treat `prd.md`, `design.md`, `implement.md`, `approval.md`, and `.trellis/spec/` as strictly read-only during Phase 2. Phase 3 spec updates and local `instances/main/trials` migration occur only after Code Reviewer outputs `PASS`.
