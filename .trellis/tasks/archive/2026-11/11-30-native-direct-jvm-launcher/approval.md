# Approval Record: 11-30-native-direct-jvm-launcher

- **Approved By**: User (`ok`)
- **Approved At**: 2026-11-30T07:25:51+08:00
- **Task Path**: `.trellis/tasks/11-30-native-direct-jvm-launcher`
- **Base Commit**: `e99f184f328aaaf19af14174181cee99e51487a5`
- **Design Gate Verdict**: `PASS` (Round 2, `done=true`, D1–D8 all `met`, `blocking_findings: []` in `review/design-findings.json`)
- **design_sha256**: `f6a7c91e00663ebb6757cdd5877783489d7a271d9f71b991c10a1bbf8d86abe9`

## Locked Artifacts (Read-Only During Implementation)

- `.trellis/tasks/11-30-native-direct-jvm-launcher/prd.md`
- `.trellis/tasks/11-30-native-direct-jvm-launcher/design.md` (`sha256: f6a7c91e00663ebb6757cdd5877783489d7a271d9f71b991c10a1bbf8d86abe9`)
- `.trellis/tasks/11-30-native-direct-jvm-launcher/implement.md`
- `.trellis/spec/**`

## Approved Assumptions

1. Remove `load_control_reference` / `ControlReference` from `scripts/instance_context.py` (sole production callers were `serverctl.py status/stop`).
2. Retain `--mode control` alias in `scripts/python_environment.py` / `scripts/python-env.sh` while removing `cmd_down` Python calls in `scripts/scenes/frpc.sh`.
3. Optional keyword-only `executor=None` callback on `instance_lifecycle.run_instance` for unit testability without global `os.execv` patching; default path invokes `_exec_or_run`.
4. Remove unused `owned=None` parameter from `backup_instance.perform_offline_backup` (to be synced to `.trellis/spec/backend/deployment-backup.md` in Phase 3.3).
