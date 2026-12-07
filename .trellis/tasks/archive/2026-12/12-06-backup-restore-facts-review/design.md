# Technical Design: Per-World Per-Instance Enforcement, Backup Fixes, and Safe Instance Restore

> Status: Proposed for Design Gate Review (Phase 1).
> Baseline commit: `826903651506d5dc7b0d64b0550ca8f4a4c1cf29`.
> Task path: `.trellis/tasks/12-06-backup-restore-facts-review`.

---

## §1 设计目标与决策溯源

本设计将外部评审结论落地为可执行架构契约。每项设计决策均溯源至 `prd.md`、既有 `.trellis/spec/backend/*.md` 或显式 `[ASSUMPTION]`：

| 决策编号 | 设计决策 | 溯源依据 |
| --- | --- | --- |
| DEC-1 | 彻底移除全部入口的 `--world` CLI 选项，传入 `--world` 以退出码 `2` 拒绝并提示改用 `--instance ID`（`per-world per-instance`）。 | `prd.md` R1 / AC1 |
| DEC-2 | 在 `scripts/instance_context.py` 新增单实例单世界目录不变量校验 `validate_single_world()`，拒绝同一 `data_dir` 内出现除主存档（及其合法同级维度目录 `<save>_nether`、`<save>_the_end`）外的第二个含 `level.dat` 顶级目录；启动预检、离线备份及恢复均执行该校验。 | `prd.md` R2 / AC2；`research/external-review-decision.md` |
| DEC-3 | 保留 `settings/<instance>.json` 的 `resource_packs`（`{"default", "worlds"}`）既有 schema 不变，仅移除 CLI/API 层的外部 `world` 覆盖，统一由 `server.properties` 的 `level-name` 解析。 | `prd.md` R2 & Out of Scope；`.trellis/spec/backend/config-bundle.md:89-101` |
| DEC-4 | 修复备份管道 4 处已核实缺陷：(1) `DEFAULT_FILTERS` + `EXCLUDED_TOP_LEVEL` 排除 `.duplicacy/`；(2) `backup_policy.py` 校验 `e:` 过滤正则合法性，`_validate_source_tree()` 按过滤规则跳过被排除路径；(3) `create_snapshot()` 先 `copy`+镜像 `prune`，最后主存储 `prune`，并引入 `primary_failed` 保证主存储任何阶段失败均 `success == False`；(4) `instance_lifecycle.py` 区分冷启动主存储与镜像失败告警。 | `prd.md` R3 / AC3；`research/backup-restore-pipeline-facts.md:1.3` |
| DEC-5 | 新增 `scripts/instance_restore.py` 并在 `scripts/serverctl.py` 暴露 `restore` 子命令，实现离线整实例恢复（纯 Python 3.11+ 标准库、外置临时 `.duplicacy`、双租约、`verify_storage`、staging `-hash` 还原 + `level.dat` gzip 校验 + 状态级 stash 原子切换）。 | `prd.md` R4 / AC4；`.trellis/spec/backend/instance-lifecycle.md:43-52`；`.trellis/spec/backend/deployment-backup.md:45-46` |
| DEC-6 | `[ASSUMPTION]` 原地恢复时在 `data_dir` 同父目录下创建同盘临时目录 `.restore-staging-<instance_id>-<ts>-<pid>` 与 `.restore-stash-<instance_id>-<ts>-<pid>`，并在持有 `.instance-control/lease.lock` 期间保持 `.instance-control/` 及所有被排除运行时条目原地不动，仅对状态条目做移出 stash / 切入 staging，从而同时满足 Windows NTFS 句柄不可重命名父目录的约束与 `instance_process.py` “永不 unlink 锁文件”不变量。 | `prd.md` R4 / AC4；`scripts/instance_process.py:5,45-46`；`[ASSUMPTION]` 临时目录命名约定 |
| DEC-7 | `[ASSUMPTION]` 当 `plugins/` 目录同时包含被排除的顶层 `plugins/*.jar` 与需恢复的 `plugins/<PluginData>/` 时，状态级 stash/swap 在 `plugins/` 内按直接子项粒度操作：保留顶层 `.jar` 文件原地不动，将其余子项（插件数据目录/非 `.jar` 文件）移入 stash/plugins 并从 staging/plugins 切入。 | `prd.md` R4 / AC4；`scripts/instance_backup.py:29`；`[ASSUMPTION]` `plugins/` 混合目录处理细节 |
| DEC-8 | 更新 `docs/INSTANCE-SOP.md` 替换已退役 layout6 恢复步骤为 Duplicacy 3.x + `serverctl.py restore` 流程；更新 `docs/SINGLE-WORLD-SOP.md` 反映 `--world` 退役与 `per-world per-instance`。 | `prd.md` R5 / AC6 |
| DEC-9 | `.trellis/spec/backend/*.md` 同步与本地 gitignored `instances/main/trials/` 迁移严格安排在 Phase 3（Code Reviewer `PASS` 之后），Phase 2 实现期间只读不改。 | `prd.md` R6, R7 / AC7, AC8；Trellis Phase 3.3 规则 |

---

## §2 Non-Goals

以下事项明确排除在本次设计及实现之外：

1. **不做在线热备**：不引入 RCON、`save-off`/`save-all flush`、SQLite WAL 在线快照或常驻备份守护进程。
2. **不做单实例内 per-world 恢复、语义清单或扩展脚本框架**：不向快照注入版本化语义清单，不提供 per-world 插件数据库拆分工具，不构建插件化恢复扩展机制。
3. **不改动 `settings/<instance>.json` 的 `resource_packs` schema**：不删除 `worlds` 键，不破坏现有合法 settings 文件。
4. **不做多实例间自动同步 `whitelist.json` / `ops.json` / `banned-*.json`**：保持显式运维管理。
5. **不修改锁原语实现**：不改动 `scripts/instance_process.py`、`scripts/instance_process_windows.py`、`scripts/safe_paths.py`、`scripts/install_runtime.py`、`scripts/apply_config.py` 的核心契约。
6. **Phase 2 不修改 `.trellis/spec/`、不触碰本地 `instances/` / `settings/instances.json`、不执行 `git commit` / `git push`**。

---

## §3 模块边界与单一职责

每个涉及模块仅承担一项主要职责：

| 模块路径 | 类型 | 单一主要职责 |
| --- | --- | --- |
| `scripts/backup_policy.py` | 既有 | 纯函数解码与校验 catalog v2 `backup` 策略（含新增 `e:` 过滤正则语法校验；零磁盘/环境变量读取）。 |
| `scripts/instance_context.py` | 既有 | 严格解码 catalog v2 与 instance 上下文，移除 `world`/`explicit_world` 覆盖，并提供 `validate_single_world()` 强制单实例单世界目录不变量。 |
| `scripts/instance_backup.py` | 既有 | Duplicacy 离线快照、镜像复制（先 copy 后主 prune）、只读存储校验，以及对外共享的状态排除判定、revision 查询与 Duplicacy 子进程执行原语。 |
| `scripts/instance_restore.py` | **新增** | 整实例离线安全恢复引擎：解析目标与 revision、执行只读 `--dry-run` 计划、`--to` 纯提取，以及持双租约的 staging 还原、完整性校验与状态级 stash/swap/rollback。 |
| `scripts/instance_lifecycle.py` | 既有 | 无状态启动预检与 JVM 移交：移除 `--world` 传参，准确区分冷启动主备与镜像失败告警。 |
| `scripts/serverctl.py` | 既有 | 顶层 CLI 调度器：移除 `run --world`，新增 `restore` 动词分发，统一映射退出码 `0/1/2/3`。 |
| `scripts/select_resource_pack.py` | 既有 | 按当前实例 `server.properties` `level-name` 解析并投影资源包属性；移除 `--world` CLI 选项。 |
| `scripts/check_scene.py` | 既有 | Scene 侧启动前只读预检；移除 `--world` CLI 选项。 |
| `scripts/start.sh`、`scripts/start.cmd` | 既有 | 跨平台启动包装脚本；移除 `--world` 解析，传入 `--world` 返回退出码 `2`。 |
| `scripts/scenes/frpc.sh`、`scripts/scenes/frpc-shared-tcp.sh` | 既有 | Scene 编排脚本；移除 `--world` 解析与转发，传入 `--world` 返回退出码 `2`。 |
| `docs/INSTANCE-SOP.md`、`docs/SINGLE-WORLD-SOP.md` | 既有 | 运维操作手册：替换过时 layout6 恢复步骤，确立 Duplicacy 3.x + `serverctl.py restore` 与 `per-world per-instance` 规范。 |

---

## §4 依赖方向与禁止规则

### §4.1 允许的依赖方向（无环 DAG）

```text
CLI / Entrypoints
  serverctl.py ──┬──► instance_context.py ──► backup_policy.py, host_settings.py, verify_runtime.py, safe_paths.py
                 ├──► instance_lifecycle.py ──► instance_context.py, instance_process.py, instance_backup.py, select_resource_pack.py, verify_runtime.py
                 ├──► backup_instance.py ────► instance_context.py, instance_guard.py, instance_process.py, instance_backup.py
                 └──► instance_restore.py ───► instance_context.py, instance_process.py, instance_backup.py, backup_policy.py, safe_paths.py, verify_runtime.py

  verify_backup.py ──► instance_backup.py, instance_context.py, verify_runtime.py
  check_scene.py ────► instance_context.py, instance_lifecycle.py, instance_process.py, verify_runtime.py
  select_resource_pack.py ──► host_settings.py, verify_runtime.py (CLI main 延迟依赖 instance_context.py, instance_guard.py, instance_process.py)
```

`instance_backup.py` 可调用 `instance_context.validate_single_world`（或通过不引入环的局部导入调用 `validate_single_world`），同时 `instance_context.py` **不得**顶层导入 `instance_backup.py` 或 `instance_restore.py`。

### §4.2 禁止的反向依赖

1. **`backup_policy.py` 禁止依赖** `instance_backup.py`、`instance_restore.py`、`instance_context.py`、`instance_process.py`（保持 100% 纯解码）。
2. **`instance_backup.py` 禁止依赖** `instance_restore.py`、`serverctl.py`、`instance_lifecycle.py`。
3. **`instance_restore.py` 禁止依赖** `serverctl.py`、`instance_lifecycle.py`、`backup_instance.py`、`apply_config.py`。
4. **`instance_process.py` / `instance_process_windows.py` 禁止依赖**任何业务模块（保持零修改）。
5. **Shell/CMD 包装脚本禁止直接调用 `duplicacy` 或 `java`**，所有校验与执行均经由 Python 入口。

### §4.3 与既有 Spec 的显式边界变更（D7 对齐说明）

以下 4 处是有意变更既有 `.trellis/spec/backend/*.md` 的契约（原因已全部溯源至 `prd.md` R1–R4），并将在 Phase 3.3 同步回对应 spec 文件：

1. **新增 `serverctl.py restore` 动词**：变更 `.trellis/spec/backend/deployment-backup.md:20` 与 `.trellis/spec/backend/instance-lifecycle.md:14-26` 中“仅暴露 `list/run/backup`”的限制。原因：外部评审确认无项目恢复命令导致手工操作漏租约、漏 `-hash`/`-delete` 并污染 `data_dir/.duplicacy/`（`prd.md` R4）。
2. **退役 `--world` CLI 选项并强制单实例单世界**：变更 `.trellis/spec/backend/single-world-start.md` 与 `.trellis/spec/backend/instance-lifecycle.md` 的 `--world NAME` 签名。原因：CoreProtect / GriefPrevention 物理上跨 world 共享 `plugins/` 状态，架构改为 `per-world per-instance`（`prd.md` R1, R2）。
3. **`DEFAULT_FILTERS` 新增 `e:^\.duplicacy/` 且 `_validate_source_tree` 尊重 `policy.exclude`**：扩展 `.trellis/spec/backend/deployment-backup.md:95-101`。原因：修复已核实缺陷（`prd.md` R3）。
4. **`create_snapshot()` 调整为先镜像 `copy`+`prune` 后主存储 `prune`**：调整 `.trellis/spec/backend/deployment-backup.md:112-119` 顺序。原因：避免主存储 prune 异常阻断新 revision 同步至镜像（`prd.md` R3）。

---

## §5 单实例单世界强制契约（Retire `--world` + On-Disk Invariant）

### §5.1 CLI 与 API 退役

1. **`scripts/serverctl.py`**：
   - `run` 子命令移除 `--world` 参数；若命令行出现 `--world`（或 `--world=...`），以退出码 `2` 报错并输出包含 `--world is retired` 与 `per-world per-instance` / `--instance` 的明确迁移提示。
   - `run` 仅转发 `run_instance(deployment, instance)`。
2. **`scripts/start.sh` & `scripts/start.cmd`**：
   - 移除 `--world` 参数支持；传入 `--world` 时打印明确错误提示（指向 `--instance ID`）并以退出码 `2` 退出。
3. **`scripts/check_scene.py`、`scripts/select_resource_pack.py`、`scripts/scenes/frpc.sh`、`scripts/scenes/frpc-shared-tcp.sh`**：
   - 移除 `--world` 选项与转发逻辑；传入 `--world` 均以退出码 `2` 拒绝。
4. **`scripts/instance_context.py` & `scripts/instance_lifecycle.py`**：
   - `InstanceContext` 移除 `explicit_world` 字段；`world` 字段保留（表示从 `server.properties` 解析出的唯一主存档名，`for_start=False` 时可为 `None`）。
   - `DeploymentContext.select(self, instance=None, for_start=True)` 与 `resolve_context(repository, instance=None, catalog_path=None, for_start=True)` 移除 `world` 覆写参数。
   - `instance_lifecycle.preflight(context)` 构造 Paper `argv` 时不再附加 `--world <name>`（Paper 原生读取 `server.properties` 的 `level-name`）。
   - `select_resource_pack.select(root, check=False, *, server_dir=None, settings_path=None, output_path=None)` 移除 `world` 覆写参数，始终依据 `server.properties` 的 `level-name`（默认 `"world"`）查询 `resource_packs`（先查 `worlds[level_name]`，否则回退 `default`）。

### §5.2 磁盘单世界不变量 `validate_single_world(data_dir, selected_world=None)`

定义于 `scripts/instance_context.py`：

1. 扫描 `data_dir` 的直接子目录（使用 `checked_path` 与 `lstat`，不跟随软链），跳过以下非存档保留/排除顶层目录（大小写不敏感匹配）：
   - `.instance-control`、`.tmp`、`.duplicacy`、`.paper`、`logs`、`crash-reports`、`cache`、`libraries`、`versions`、`config`、`plugins`、`packs`。
2. 收集其余直接子目录中存在 `level.dat`（通过 `lstat` 判定，不跟随软链）的目录名集合 `saves`。
3. 确定当前唯一主存档名 `primary`：
   - 若调用方传入了 `selected_world`（如 `for_start=True` 或原地恢复后 staging 校验），则 `primary = selected_world`。
   - 否则若 `data_dir / "server.properties"` 存在且为普通文件，从 `read_properties()` 读取 `level-name`（默认 `"world"`）作为 `primary`。
   - 否则若 `len(saves) == 1`，唯一元素即 `primary`；若 `len(saves) > 1`，直接触发拒绝。
4. 计算合法的同级维度伴随目录集合：`companions = {f"{primary}_nether".casefold(), f"{primary}_the_end".casefold()}`。
5. 计算冲突存档列表：`extra = [name for name in sorted(saves) if name.casefold() != primary.casefold() and name.casefold() not in companions]`。
6. 若 `extra` 非空，抛出 `VerificationError`：
   `f"multiple native saves detected under {data_dir} ({', '.join(extra)} alongside {primary}); split each world into its own catalog v2 instance (per-world per-instance)"`。
7. 调用点：
   - `DeploymentContext.select(..., for_start=True)` 在 `_save_marker` 之后调用 `validate_single_world(context.data_dir, selected)`。
   - `instance_backup.create_snapshot()` 在调用 Duplicacy 之前调用 `validate_single_world(context.data_dir)`（若失败记录为 `SnapshotFailure` 且不调用 Duplicacy）。
   - `instance_restore.restore_snapshot()` 在 staging 完整性校验阶段调用 `validate_single_world(staging_dir, primary_world)`。

---

## §6 备份管道缺陷修复契约

### §6.1 `.duplicacy/` 排除（`scripts/instance_backup.py`）

- `DEFAULT_FILTERS` 追加 `"e:^\\.duplicacy/"`。
- `EXCLUDED_TOP_LEVEL` 追加 `".duplicacy"`。

### §6.2 `policy.exclude` 语法校验与安全预检联动

1. **`scripts/backup_policy.py`**：
   - 在 `decode_backup_policy()` 校验 `exclude` 数组时，对以 `e:` 或 `i:` 开头的正则过滤行调用 `re.compile(line[2:])`，若抛出 `re.error` 则拒绝并抛出 `VerificationError(f"backup.exclude contains invalid regex {line!r}: {error}")`。
2. **`scripts/instance_backup.py`**：
   - 新增纯辅助函数 `_compile_exclude_matchers(filters)` 与 `_is_excluded_relative(rel_posix, is_dir, matchers)`：
     - 支持 `e:<regex>`（对 `rel_posix` 以及目录形式 `rel_posix + "/"` 做 `re.search`）与 `-<glob>`（对 `rel_posix`、`rel_posix + "/"` 与路径段按 `fnmatch` / 前缀匹配）。
   - `_validate_source_tree(data_dir, policy_exclude=())` 使用 `(*DEFAULT_FILTERS, *policy_exclude)` 构造匹配器：
     - 若某目录被排除，将其从 `subdirectories` 原地剪枝，不进入检查；
     - 若某文件被排除，跳过检查；
     - 其余未排除目录/文件维持既有的 `checked_path`、`S_ISDIR`/`S_ISREG` 与 `st_nlink == 1` 检查。
   - `create_snapshot()` 调用 `_validate_source_tree(context.data_dir, context.backup_policy.exclude)`。

### §6.3 先镜像 `copy` 后主存储 `prune` 与 `SnapshotResult` 主失败标记

1. `SnapshotResult` 新增字段 `primary_failed: bool = False`：
   - `success` 属性更新为：
     ```python
     if self.skipped:
         return True
     if self.primary_failed:
         return False
     return bool(self.paths) and (not self.require_all or not self.failures)
     ```
2. `create_snapshot()` 执行顺序调整为：
   - 阶段 1（主备份）：在 `default` 执行 `duplicacy backup` 并解析 `revision`。失败 → 立即返回 `SnapshotResult((), (SnapshotFailure(primary, ...),), require_all, primary_failed=True)`，不执行镜像与 prune。
   - 阶段 2（镜像复制与镜像 prune）：记录 `paths.append(f"{primary}#{id}@r{revision}")` 后，遍历 `backup_bases[1:]`，依次 `_ensure_mirror_storage` → `duplicacy copy -from default -to mirror_<i> -id <id>` → `_prune("mirror_<i>")`。单个镜像失败记入 `failures`；若 `require_all=True` 则中止剩余镜像循环。
   - 阶段 3（主存储 prune）：执行 `_prune("default")`。若失败，向 `failures` 追加 `SnapshotFailure(primary, str(error))` 并置 `primary_failed = True`（此时已复制成功的镜像仍保留在 `paths` 中，但整体 `result.success == False`）。
   - 前置校验/初始化失败同样设置 `primary_failed=True`。

### §6.4 冷启动告警文案分离（`scripts/instance_lifecycle.py`）

- 在 `run_instance()` 的冷启动备份块中：
  - 若 `result.primary_failed` 为 `True`（或 `not result.success and not result.paths`），对主存储错误输出 `WARN: pre-start primary backup failed: {failure.message}; starting the server anyway.`；
  - 对非主存储（镜像）错误输出 `WARN: optional snapshot mirror: {failure.message}`；
  - 维持原有“冷启动备份失败只告警不阻断 JVM 启动”的退化语义。

### §6.5 供 `instance_restore.py` 复用的公共原语（`scripts/instance_backup.py`）

为保证无环单向依赖且不触碰私有 `_` 符号（同时兼容现有测试对 `backup._run` 的 patch），`scripts/instance_backup.py` 公开以下轻量原语：
- `is_excluded_runtime_top_level(name: str) -> bool`：判定顶层名称是否属于 `EXCLUDED_TOP_LEVEL` 或 `EXCLUDED_TOP_FILES`。
- `run_duplicacy(binary, arguments, *, cwd, environment) -> str`：直接委托 `_run(...)`。
- `verify_environment(password_env) -> dict`：直接委托 `_verify_environment(...)`。
- `list_storage_revisions(storage, instance_id, *, binary=None, password_env=None) -> list[int]`：先通过 `duplicacy info` 确认已初始化，再于 `tempfile.TemporaryDirectory()` attach 并运行 `duplicacy list -id <instance_id>`，返回升序 revision 整数列表。

---

## §7 整实例离线安全恢复契约（`scripts/instance_restore.py` + `serverctl.py restore`）

### §7.1 CLI 签名与退出码

```text
python -B scripts/serverctl.py restore INSTANCE [--revision N] [--target INDEX] [--to DIR] [--dry-run] [--chunks] [--json]
```

| 退出码 | 含义 |
| --- | --- |
| `0` | 恢复成功（或 `--dry-run` / `--to` 成功） |
| `1` | 存储验证失败、无可用 revision、Duplicacy 还原失败、staging 完整性/单世界校验失败或状态切换失败 |
| `2` | 参数错误、未知 instance、非法 catalog、`--target` 越界、`--revision < 1`、非法或重叠的 `--to` 路径、退休环境变量存在 |
| `3` | `LeaseBusy`（原地恢复时部署锁或实例根租约被占用） |

- `serverctl.py` 保持 JSON 输出规范（`restore` 始终输出结构化 JSON，传 `--json` 兼容且不改变有效载荷结构，错误仍输出至 `stderr`）。

### §7.2 核心入口与数据结构（`scripts/instance_restore.py`）

- `RestorePlan`（frozen dataclass）：`instance_id`, `storage`, `target_index`, `revision`, `mode` (`"dry_run" | "extract" | "in_place"`), `destination`, `chunks_verified`, `stash_dir`（规划时可为 `None`）。
- `RestoreResult`（frozen dataclass）：`code`, `instance_id`, `storage`, `target_index`, `revision`, `mode`, `destination`, `stash_path`, `chunks_verified`, `level_name`, `restored_entries`, `preserved_runtime_entries`。
- `dispatch_restore(context, *, revision=None, target_index=0, to_dir=None, dry_run=False, chunks=False) -> dict`：主调度入口。

### §7.3 前置校验与目标/Revision 解析

1. 调用 `reject_backup_environment()`。
2. 校验 `target_index`：`0 <= target_index < len(context.backup_bases)`，否则抛 `VerificationError`（退出码 `2`）。
3. 校验 `revision`：若不为 `None`，必须为正整数（`type(revision) is int and revision >= 1`），否则抛 `VerificationError`（退出码 `2`）。
4. 若指定 `to_dir`：
   - 经 `checked_path(to_dir, directory=False)` 拒绝软链/联结点；
   - 若已存在且不是目录，或为非空目录，抛 `VerificationError`（退出码 `2`）；
   - 拒绝与 `context.data_dir`、`context.protected_paths`、`context.control_dir` 或任意本地 `context.backup_bases` 重叠（退出码 `2`）。
5. 解析可用存储与 revision：
   - 调用 `list_storage_revisions(storage, context.instance_id, binary=..., password_env=...)`；
   - 若无 revision，抛恢复失败（退出码 `1`）；
   - 未指定 `revision` 时取 `max(revisions)`；指定 `revision` 时若不在 `revisions` 中则失败（退出码 `1`）。
6. 调用 `verify_storage(storage, context.instance_id, binary=..., revision=resolved_revision, chunks=chunks, password_env=...)` 进行只读完整性验证（失败返回退出码 `1`）。

### §7.4 模式分流

1. **`--dry-run` 模式**：
   - 不获取任何 OS 租约，不创建 staging/stash，不修改 `data_dir`、`control_dir` 或 `to_dir`。
   - 返回计划 JSON（含 `mode="dry_run"`、`storage`、`target_index`、`revision`、`destination`、`chunks_verified`、`planned_preserved_runtime`）。
2. **`--to DIR` 纯提取模式**：
   - 不获取实例 `Lease`，不触碰 `context.data_dir`。
   - 使用 `tempfile.TemporaryDirectory(prefix="asp-duplicacy-restore-pref-")` 作为外置 `.duplicacy` 偏好目录（`-repository <staging>`），先还原至 `<to_dir>` 的同父临时 staging 目录，再执行 §7.5 校验，校验通过后原子移动/放置到 `<to_dir>`；全程保证 `<to_dir>` 内零 `.duplicacy` 文件。
3. **默认原地恢复模式（`mode="in_place"`）**：
   - 必须先按既有锁序持有 `Lease(deployment_lease_path(context.control_dir))` 与 `Lease(root_lease_path(context.data_dir))`；冲突抛出 `LeaseBusy`（退出码 `3`）。
   - 持锁后重载 catalog 并执行 `validate_policy_binding`（与 `backup_instance.py` 一致），重新解析 `storage` 与 `verify_storage`。
   - 在 `context.data_dir.parent` 下创建同盘 staging 目录 `.restore-staging-<instance_id>-<utc_ts>-<pid>`，以独立 `tempfile.TemporaryDirectory()` 作为外置 `.duplicacy` 工作区，执行：
     - `duplicacy init [-e] -repository <staging> <instance_id> <storage>`
     - `duplicacy set -no-save-password`
     - `duplicacy restore -r <revision> -hash -overwrite -delete`
   - 执行 §7.5 staging 完整性校验。
   - 校验通过后执行 §7.6 状态级 stash 与切换。
   - 无论成功或失败，`finally` 中清理临时 staging 目录（若仍存在）与临时 `.duplicacy` 偏好目录；**成功后的 stash 目录保留不删**，并在返回结果中给出 `stash_path`。

### §7.5 Staging 完整性校验

在切换进入目标目录前，对 `<staging>` 执行 4 项只读检查（任一项失败即中止且不触碰 `data_dir`，退出码 `1`）：

1. **零 `.duplicacy` 校验**：确认 `<staging>/.duplicacy` 不存在（防止历史脏快照把旧 `.duplicacy` 反向带入 `data_dir`；若历史快照中存在 `.duplicacy`，在 staging 校验前直接拒绝或明确剔除——**设计选择：`[ASSUMPTION]` 原地恢复若在 staging 发现 `.duplicacy` 或 `.instance-control`，直接剔除该排除目录不予切入 `data_dir`，确保不污染运行目录**）。
2. **文件安全校验**：遍历 `<staging>` 确认无软链、联结点、硬链（`st_nlink == 1`）或特殊文件。
3. **主存档 `level.dat` 可读性校验**：
   - 读取 `<staging>/server.properties` 的 `level-name`（若无 `server.properties` 默认 `"world"`）；
   - 若 `<staging>/<level_name>/level.dat` 存在，用标准库 `gzip.open()` 读取全部字节验证其为非空有效 gzip 流；若 `<staging>/<level_name>/` 存在但缺少 `level.dat`，或 `level.dat` 损坏/空文件，则拒绝恢复（退出码 `1`）。
4. **单世界不变量校验**：调用 `instance_context.validate_single_world(staging, level_name)`，防止历史多世界快照把违背 `per-world per-instance` 的第二世界静默恢复回实例。

### §7.6 Windows/Linux 兼容的状态级 Stash 与切换协议

由于 Windows NTFS 在进程持有 `<data_dir>/.instance-control/lease.lock` 时禁止重命名 `<data_dir>`，且快照排除运行时二进制，原地切换遵循以下精确协议：

1. 定义需原地保留（永不移入 stash、永不覆盖）的条目：
   - 顶层目录：`.instance-control`、`.tmp`、`.duplicacy`、`logs`、`crash-reports`、`cache`、`libraries`、`versions`。
   - 顶层文件：`paper-server.jar`。
   - `plugins/` 下的顶层 `.jar` 文件（`entry.is_file() and entry.name.endswith(".jar")`）。
2. 在 `context.data_dir.parent` 创建同盘 stash 目录 `.restore-stash-<instance_id>-<utc_ts>-<pid>`。
3. **阶段 A（Stash 现网状态）**：
   - 遍历 `data_dir` 的直接子项：
     - 属于保留顶层目录/文件 → 跳过（记入 `preserved_runtime_entries`）。
     - `plugins` 目录 → 若存在，在 `stash / "plugins"` 下移入 `data_dir / "plugins"` 中所有非顶层 `.jar` 子项（即插件数据目录与其他非 jar 文件），保留所有 `plugins/*.jar` 在原地。
     - 其余所有子项（如 `world/`、`config/`、`server.properties`、`ops.json` 等）→ 同盘 `os.replace` 移入 `stash / name`。
4. **阶段 B（切入 Staging 状态）**：
   - 遍历 `staging` 的直接子项：
     - 若属于保留顶层目录/文件 → 跳过（不覆盖现网锁与运行时）。
     - `plugins` 目录 → 确保 `data_dir / "plugins"` 存在，将其下所有非顶层 `.jar` 子项同盘 `os.replace` 移入 `data_dir / "plugins" / child.name`。
     - 其余所有子项 → 同盘 `os.replace` 移入 `data_dir / name`。
5. **失败回滚**：
   - 若阶段 A 或阶段 B 任意一次移动抛 `OSError`，尽力逆向将已切入 `data_dir` 的 staging 条目移回 `staging`，再将已移入 `stash` 的原状态条目移回 `data_dir`，随后抛出恢复失败（退出码 `1`），并在错误信息中明确给出 `stash` 路径。

---

## §8 文档更新与 Phase 3 边界

### §8.1 Phase 2 文档更新（`docs/`）

1. **`docs/INSTANCE-SOP.md`**：
   - 替换原第 648–727 行已退役的 layout6 恢复步骤（`provenance/tooling.json`、`tooling_provenance.py`、`legacy_backup.py`、`verify_backup.py /path/to/snapshot` 等）为当前 Duplicacy 3.x 恢复 SOP：
     - `verify_backup.py --instance <id> [--target N] [--revision R] [--chunks] --json`
     - `serverctl.py restore <id> --dry-run`
     - `serverctl.py restore <id> --to <empty_dir> --chunks`
     - `serverctl.py restore <id> [--revision R] [--target N] [--chunks]`（说明双租约、stash 保留与恢复后 `verify_runtime.py` + `apply_config.py --check` + `serverctl.py run <id> --check` 验证步骤）。
   - 明确记录 `per-world per-instance` 原则：每个平级世界为独立 catalog v2 instance，避免 CoreProtect / GriefPrevention 跨世界耦合。
2. **`docs/SINGLE-WORLD-SOP.md`**：
   - 移除 `--world NAME` 启动切换说明与示例，更新为通过 `scripts/start.sh --instance <id>` / `scripts/start.cmd --instance <id>` / `serverctl.py run <id>` 切换独立实例；说明单实例内多 `level.dat` 存档将被代码层拒绝。

### §8.2 Phase 3 后置步骤（不在 Phase 2 diff 范围内）

1. **Phase 3.3 Spec 同步**：`Reviewer` 输出 `PASS` 后，更新 `.trellis/spec/backend/{deployment-backup,instance-lifecycle,single-world-start,config-bundle}.md`。
2. **Phase 3 本地 `instances/main/trials` 迁移**：
   - 清理 `instances/main/.duplicacy`（手工残留）；
   - 在代码生效前或以显式方式完成对 `main` 迁移前完整保护备份；
   - 将 `instances/main/trials/` 迁移为 `instances/trials/trials/`（或 `instances/trials/world/`，配合 `server.properties` `level-name`），在 `settings/instances.json` 注册 `trials` 实例并创建 `settings/trials.json`；
   - 对 `trials` 执行 `install_runtime.py`、`apply_config.py --instance trials`；
   - 对 `main` 与 `trials` 各自执行 `serverctl.py run <id> --check`、`serverctl.py backup <id>`、`verify_backup.py --instance <id> --chunks` 及 `serverctl.py restore <id> --to <staging> --chunks` 验收。

---

## §9 验收矩阵与机械证伪映射

| AC | 对应设计章节 | 机械证伪与验证落点 |
| --- | --- | --- |
| AC1 | `design.md §5.1` | `tests/test_instance_entrypoints.py`、`tests/test_single_world_scenes.py`、`tests/test_removed_admission.py`、`tests/test_resource_pack_selection.py` 断言所有入口传入 `--world` 返回退出码 `2` 且 `--instance` 正常通过。 |
| AC2 | `design.md §5.2` | `tests/test_instance_context.py`、`tests/test_instance_backup.py`、`tests/test_instance_restore.py` 构造双 `level.dat` 顶级目录，断言 `select(for_start=True)`、`create_snapshot`、`restore_snapshot` 均抛 `VerificationError` / 失败；构造 `<save>_nether` + `<save>_the_end` 断言通过。 |
| AC3 | `design.md §6.1–§6.4` | `tests/test_deployment_backup_policy.py`（非法 `e:` 正则拒绝）、`tests/test_instance_backup.py`（`.duplicacy/` 排除、`policy.exclude` 含软链目录不被预检拦截、先 `copy` 后主 `prune` 及主 `prune` 失败时 `success == False` 且镜像已收到 revision）、`tests/test_instance_lifecycle.py`（冷启动主备失败打印 `pre-start primary backup failed` 而非 `optional snapshot mirror`）。 |
| AC4 | `design.md §7.1–§7.6` | 新增 `tests/test_instance_restore.py`：覆盖 `--dry-run` 只读无锁、`--to` 提取与重叠路径拒绝、`LeaseBusy` 退出码 `3`、损坏 `level.dat` 与双世界快照拒绝、原地 stash 保留与运行时 JAR/`.instance-control/lease.lock` 原地不动、中途切换失败回滚 stash，以及真实 `duplicacy` 端到端 backup → verify → restore → 字节一致校验（Windows 可运行）。 |
| AC5 | `design.md §3–§7` | Windows 运行 `ruff check scripts tests` 退出码 `0`，运行 `.\.venv\Scripts\python.exe -m unittest discover -s tests` 全部 `OK`。 |
| AC6 | `design.md §8.1` | 核查 `docs/INSTANCE-SOP.md` 恢复章节无已退役 layout6 命令且含 `serverctl.py restore` 流程；核查 `docs/SINGLE-WORLD-SOP.md` 无 `--world` 活跃用法并写明 `per-world per-instance`。 |
| AC7 | `design.md §4.3, §8.2` | Phase 3.3 核查 `.trellis/spec/backend/{deployment-backup,instance-lifecycle,single-world-start,config-bundle}.md` 与代码实现逐条一致。 |
| AC8 | `design.md §8.2` | Phase 3 实测输出：`main` 与 `trials` 各自的 `serverctl.py run <id> --check`、`serverctl.py backup <id>`、`verify_backup.py --instance <id> --chunks`、`serverctl.py restore <id> --to <staging> --chunks` 全部退出码 `0`。 |

---

## §10 范围控制与兼容边界

- 改动仅限 §3 列出的 `scripts/`、`docs/` 与对应 `tests/` 文件；不重构 `apply_config.py`、`install_runtime.py`、`instance_process.py`、`instance_process_windows.py`、`safe_paths.py`、`resource_pack_assets.py`。
- 保持 Python 3.11+ 零第三方依赖约束。
- 现有 `tests/` 中因 `--world` 退役受影响的 6 个测试文件（`test_frpc_scene_manifest.py`、`test_instance_context.py`、`test_instance_entrypoints.py`、`test_removed_admission.py`、`test_resource_pack_selection.py`、`test_single_world_scenes.py`）须更新为断言 `--world` 被拒绝、同时保留对 `--instance` 与 `resource_packs` 默认/按 `level-name` 解析的完整覆盖，不得删除或放宽与本变更无关的既有断言。
