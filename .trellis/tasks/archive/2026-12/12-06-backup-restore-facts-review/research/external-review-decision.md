# External Review Decision: Per-World Per-Instance & Safe Instance Restore

## Review Context

- 事实基线：`research/backup-restore-pipeline-facts.md`
- 既定前提：
  1. 纯离线备份模型已满足需求，不需要热备。
  2. 所有世界存档均为平级一等公民，不存在“主世界 vs 附庸活动图”的层级划分。
  3. CoreProtect / GriefPrevention 等有状态插件造成的跨 world 耦合**不是预期**。

## Core Architectural Decisions

1. **采用 `per-world per-instance`（一等公民世界 = 独立 catalog v2 instance）**
   - 原因：Paper/Bukkit 插件数据根固定在实例级 `plugins/<PluginName>/`；CoreProtect 单库 `database.db` 与 GriefPrevention `ClaimData/`+全局 `PlayerData/` 在单实例多 world 下必然耦合。
   - catalog v2 已原生共享 `entry`、`control_dir`、`deployment.lock`、`profile` 与去重 `backup.targets`，同时为每个 instance 提供独立的 `data_dir`、`plugins/` 与 Duplicacy `snapshot_id`。
   - 彻底退役 `--world` CLI 参数，并在代码层强制单实例单世界不变量（拒绝同一 `data_dir` 内并存多个顶级 `level.dat` 存档），避免再次漂移回单实例多世界耦合状态。
   - 拒绝“单实例内启动前切换插件目录”与“重型 per-world 语义清单 + 扩展脚本”方案。

2. **新增安全的整实例离线恢复能力（`serverctl.py restore` + `scripts/instance_restore.py`）**
   - 每个一等公民世界对应独立 `instance_id` 后，整实例恢复即等价于完整无裂脑的单世界恢复。
   - 恢复不变量：离线双租约（`deployment.lock` + `.instance-control/lease.lock`）、外置临时 `.duplicacy` 工作区、先 `verify_storage` 验证再恢复到同盘 staging 目录、校验哈希与 `level.dat` 基础完整性、**状态级 stash 与原子切换**（保留 `.instance-control/` 句柄与被排除的运行时二进制，确保 Windows/Linux 均可在持锁状态下安全切换且失败可回滚）。
   - 支持 `--dry-run` 只读计划与 `--to <dir>` 纯提取模式。

3. **修复已核实的 4 处备份管道缺陷**
   - `DEFAULT_FILTERS` 与 `EXCLUDED_TOP_LEVEL` 增加 `.duplicacy/` 排除。
   - `_validate_source_tree()` 尊重 `policy.exclude`（且在 `backup_policy.py` 校验 `e:` 正则合法性）。
   - `create_snapshot()` 调整为先向镜像 `copy` + 镜像 `prune`，再对主存储 `prune`，主存储失败明确标记 `primary_failed`。
   - `instance_lifecycle.py` 区分冷启动主存储失败与可选镜像失败告警文案。

4. **文档、Spec 与本地运行态收尾**
   - Phase 2（代码/测试/操作文档）：替换 `docs/INSTANCE-SOP.md` 过时的 layout6 恢复步骤为 Duplicacy 3.x + `serverctl.py restore` 流程；更新 `docs/SINGLE-WORLD-SOP.md` 反映 `--world` 退役与 `per-world per-instance`。
   - Phase 3（代码审查通过后）：同步 `.trellis/spec/backend/*.md`；安全迁移本地工作区 `instances/main/trials/` 为独立实例 `instances/trials/` 并执行端到端备份/验证/staging 恢复演练。
