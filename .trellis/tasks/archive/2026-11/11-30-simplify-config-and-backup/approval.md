# Approval Record: 11-30-simplify-config-and-backup

- **Approved By**: User (`ok`)
- **Approved At**: 2026-11-30T13:38:46+08:00
- **Task Path**: `.trellis/tasks/11-30-simplify-config-and-backup`
- **Base Commit**: `52a6f0cbc218d47c84573767e8177ff65dba62ad`
- **Design Gate Verdict**: `PASS` (Round 1, `done=true`, D1–D8 all `met`, `blocking_findings: []` in `review/design-findings.json`)
- **design_sha256**: `81ebe4abc649fc4fc932ca3dd8ba0ea13a60a599bc27374778eee8280f98fdf7`

## Locked Artifacts (Read-Only During Implementation)

- `.trellis/tasks/11-30-simplify-config-and-backup/prd.md`
- `.trellis/tasks/11-30-simplify-config-and-backup/design.md` (`sha256: 81ebe4abc649fc4fc932ca3dd8ba0ea13a60a599bc27374778eee8280f98fdf7`)
- `.trellis/tasks/11-30-simplify-config-and-backup/implement.md`
- `.trellis/spec/**`

## Approved Assumptions

1. Keep `--mode` (`runtime`/`control`) compatibility alias in `scripts/python_environment.py` while removing all `PyYAML` pin and import checks.
2. Replace `_refuse_registered_ancestor` in `scripts/instance_guard.py` with declared-instance ancestry check inside `declared_context` (no `identity.json`).
3. Exclude top-level `.instance-control` and `.tmp` from snapshot `data/` in `scripts/instance_backup.py`.
4. In `scripts/python-env.sh` and `scripts/python-env.cmd`, when falling back to system `PATH`, set `ASP_PYTHON` to the resolved absolute executable path before calling `python_environment.py`, while explicit empty/invalid `ASP_PYTHON` or malformed `settings/python.path` still fails exit `2`.
