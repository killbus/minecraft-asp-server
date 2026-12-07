# Per-World Per-Instance Enforcement, Backup Fixes, and Safe Instance Restore

## Goal

基于外部评审结论确立 **`per-world per-instance`** 架构：彻底退役 `--world` 参数并在代码层强制单实例单世界隔离（杜绝 CoreProtect / GriefPrevention 等有状态插件跨 world 耦合），修复 Duplicacy 备份管道已核实缺陷，提供安全的整实例离线恢复能力（`serverctl.py restore`），更新过时的恢复 SOP，并在代码审查通过后同步后端 spec 与迁移本地 `instances/main/trials` 为独立实例。

## Confirmed Decisions

- 离线备份模型保持不变，不需要热备。
- 所有世界存档均为平级一等公民；CoreProtect / GriefPrevention 跨 world 耦合不是预期，采用 `per-world per-instance` 解决。
- 彻底退役 `--world` 启动参数，代码层强制单实例单世界。
- 恢复采用整实例模型（不建 per-world 语义清单或扩展脚本框架），通过 `serverctl.py restore` 提供安全的离线双租约 + staging 校验 + stash 切换闭环。
- 本任务直接在当前 Windows 仓库目录推进（不新建 git worktree），按 Paseo Agent Profiles（`Design Reviewer -> Design Reviser -> approval.md -> Implementer -> Reviewer`）闭环执行。

## Requirements

| ID | Requirement |
| --- | --- |
| R1 | **退役 `--world` CLI 参数**：从 `scripts/serverctl.py`、`scripts/start.sh`、`scripts/start.cmd`、`scripts/check_scene.py`、`scripts/select_resource_pack.py`、`scripts/scenes/frpc.sh`、`scripts/scenes/frpc-shared-tcp.sh` 移除 `--world` 选项；传入 `--world` 时以用法错误退出码 `2` 拒绝并给出迁移至 `--instance ID`（`per-world per-instance`）的提示。`DeploymentContext.select()` / `run_instance()` 不再接受外部 `world` 覆盖，始终从 `server.properties` 的 `level-name`（默认 `world`）解析唯一主存档。 |
| R2 | **代码层强制单实例单世界不变量**：在 `scripts/instance_context.py` 中增加单世界目录不变量校验：检查 `data_dir` 顶层目录（跳过系统/排除目录及合法同级维度目录 `<save>_nether`、`<save>_the_end`），若发现除 `server.properties` `level-name` 之外的第二个包含 `level.dat` 的顶级存档目录，则在启动预检（`for_start=True`）与离线备份/恢复前以 `VerificationError` 明确拒绝，提示拆分为独立 `catalog v2` 实例。保留 `settings/<instance>.json` 的 `resource_packs` 现有 schema（`default`/`worlds`）兼容。 |
| R3 | **修复 Duplicacy 备份管道 4 处已核实缺陷**：(a) `DEFAULT_FILTERS` 与 `EXCLUDED_TOP_LEVEL` 增加 `.duplicacy/` 排除；(b) `_validate_source_tree()` 尊重 `policy.exclude` 规则（且 `backup_policy.py` 对 `e:` 正则做纯校验，非法正则在解码阶段拒绝）；(c) `create_snapshot()` 先向各镜像 `copy` 与镜像 `prune`，最后对主存储 `prune`，且主存储任意阶段失败均使 `SnapshotResult.success == False`（即使 `require_all == False`）；(d) `instance_lifecycle.py` 冷启动备份失败时准确区分主存储失败告警（`WARN: pre-start primary backup failed: ...`）与可选镜像失败告警（`WARN: optional snapshot mirror: ...`）。 |
| R4 | **新增安全的整实例离线恢复能力**：新增 `scripts/instance_restore.py` 并在 `scripts/serverctl.py` 暴露 `restore INSTANCE [--revision N] [--target INDEX] [--to DIR] [--dry-run] [--chunks] [--json]`：Python 3.11+ 纯标准库；全程使用临时外置 `.duplicacy` 工作区（零 `.duplicacy` 写入 `data_dir` 或目标目录）；先调用 `verify_storage()` 验证所选目标与 revision（未指定 `--revision` 时解析最新 revision）；支持 `--dry-run` 只读输出恢复计划（不拿锁、不写盘）；支持 `--to DIR` 提取到空/不存在且不与受保护路径重叠的目标目录（不修改实例）；默认原地恢复模式强制持有 `deployment.lock` + `<data_dir>/.instance-control/lease.lock`（冲突退出码 `3`），先 `duplicacy restore -r <rev> -hash` 到同盘 staging 目录并执行源安全校验（无软链/硬链、主存档 `level.dat` 存在且可 gzip 解压、满足单世界不变量），再在**保留 `.instance-control/` 句柄与被排除运行时文件（`paper-server.jar`、`libraries/`、`versions/`、`cache/`、`logs/`、`crash-reports/`、顶层 `plugins/*.jar` 等）原地不动**的前提下，将现有状态条目移至同盘 stash 目录并将 staging 状态条目切入 `data_dir`（中途失败尽力从 stash 回滚，成功保留 stash 路径供人工确认）。退出码：`0` 成功、`1` 验证/恢复失败、`2` 参数/catalog/路径错误、`3` `LeaseBusy`。 |
| R5 | **更新运维文档**：将 `docs/INSTANCE-SOP.md` 中过时的 layout6 恢复章节替换为适配 Duplicacy 3.x 与 `serverctl.py restore` / `verify_backup.py` 的完整恢复 SOP；更新 `docs/SINGLE-WORLD-SOP.md` 明确 `--world` 已退役、多世界必须 `per-world per-instance`。 |
| R6 | **Phase 3 Spec 同步（代码审查 PASS 后）**：在 Code Reviewer 输出 `PASS` 后，更新 `.trellis/spec/backend/{deployment-backup,instance-lifecycle,single-world-start,config-bundle}.md` 使契约文档与新实现完全一致（Phase 2 实现期间 `.trellis/spec/` 只读）。 |
| R7 | **Phase 3 本地运行态迁移与实测（代码审查 PASS 后）**：清理 `instances/main/.duplicacy` 残留，对 `main` 做完整离线备份并验证；将本地 gitignored 目录 `instances/main/trials/` 迁移为独立 catalog v2 实例 `instances/trials/`（配置 `settings/instances.json`、`settings/trials.json`，安装运行时并应用配置，使 `main` 与 `trials` 各自通过 `serverctl.py run <id> --check`、`serverctl.py backup <id>`、`verify_backup.py --instance <id> --chunks` 及 `serverctl.py restore <id> --to <staging> --chunks` 端到端实测）。 |

## Scope

### In Scope

- Phase 2（受 `Reviewer` 审查范围）：R1–R5 所涉 `scripts/`、`docs/`、`tests/` 代码与文档更新。
- Phase 3（`Reviewer` PASS 后由主控推进）：R6（`.trellis/spec/backend/*.md` 同步）与 R7（本地 gitignored `instances/main/trials` 迁移与 Windows 实测）。

### Out of Scope

- 在线热备（RCON / `save-off` / WAL 在线快照 / 常驻守护进程）。
- 单实例内 per-world 恢复、per-world 插件数据切换脚本、重型语义清单或扩展脚本框架。
- 修改 `settings/<instance>.json` 的 `resource_packs` schema（保持 `default`/`worlds` 兼容，仅移除 `--world` 覆盖入口）。
- 多实例间自动同步 `whitelist.json` / `ops.json` / `banned-*.json`（保持显式运维管理）。
- 生产远端主机部署或修改 `scripts/instance_process.py` / `scripts/instance_process_windows.py` 锁原语。
- 自动 `git commit` / `git push`。

## Acceptance Criteria

| ID | Observable Result | Requirements |
| --- | --- | --- |
| AC1 | `serverctl.py run`、`start.sh`、`start.cmd`、`check_scene.py`、`select_resource_pack.py`、`scripts/scenes/frpc.sh`、`scripts/scenes/frpc-shared-tcp.sh` 均拒绝 `--world` 并返回退出码 `2`；原有 `--instance` 正常启动与预检全部通过。 | R1 |
| AC2 | 当 `data_dir` 下同时存在两个包含 `level.dat` 的顶级存档目录（非同级 `_nether`/`_the_end`）时，`DeploymentContext.select(..., for_start=True)`、离线备份及原地恢复均抛出 `VerificationError` 并拒绝执行；仅有唯一主存档（及可选同级维度目录）时通过校验。 | R2 |
| AC3 | 备份过滤集排除 `.duplicacy/`；`policy.exclude` 排除的目录/文件不会被 `_validate_source_tree` 误报软/硬链错误，非法 `e:` 正则在 `decode_backup_policy` 阶段被拒绝；`create_snapshot` 先向镜像 `copy` 再对主存储 `prune`，主存储 `prune` 失败返回 `success == False` 但镜像仍收到新 revision；冷启动主备失败打印主备告警而非 `optional snapshot mirror`。 | R3 |
| AC4 | `serverctl.py restore <instance>` 支持 `--dry-run`（不拿锁、不写盘、返回 JSON 计划）、`--to <dir>`（提取到独立目录并校验，不改原实例）及默认原地恢复（持双租约，锁被占退出码 `3`，零 `.duplicacy` 写入 `data_dir`，保留 `.instance-control/lease.lock` 与排除的运行时 JAR/目录，原地旧状态移入 stash，staging 经 `-hash` 与 `level.dat` gzip 校验后原子切入，中途失败回滚 stash）。 | R4 |
| AC5 | Windows 下执行 `ruff check scripts tests` 零报错，且 `.\.venv\Scripts\python.exe -m unittest discover -s tests` 全部通过（含针对 R1–R4 的完整单元与真实 Duplicacy 端到端测试）。 | R1–R4 |
| AC6 | `docs/INSTANCE-SOP.md` 恢复章节已移除已退役 layout6 步骤并完整记录 Duplicacy 3.x + `serverctl.py restore` 流程；`docs/SINGLE-WORLD-SOP.md` 已移除 `--world` 切换说明并明确 `per-world per-instance`。 | R5 |
| AC7 | Phase 3.3 完成 `.trellis/spec/backend/{deployment-backup,instance-lifecycle,single-world-start,config-bundle}.md` 契约同步，与最终实现无矛盾。 | R6 |
| AC8 | Phase 3 本地 `instances/main/` 仅保留 `world/`，独立实例 `instances/trials/` 已注册于 `settings/instances.json`；`main` 与 `trials` 均通过 `serverctl.py run <id> --check`、`serverctl.py backup <id>`、`verify_backup.py --instance <id> --chunks` 及 `serverctl.py restore <id> --to <staging> --chunks` 实测。 | R7 |
