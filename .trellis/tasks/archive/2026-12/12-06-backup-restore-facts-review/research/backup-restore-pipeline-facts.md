# Backup/Restore Pipeline Facts（已核实事实文档）

> 本文记录经代码与运行目录逐项核实后的客观事实，出处随文标注；独立评审结论见 `research/external-review-decision.md`。

## 1. 备份管道

### 1.1 引擎

- 备份引擎是外部原生二进制 **Duplicacy CLI 3.x**（本地实测版本 3.2.4，`D:/Applications/Scoop/shims/duplicacy.exe`）。Python 侧仅使用 3.11+ 标准库，零第三方依赖。
- 证据：`.trellis/tasks/11-30-migrate-modern-backup/research/duplicacy-cli-verification.md:3`、`.trellis/spec/backend/deployment-backup.md:45-46`。

### 1.2 策略声明

- 备份策略声明在 **catalog v2**（`settings/instances.json`）的 `backup` 成员中，必需键为 `targets`、`retention`、`require_all`、`cold_start`；可选键 `password`（`env:NAME` 形式）、`zstd`、`binary`、`exclude`。
- 旧整数 `backup.keep` 被明确拒绝并返回迁移错误；旧的整目录拷贝快照（`data/`、`manifest.sha256`、`COMPLETE`）已退役。
- 证据：`scripts/backup_policy.py:15-129`、`.trellis/spec/backend/deployment-backup.md:52-65`。

### 1.3 备份范围（状态过滤集）与已发现实现缺陷

- 快照是 **instance 级整树**，应用**状态过滤**（`DEFAULT_FILTERS`）：排除 `.instance-control/`、`.tmp/`、`logs/`、`crash-reports/`、`cache/`、`libraries/`、`versions/`、`paper-server.jar`、顶层 `plugins/*.jar`；保留原生世界目录、插件数据目录、配置、玩家 JSON。
- **已核实缺陷 1（缺失 `.duplicacy/` 排除）**：`scripts/instance_backup.py:20-32` 的 `DEFAULT_FILTERS` 与 `EXCLUDED_TOP_LEVEL` 未排除 `^\.duplicacy/`。本地运行目录 `instances/main/.duplicacy/` 与仓库根目录 `.duplicacy/` 已出现手工 Duplicacy 残留，若不排除会将 `.duplicacy/cache` 卷入快照。
- **已核实缺陷 2（`policy.exclude` 未参与安全预检）**：`scripts/instance_backup.py:248-267` 的 `_validate_source_tree()` 仅跳过硬编码的 `EXCLUDED_TOP_LEVEL`/`EXCLUDED_TOP_FILES` 和顶层 `plugins/*.jar`，未跳过 `policy.exclude` 排除的目录/文件。
- **已核实缺陷 3（主存储 `prune` 在镜像 `copy` 之前执行）**：`scripts/instance_backup.py:296-315` 先执行 `_prune("default")` 再 `copy` 到 `mirror_<i>`，若主存储 `prune` 报错，新 revision 虽已写入主存储却不会复制到镜像。
- **已核实缺陷 4（冷启动主目标失败告警文案失真）**：`scripts/instance_lifecycle.py:98-104` 调用 `create_snapshot` 时未区分主目标失败与镜像失败，主存储失败时仍打印 `WARN: optional snapshot mirror: ...`。

### 1.4 元数据外置

- 每个实例的托管 `.duplicacy` 偏好目录放在 `<control_dir>/duplicacy/<instance_id>/`，通过 `-repository <data_dir>` 和 `set -no-save-password` 初始化；密码只注入子进程环境变量，不落盘、不入日志。
- 证据：`scripts/instance_backup.py:104-114,166-190`。

### 1.5 多目标、冷启动、离线租约与只读验证

- `targets[0]` 为主存储，`targets[1:]` 为位一致镜像（`add -copy default -bit-identical` + `copy`）；主目标失败中止，镜像失败按 `require_all` 判定警告或失败；每个存储独立 GFS prune。
- 备份严格离线（不需要热备），必须持有 `deployment.lock` 与 `<data_dir>/.instance-control/lease.lock`；冲突以 `LeaseBusy` 退出码 3 失败。Windows 上持有 `lease.lock` 期间不可重命名包含该锁的 `data_dir` 根目录（`scripts/instance_process.py:5,45-46`）。
- `scripts/verify_backup.py` 为只读验证器：先 `duplicacy info` 检查初始化，再于临时目录 attach 并执行 `duplicacy check`（支持 `--revision`、`--chunks`、`--target`、`--json`），退出码 `0/1/2`。

## 2. 恢复管道现状

### 2.1 没有项目级恢复命令，且 SOP 文档过时

- `scripts/serverctl.py` 当前只暴露 `list`、`run`、`backup` 三个动词。
- **已核实文档错位**：`docs/INSTANCE-SOP.md:648-702` 描述的仍是已退役的 **layout6** 恢复步骤（`provenance/tooling.json`、`tooling_provenance.py`、`verify_backup.py /path/to/snapshot`、`data/` 拷贝、`legacy_backup.py`），仓库中**尚无**适配 Duplicacy 3.x 的恢复 SOP。
- 原生 `duplicacy restore` 默认不覆盖已存在文件、不删除多余文件；手工操作易遗漏 `-overwrite`/`-delete`/`-hash`、遗漏离线租约或污染 `data_dir/.duplicacy/`。

### 2.2 恢复演练记录

- GriefPrevention 演练（`docs/GRIEFPREVENTION-VALIDATION.md:53-57`）使用 Duplicacy 3.2.4 创建 `smoke@1`，经 `check -chunks` 后整快照恢复到空目录，精确复现 417 文件 / 44,174,967 字节过滤集并可正常游玩。

## 3. 多 world 与插件状态耦合现状

### 3.1 单进程原生多存档模型

- 仓库当前采用 Paper 26.2 build 135 Single-World 启动模型（`docs/SINGLE-WORLD-SOP.md:11-164`）：所有顶级原生存档（如本地工作区 `instances/main/world/` 与 `instances/main/trials/`）均为平级一等公民，原计划通过停服后 `start --world <name>` 切换。
- 原生玩家数据、统计、进度、记分板与维度属于各存档目录；`profiles/paper-26-2-b135/runtime.lock.json:4-6` 同时将 `world/datapacks` 纳入运行时校验。

### 3.2 有状态插件的物理跨 world 耦合

- 按 `profiles/paper-26-2-b135/runtime.lock.json`，当前启用的插件为 `CoreProtect`、`Floodgate`、`Geyser-Spigot`、`GrimAC`、`SkinsRestorer`、`ViaBackwards`、`ViaVersion`（`instances/main/plugins/` 中其余如 `Multiverse-Core`、`SlimeWorldManager`、`LuckPerms` 为历史保留数据目录，对应 JAR 已移除）。
- **CoreProtect** 将同一实例下所有世界的方块/交互日志写入单一 SQLite 库 `plugins/CoreProtect/database.db`（本地 30.3 MB，修改时间与 `trials/` 同步），物理上不按 world 拆分。
- **GriefPrevention**（已在 `docs/GRIEFPREVENTION-VALIDATION.md` 演练）将领地平铺于 `plugins/GriefPreventionData/ClaimData/`，且 `PlayerData/<uuid>` 领地额度在实例内跨世界全局共享。
- `docs/SINGLE-WORLD-SOP.md:160-164` 明确确认同一 instance 下插件数据库共享、不提供 per-map 插件数据隔离。

## 4. 关键证据索引

| 主题 | 证据 |
| --- | --- |
| 备份策略 schema 与校验 | `scripts/backup_policy.py`、`.trellis/spec/backend/deployment-backup.md:50-89` |
| 备份执行、过滤与预检缺陷 | `scripts/instance_backup.py:20-32,248-318` |
| 冷启动告警文案 | `scripts/instance_lifecycle.py:98-104` |
| 租约与 Windows 句柄约束 | `scripts/instance_process.py:5,45-105`、`scripts/instance_process_windows.py` |
| 只读验证 | `scripts/verify_backup.py`、`scripts/instance_backup.py:334-380` |
| 过时的 layout6 恢复 SOP | `docs/INSTANCE-SOP.md:648-702` |
| 平级原生存档与插件共享边界 | `docs/SINGLE-WORLD-SOP.md:11-164`、`profiles/paper-26-2-b135/runtime.lock.json` |
| 本地 CoreProtect 跨 world 实证 | `instances/main/plugins/CoreProtect/database.db`、`instances/main/trials/` |
