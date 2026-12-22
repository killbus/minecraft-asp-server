# Approval — Design Gate Lock (CoreProtect Blacklist)

- task: `.trellis/tasks/12-22-coreprotect-blacklist`
- base_commit: `5340fb0b27e9f17e73db8d77c69809f768d09c32`
- branch: `main`
- design: `design.md`
- design_sha256: `0e72750163d27234c655210d8840a939f3f8e4889534111a5218abe470937500`
- prd: `prd.md`
- prd_sha256: `2c6782544e54ce537691a49ac0af14f843e8810d4537e85a0581ce94a9fec780`
- approved_round: 2
- verdict: `PASS`, `done=true`, `D1-D8` all `met`, `blocking_findings=[]`
- reviewer: configured `Design Reviewer` profile (`codex/remote-magpie/auto/qwen3.8-flash`, `auto-review`, `xhigh`), agent `d5490f98-b339-4958-8acc-bbb7bcc551b6`
- findings: `review/design-findings.json`
- user_approval: `2026-12-22`, approved a one-off adoption task; production rollout and recurring upstream maintenance remain out of scope
- recorded_at: `2026-12-22`

`design.md` bytes are locked without modification. During Gate 2, the
Implementer and Reviewer must treat `prd.md`, `design.md`, `implement.md`,
`approval.md`, and `.trellis/spec/` as strictly read-only.
