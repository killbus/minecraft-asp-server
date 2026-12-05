# Approval Record: 12-05-griefprevention-plugin

- **Task Path**: `.trellis/tasks/12-05-griefprevention-plugin`
- **Base Commit**: `0ef01c071330c2a4eb47fc89b0436f18ba19de4c`
- **Design Gate Verdict**: `PASS` (Round 2, `done=true`, D1–D8 all `met`, `blocking_findings: []` in `review/design-findings.json`)
- **design_sha256**: `6266d175628cd5e9e91a43cda4918c86195489eebae1c72cd06fab916d8db875`
- **Approved By**: User (`ok`)
- **Approved At**: 2026-12-05T18:30:40+08:00

## Locked Artifacts (Read-Only During Implementation)

- `.trellis/tasks/12-05-griefprevention-plugin/prd.md`
- `.trellis/tasks/12-05-griefprevention-plugin/design.md` (`sha256: 6266d175628cd5e9e91a43cda4918c86195489eebae1c72cd06fab916d8db875`)
- `.trellis/tasks/12-05-griefprevention-plugin/implement.md`
- `.trellis/spec/**`

## Review Notes

- Round 1 passed against the pre-`0ef01c0` baseline. Round 2 re-checked the
  revision against the new `plugin-integration.md` spec and passed.
- `design.md §11.1` mentions an `--instance` shorthand for
  `install_runtime.py`/`verify_runtime.py`. At base `0ef01c0` those commands
  accept only `--lock`/`--server-dir`; `implement.md` Step 7 uses the correct
  pair. The reviewer verified this is a documentation shorthand, not a gap.
- `plugins/GriefPreventionData/messages.yml`, `_schemaVersion`, `softMute.txt`
  and `bannedWords.txt` are path-specific instance state; the classifier
  refusal tests make that explicit. `plugins/GrimAC/messages.yml` remains source.

## Assumptions for Human Review

1. `design.md §5.1` [ASSUMPTION]: GriefPrevention 16.18.7 enables on Paper 26.2 build 135. Modrinth metadata declares 26.2 but is not a guarantee; AC2 gates it. On failure, stop with `review/blocked.md`; do not switch to 17/18 or build 16.18.8 from source.
2. `design.md §6.2` [ASSUMPTION]: the plugin's config writer is stable enough that the second-boot normalized output is a suitable source template. AC4 checks value preservation, not byte identity, if the writer reorders keys.
