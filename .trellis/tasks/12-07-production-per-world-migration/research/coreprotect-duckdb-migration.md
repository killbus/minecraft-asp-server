# Research: CoreProtect CE 25.0 SQLite -> DuckDB 迁移实践

- Query: CoreProtect 25.0 是否提供 SQLite 到 DuckDB 的官方迁移路径；升级后配置如何变化；历史数据、运维要求、已知 bug 与推荐方案。
- Scope: mixed（官方文档 + GitHub issues/commits + 本地 JAR 检查 + 生产只读事实）
- Date: 2026-12-10
- 生产基线: `root@minecraft-server.lan:/root/srv/minecraft-asp-server`，Paper 26.2 build 135，CoreProtect CE 24.1，SQLite，`instances/main` 与 `instances/trials` 各约 38M `database.db`，当前停机。

## TL;DR

1. **官方有迁移命令**：`/co migrate-db duckdb`（控制台专用），会复制全部逻辑历史、保留 row ID、默认抽样校验约 1%，成功后自动把 `config.yml` 的 `database-type` 改为 `duckdb`。
2. **但迁移只在 Patreon 构建中可用**。官方 v25.0 迁移文档明确写了 “available only in Patreon builds”；本地检查 Modrinth 的 `CoreProtect-CE-25.0.jar` 也确认没有 `DatabaseMigration` 类。没有有效 donation key 时命令提示 donation key required；即使有 key，CE JAR 反射加载该类也会失败并落到 “command not found”。**只升级到 CE 25.0 不能完成 SQLite -> DuckDB 迁移。**
3. **已有 SQLite 升级到 25.0 不会自动切 DuckDB**。若 `database-type` 不存在，25.0 会根据旧的 `use-mysql: false` 推导并写入 `database-type: sqlite`，继续使用原 `database.db`。这是零迁移、零数据风险路径。
4. **只把 `database-type` 改成 `duckdb` 不会复制数据**；CoreProtect 会打开一个新的空 DuckDB 数据集，旧 SQLite 历史仍在文件里，但通过 CoreProtect 查不到，除非切回 SQLite。
5. **对本生产（每个实例 38M）推荐 A：先保留 SQLite 上 25.0/26.3**。DuckDB 不是 26.3 的前置条件；38M 规模下迁移收益很小，而 Patreon 构建、迁移窗口、DuckDB 临时目录/单写者约束都是额外成本。只有明确需要列式压缩、减少 SQLite purge 全文件重建、或为未来大库做准备时，才走 B。
6. **25.0 的 DuckDB 文件路径是固定的** `plugins/CoreProtect/database.duckdb`。当前 master 文档里的 `duckdb-file` 是 25.0 之后才加入的选项；v25.0 标签文档和 CE 25.0 JAR 都没有这个键。临时目录 `.tmp` 与数据库文件同目录，默认上限 10GB；生产根盘只剩 2.7G，若启用 DuckDB 应把 `duckdb-max-temp-directory-size` 降到 1-2GB 并监控。

## 1. 官方迁移工具是否存在

### 结论

存在，命令是：

```text
/co migrate-db <sqlite|mysql|duckdb|clickhouse> [--full-validation]
```

但它是 **Patreon 构建专属**，不是 CE 功能。

### 官方命令语义

来源：CoreProtect v25.0 标签下的 `docs/database-migration.md` 与 `docs/commands.md`。

- 只能从服务器控制台执行，不能由普通玩家执行。
- 目标 backend 必须与当前 active backend 不同。
- 当前 active backend 始终是 source；命令参数选择 destination。
- 迁移期间会暂停数据库持久化，等待现有数据库工作结束，然后按 bounded batch 复制。
- 复制完成后做校验：所有表的 row count、min/max row ID、allocator high-water mark；默认比较大历史表约 1% 的随机连续区间，小表（<=100,000 行）和 `*_map`、`user`、`world`、`version` 全量比较。
- `--full-validation` 比较每一行；任何不一致都会阻止 activation。
- 成功后原子更新 `config.yml` 的 `database-type`，运行中的服务器立即把队列和新事件写入目标。
- source 历史行不会被删除或替换；迁移可能更新 database-lock heartbeat 和 allocator 状态。
- 失败不会自动 resume；失败目标可能留下 partial rows/schema，必须清理目标后再重试。DuckDB 目标要停机删除失败的 `database.duckdb`。

### 前置条件

来源同上，v25.0 文档 “Before You Start”：

1. 停服，正常备份 source database 和 `config.yml`。
2. 保持 `database-type` 指向 source，保持 `database-lock: true`。
3. 在停服状态配置目标；启动时仍选择 source。
4. 目标 namespace 不能含 CoreProtect 数据；DuckDB 目标必须是**新的** `database.duckdb` 文件。
5. 确认目标有足够空间和建表/写入权限。
6. 在安静维护窗口执行，不要同时 purge、rollback、reload 或其他数据库操作。

对 SQLite -> DuckDB，实际就是：

- source 继续 `database-type: sqlite`（或旧配置 `use-mysql: false`）。
- 确保 `plugins/CoreProtect/database.duckdb` 不存在。
- 启动后从控制台执行 `co migrate-db duckdb`。

### 为什么 CE 25.0 不能迁移

本地检查 Modrinth 的 `CoreProtect-CE-25.0.jar`（SHA-256 `830ae2ed497dd9859444bc7ac675b1c23f064bfdb5edeae19a5d319279c06fed`）：

```text
# 没有 DatabaseMigration 类
jar tf CoreProtect-CE-25.0.jar | grep -i DatabaseMigration
# -> 无输出

# CommandHandler 的字节码显示：
# "migrate-db" -> VersionUtils.validDonationKey()
#             -> Extensions.runDatabaseMigration(...)
# Extensions 通过反射加载：
#   net.coreprotect.utility.extensions.DatabaseMigration
```

CE JAR 中没有 `net/coreprotect/utility/extensions/DatabaseMigration.class`。没有有效 donation key 时命令先提示 donation key required；即使 donation key 有效，反射也会失败，最终落到 `COMMAND_NOT_FOUND`。官方 v25.0 文档也明确：

> Database migration is available only in Patreon builds for Patron supporters.

**结论：要使用官方迁移，必须取得 CoreProtect 25.0 的 Patreon 构建；CE 25.0 只能运行 DuckDB（如果已有 DuckDB 数据），不能执行迁移。**

### 时间与空间

官方没有给出固定公式，只说大库可能耗时数小时，并消耗大量 CPU、内存、磁盘和网络带宽；copy、verification、activation、config update 是分开的阶段，进度条 ETA 不包含最后两个阶段。

公开 issue 中的量级：

- #974：SQLite 约 10 亿 block 行，verification 约 430k records/s，ETA 约 40 分钟；copy 阶段类似量级。
- #986：约 66 亿行，copy ETA 约 5.7 小时。
- #974 评论：953GB MariaDB -> 156.1GB DuckDB，ZFS 压缩后 58.7GB（单例，不可当保证）。

对本生产每个实例约 38M 的 `database.db`：

- copy + 默认校验预计远小于上述案例，通常秒级到几分钟；**不要把它当成 SLA**，以实际日志为准。
- 因为库很小，建议直接加 `--full-validation`，用全量校验换掉 1% 抽样风险。
- 空间上至少预留 source 大小的 2-3 倍再加 DuckDB `.tmp`；38M 库在 2.7G 可用空间下足够，但仍应监控 `df -h /`。

## 2. 25.0 在已有 SQLite 配置下的行为与键名变化

### 升级不会自动切 DuckDB

官方 v25.0 `docs/config.md`：

> New installations use embedded DuckDB by default. Upgrading an existing SQLite or MySQL installation does not switch it to DuckDB: if `database-type` is absent, CoreProtect derives it from the existing legacy `use-mysql` setting and automatically writes the matching `sqlite` or `mysql` value. No manual change is required. Once present, `database-type` takes precedence over `use-mysql`.

生产当前配置是：

```yaml
use-mysql: false
table-prefix: co_
```

没有 `database-type`。因此 25.0 首次启动会：

1. 根据 `use-mysql: false` 推导 `sqlite`。
2. 把 `database-type: sqlite` 写回 `config.yml`。
3. 继续打开原来的 `plugins/CoreProtect/database.db`。

这条路径不需要 Patreon，也不需要迁移。

### 键名对照

| 键 | 24.1 生产现状 | 25.0 语义 |
| --- | --- | --- |
| `use-mysql` | `false` | 旧版兼容键；25.0 在 `database-type` 缺失时用它推导，并继续维护 |
| `database-type` | 不存在 | `sqlite` / `mysql` / `duckdb` / `clickhouse`；存在时优先于 `use-mysql` |
| `database-lock` | 不存在（默认 true） | 迁移/共享外部库时必须保持 true |
| `table-prefix` | `co_` | SQLite/DuckDB 固定 `co_`；MySQL/ClickHouse 共享该前缀 |
| `duckdb-memory-limit` | 无 | 默认 `512MB`；只限制 buffer manager，native 总内存可能更高 |
| `duckdb-threads` | 无 | 默认 `3` |
| `duckdb-max-temp-directory-size` | 无 | 默认 `10GB`；是上限，不预分配；超过 memory + spill 的查询会失败 |
| `duckdb-consumer-delay` | 无 | 默认 `2.5` 秒；空闲日志频率 |
| `sqlite-database` | 无 | 25.0 release note 提到可选择 SQLite 文件名；JAR 中存在该键，但 v25.0 config 文档未展开 |

### 25.0 的 DuckDB 路径限制

v25.0 标签的 `docs/config.md` 只写了：

```yaml
database-type: duckdb
duckdb-memory-limit: 512MB
duckdb-threads: 3
duckdb-max-temp-directory-size: 10GB
```

并明确：

> DuckDB stores its data in `plugins/CoreProtect/database.duckdb`.

当前 `master` 文档新增了 `duckdb-file`（可指向插件目录外），但：

- v25.0 标签文档没有该键。
- CE 25.0 JAR 的 `Config`/`ConfigHandler` 字符串中没有 `duckdb-file`。
- 25.0 的 `ConfigHandler` 直接使用 `database.duckdb` 文件名。

**因此不要把 master 文档的 `duckdb-file` 当作 25.0 可用功能。** 在 25.0 上，DuckDB 文件和 `.tmp` 都在 `plugins/CoreProtect/` 下，也就是根盘。若未来升级到包含该键的 25.x，再把库迁到 `/mnt/HD2` 更合适。

### DuckDB 驱动

CE 25.0 的 `plugin.yml` 声明：

```yaml
libraries:
  - org.duckdb:duckdb_jdbc:1.4.5.0
```

也就是说 25.0 使用的是 DuckDB JDBC 1.4.5.0，不是 2.0。Paper 首次加载时会从 Maven Central 下载该 library；生产机 2026-12-10 实测 `https://repo1.maven.org/maven2/org/duckdb/duckdb_jdbc/1.4.5.0/duckdb_jdbc-1.4.5.0.jar` 返回 HTTP 200。若生产禁止出站访问，需要预先填充 Paper 的 library 缓存，否则即使继续用 SQLite，插件加载也可能受影响。

## 3. 切换存储后旧历史是否可查

### 走官方迁移

可以。官方文档明确：

- 迁移复制所有 logical CoreProtect history 和 reference data，包括 rollback state、entity tracking。
- 保留 copied row IDs。
- MySQL/DuckDB/ClickHouse 目标保留 allocator high-water marks。
- 校验通过后才 activation；source 历史不被删除。

因此迁移成功后，`/co lookup`、`/co inspect`、rollback 等对旧历史的查询应继续可用；需要实际做一次 representative lookup 和一次新事件写入验证。

### 只改 `database-type`，不迁移

不可以。官方文档：

> Changing `database-type` selects a separate dataset; it does not copy existing data.

结果：

- CoreProtect 打开一个新的空 DuckDB 库。
- 旧 `database.db` 仍在磁盘上，但当前 backend 不读它。
- 只有把 `database-type` 切回 `sqlite` 并重启，旧历史才重新可见。

这也是为什么“先改配置看看”是危险操作：看起来像数据丢了，实际是切到了另一个空数据集。

### 社区实证

公开可检索的实证主要集中在 GitHub issues，而不是 Reddit/SpigotMC：

- #972（2026-08-31，已关闭）：MySQL -> DuckDB，source schema 列顺序不同，`Source schema columns differ for chat`。
- #971（2026-08-31，已关闭）：SQLite -> DuckDB，verification batch size mismatch；维护者要求用 dev2 复测。
- #974（2026-09-04，已关闭）：SQLite -> DuckDB，约 10 亿 block 行，verification 在 6.045 亿/10.05 亿处 batch mismatch；后续还有 DuckDB cursor `Invalid result set`、以及 488MB memory limit 下 `could not allocate block`。
- #976（2026-09-05，已关闭）：MySQL -> DuckDB，`Unable to decode block metadata while migrating block`。
- #986（2026-09-10，已关闭）：MySQL -> DuckDB，`cannot bind enum descriptor to a non-enum class`；维护者连续提交修复并发布新构建。
- #1060（2026-11-15，2026-12-10 关闭）：讨论 DuckDB 文件外置；维护者确认 25.0 固定 `plugins/CoreProtect/database.duckdb`，并说明不计划支持 remote DuckDB。

这些 issue 的共同结论：

- 迁移在 25.0 的 dev/rc 阶段确实有过真实 bug，但都在 25.0 正式发布前关闭。
- 大库迁移对内存/线程敏感；`duckdb-memory-limit` 过低会在 copy 阶段 OOM，过高会挤压服务器。
- 失败后不要重启到一半继续；停服、删除 partial DuckDB 文件、保留 source，再重试。

未找到可核实的 Reddit/SpigotMC 迁移教程，也未找到社区维护的 CoreProtect -> DuckDB 转换工具（GitHub repository 搜索 `coreprotect duckdb` 为 0）。**不要使用第三方 SQL 脚本直接复制表**：CoreProtect 的 metadata 是 Java 序列化/自定义编码，还有 row-id allocator、database-lock、patch/version 表；手工 `ATTACH` SQLite + `COPY` 很容易产生“能打开但查询/回滚异常”的库。

## 4. DuckDB 生产运维要求

### 文件位置与文件集

DuckDB 1.4 官方文档说明，on-disk 模式会在数据库文件旁创建：

| 文件 | 说明 |
| --- | --- |
| `database.duckdb` | 数据库主文件 |
| `database.duckdb.wal` | write-ahead log；正常退出时删除，崩溃后用于恢复 |
| `database.duckdb.tmp/` | 临时/spill 目录 |

25.0 下它们都在 `instances/<id>/plugins/CoreProtect/`。

### 并发与锁

DuckDB 1.4 的模型：

- 单进程 read-write：一个进程可以读写，进程内多线程通过 MVCC + optimistic concurrency。
- 多进程 read-only：多个进程只能以 `access_mode='READ_ONLY'` 读，不能写。
- **多进程同时写同一个 DuckDB 文件不支持**（1.4 文档明确 “Writing to DuckDB from Multiple Processes is not supported automatically”）。2.0 才引入 Quack remote protocol，但 25.0 用的是 1.4.5.0。

对本部署：

- `main` 和 `trials` 各自有独立的 `plugins/CoreProtect/database.duckdb`，不共享文件，所以可以各自运行（但不能同时在线，这是本项目的实例策略，不是 DuckDB 限制）。
- 不要用 symlink、bind mount 或复制路径让两个实例指向同一个 DuckDB 文件；文件锁会冲突，且可能损坏。
- `database-lock` 主要面向 MySQL/ClickHouse 共享 namespace；DuckDB 的文件锁不能替代“不要共享文件”的约束。

### 备份

推荐：

1. 停服，等待进程完全退出。
2. 复制整个 `plugins/CoreProtect/`，或至少 `database.duckdb` + 存在的 `database.duckdb.wal`。
3. 校验备份文件大小/哈希；保留 source SQLite 直到 DuckDB 验证完成。

不要：

- 在服务器运行时直接 `cp database.duckdb`；写入中的文件不是一致快照。
- 只复制 `database.duckdb` 而忽略 `.wal`；崩溃恢复需要 WAL。
- 用 `VACUUM` 代替 checkpoint；DuckDB 官方说明 `VACUUM` 不会触发 deleted-row vacuum。

可选：

- 停机后用 DuckDB CLI 执行 `FORCE CHECKPOINT;`，把 WAL 刷入主文件，再复制；但最稳妥的仍是停服后复制整个目录。
- `EXPORT DATABASE 'dir' (FORMAT parquet)` 可做逻辑导出；这是 DuckDB 通用能力，不是 CoreProtect 命令。

### 临时目录、内存、磁盘

25.0 默认：

```yaml
duckdb-memory-limit: 512MB
duckdb-threads: 3
duckdb-max-temp-directory-size: 10GB
```

语义：

- `duckdb-memory-limit` 限制 buffer manager；DuckDB native 总内存可能高于该值。
- `duckdb-max-temp-directory-size` 是 spill 上限，不预分配，也不限制主数据库文件大小；超过 memory + spill 的查询会失败。
- `.tmp` 与数据库文件同目录；25.0 无法通过 `duckdb-file` 把它移到 `/mnt/HD2`。

本生产根盘 15G，已用 12G，剩 2.7G；`/mnt/HD2` 3.6T，剩 558G。建议：

- 若启用 DuckDB，把 `duckdb-max-temp-directory-size` 设为 `1GB` 或 `2GB`，避免一次大查询把根盘写满。
- 38M 库配 512MB buffer/3 threads 足够；不要因为“机器内存大”就把 limit 调到几 GB，除非实际查询需要。
- 迁移期间同时存在 source SQLite、target DuckDB 和 `.tmp`；38M 规模下空间压力很小，但仍应在迁移前后 `df -h /`。

### 磁盘增长预估

官方没有承诺压缩比。DuckDB 列式 + ZSTD 通常比 SQLite 小，尤其是重复度高的 block 历史；但取决于数据分布、metadata、索引和删除/更新模式。

公开单例（#974 评论）：

- MariaDB 953GB -> DuckDB 156.1GB；ZFS 压缩后 58.7GB。

这是超大库的单例，不可外推到 38M。对本生产，最合理的预期是“相近或更小”；迁移后应用 `du -sh` 实测，不要预先承诺节省多少。

## 5. 推荐路径 A/B

### A. 保留 SQLite（推荐，当前生产）

适用：

- 目标是 26.2 -> 26.3，历史必须保留。
- 每个实例 CoreProtect 库只有 38M。
- 不想引入 Patreon 构建、迁移窗口、DuckDB 临时目录/单写者约束。

步骤：

1. 停服，备份 `instances/<id>/plugins/CoreProtect/` 和 `config.yml`。
2. 用 25.0 CE 替换 24.1 CE；确保 `plugins/` 里只有一个 CoreProtect JAR。
3. 启动，确认 `config.yml` 自动出现 `database-type: sqlite`，`/co status` 显示 SQLite。
4. 做一次旧历史 lookup 和一次新事件写入。
5. 继续 26.3 升级。

风险：低。回滚只需恢复 JAR、`config.yml` 和 `database.db` 备份。

收益：25.0 的 26.3 支持、SQLite 修复、实体日志/回滚改进都能拿到；DuckDB 不是 26.3 的前置条件。

注意：**新建**实例（例如未来的 `mc263` preview）在没有旧 `config.yml` 的情况下会按 25.0 默认创建 DuckDB，历史为空；如果只是做 26.3 预览、不要求继承历史，不需要迁移。

### B. 迁移到 DuckDB（可选）

适用：

- 明确需要列式压缩/减少 SQLite purge 全文件重建/为未来大库做准备。
- 能取得 25.0 Patreon 构建，并接受一次维护窗口。

前置：

- Patreon 25.0 JAR（不是 CE）。
- 每个实例单独迁移；`main` 和 `trials` 各 38M，分别执行。
- 更新 deployment-local `runtime.lock.json`，否则 `scripts/start.sh` 的 preflight 会因 24.1 被移除而失败；若保留 24.1 又会和 25.0 同时加载。

步骤（以 `main` 为例）：

1. 停服，备份 `plugins/CoreProtect/`、`config.yml`、`runtime.lock.json`。
2. 移除 `plugins/CoreProtect-CE-24.1.jar`，放入 Patreon 25.0 JAR；确保只有一个 CoreProtect JAR。
3. 计算 Patreon JAR 的 SHA-256，更新 `profiles/paper-26-2-b135/runtime.lock.json` 的 `coreprotect` entry（path/version/sha256；Patreon 无公开下载 URL，可只保留 `source`）。
4. 启动，保持 `database-type: sqlite`，确认旧历史可查。
5. 确保 `plugins/CoreProtect/database.duckdb` 不存在。
6. 控制台执行：

   ```text
   co migrate-db duckdb --full-validation
   ```

7. 等待成功；不要 `/co reload`、purge、rollback，也不要重启。
8. 检查 `config.yml` 已变为 `database-type: duckdb`，`/co status` 显示 DuckDB，做旧历史 lookup + 新事件写入。
9. 重启一次，再次验证旧/新记录。
10. 保留 SQLite 备份，直到确认无误。

迁移完成后：

- 可以继续用 Patreon 25.0 运行；也可以换回 CE 25.0（CE 含 DuckDB 后端和 patch），但换回前要停服、更新 lock、只保留一个 JAR，并实测 `/co status` + 旧 lookup。CE 不含迁移命令，但能打开已迁移的 DuckDB。

回滚：

1. 停服。
2. 恢复 `config.yml` 的 `database-type: sqlite`（或直接恢复备份的 config）。
3. 确认 `database.db` 仍在；source 在迁移中不会被删除。
4. 把 `database.duckdb` 和 `.tmp` 移走/删除。
5. 启动，确认 SQLite 旧历史可查。

风险：

- Patreon 构建成本/获取门槛。
- 迁移失败会留下 partial DuckDB；必须停服删除目标文件再重试。
- 迁移期间队列只在内存；进程重启会丢队列事件。
- 25.0 的 DuckDB 文件固定在根盘，临时目录可能挤压 2.7G 可用空间。
- 两个实例要各迁移一次；不要直接复制 DuckDB 文件到另一个实例（未官方验证 database-lock 元数据行为）。

## 6. 已知 bug 与 25.0 修复

25.0 release notes 明确包含：

> Fixed update failures for migrated DuckDB and ClickHouse databases.

对应关键 commit：

- `9d93f9ca`（2026-10-14）`Fix v24 patch dispatch for migrated DuckDB databases`：给 `__2_24_0` 增加 `patchDuckDB()`/`patchClickHouse()` no-op，避免从 24.x 迁移来的 DuckDB 库在启动时误跑 SQLite/MySQL 的 v24 patch。
- `2dc66e14`（2026-10-12）`Preserve LONGBLOB entity data during v25 migration`：迁移时保留 entity LONGBLOB 数据。

已关闭的迁移 bug：

| Issue | 场景 | 状态 | 备注 |
| --- | --- | --- | --- |
| #972 | MySQL -> DuckDB | 2026-09-03 关闭 | `chat` 列顺序不同；rc 阶段修复 |
| #971 | SQLite -> DuckDB | 2026-09-02 关闭 | verification batch size mismatch；要求 dev2 复测 |
| #974 | SQLite -> DuckDB | 2026-09-09 关闭 | 10 亿行级；batch mismatch、cursor invalid、488MB OOM；后续加 lightweight verification + `--full-validation` |
| #976 | MySQL -> DuckDB | 2026-09-09 关闭 | block metadata 反序列化失败 |
| #986 | MySQL -> DuckDB | 2026-09-17 关闭 | enum descriptor 绑定失败；维护者连续修复 |

截至 2026-12-10，GitHub 搜索 `repo:PlayPro/CoreProtect duckdb` 没有看到仍 open 的“迁移到 DuckDB 失败”issue；但这不等于零风险，正式发布前仍应先在副本上演练。

## 7. 生产 runbook（可直接复制，先改占位符）

> 以下命令以 `main` 为例；`trials` 重复同样流程，替换实例名和 profile。  
> 前提：已取得 Patreon 25.0 JAR，路径存入 `PATREON_JAR`。  
> 不要在迁移期间运行 `install_runtime.py`；它按旧 lock 会把 CE 24.1 重新装回来。

### 0. 停服与确认

```sh
cd /root/srv/minecraft-asp-server

# 如果 tmux 里还在跑
tmux send-keys -t main 'stop' Enter

# 等进程完全退出；不要用 kill -9
while pgrep -af 'paper-server.jar|net.minecraft' >/dev/null; do sleep 2; done
pgrep -af 'paper-server.jar|net.minecraft' || echo "server stopped"
```

### 1. 备份 source 与 lock

```sh
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
Q=/mnt/HD2/Documents/minecraft-asp-server/cp-duckdb-$STAMP
mkdir -p "$Q"

tar -czf "$Q/main-CoreProtect.tgz" -C instances/main/plugins CoreProtect
cp instances/main/plugins/CoreProtect/config.yml "$Q/main-config.yml"
cp profiles/paper-26-2-b135/runtime.lock.json "$Q/main-runtime.lock.json"
sha256sum "$Q/main-CoreProtect.tgz" > "$Q/main-CoreProtect.sha256"

ls -lh "$Q"
df -h /
```

### 2. 替换 JAR 并更新 lock

```sh
# 只保留一个 CoreProtect JAR
rm -f instances/main/plugins/CoreProtect-CE-24.1.jar
cp "$PATREON_JAR" instances/main/plugins/CoreProtect-25.0-Patreon.jar
ls -l instances/main/plugins/CoreProtect*.jar

sha256sum instances/main/plugins/CoreProtect-25.0-Patreon.jar
```

把 `profiles/paper-26-2-b135/runtime.lock.json` 中 `id: coreprotect` 的 entry 改为实际文件名、版本 `25.0` 和上面的 SHA-256；`source` 可写 Patreon 发布页，`download_url` 可省略。然后：

```sh
python -B scripts/serverctl.py --check run main
```

必须 exit 0。若报 “installed runtime differs from its lock”，说明 lock 还没改对。

### 3. 启动，确认仍是 SQLite

```sh
tmux new-session -d -s main 'cd /root/srv/minecraft-asp-server && scripts/start.sh --instance main'

# 等日志出现 Done / 插件加载完成
grep -E '^(database-type|use-mysql|database-lock|duckdb-)' instances/main/plugins/CoreProtect/config.yml
```

预期看到 `database-type: sqlite`（25.0 自动写入）。控制台确认：

```sh
tmux send-keys -t main 'co status' Enter
```

`Database:` 行应为 SQLite，且旧历史 lookup 正常。

### 4. 执行迁移

```sh
# 确保目标文件不存在
ls -l instances/main/plugins/CoreProtect/database.duckdb 2>/dev/null && echo "ABORT: target exists" || true

tmux send-keys -t main 'co migrate-db duckdb --full-validation' Enter
```

等待控制台报告成功。期间：

- 不要 `stop`、`/co reload`、purge、rollback。
- 不要开第二个实例。
- 观察 `df -h /` 和日志中的 copy/verification 进度。

### 5. 验证与重启

```sh
tmux send-keys -t main 'co status' Enter
tmux send-keys -t main 'co lookup u:<player> t:7d' Enter

tmux send-keys -t main 'stop' Enter
while pgrep -af 'paper-server.jar|net.minecraft' >/dev/null; do sleep 2; done

tmux new-session -d -s main 'cd /root/srv/minecraft-asp-server && scripts/start.sh --instance main'
tmux send-keys -t main 'co status' Enter
tmux send-keys -t main 'co lookup u:<player> t:7d' Enter
```

确认：

- `config.yml` 是 `database-type: duckdb`。
- `plugins/CoreProtect/database.duckdb` 存在，大小合理。
- `/co status` 显示 DuckDB。
- 旧历史和新事件都能查。

### 6. 回滚

```sh
tmux send-keys -t main 'stop' Enter
while pgrep -af 'paper-server.jar|net.minecraft' >/dev/null; do sleep 2; done

cp "$Q/main-config.yml" instances/main/plugins/CoreProtect/config.yml
mv instances/main/plugins/CoreProtect/database.duckdb "$Q/main-database.duckdb.failed" 2>/dev/null || true
mv instances/main/plugins/CoreProtect/database.duckdb.tmp "$Q/main-database.duckdb.tmp.failed" 2>/dev/null || true

# 确认 source 还在
ls -lh instances/main/plugins/CoreProtect/database.db

tmux new-session -d -s main 'cd /root/srv/minecraft-asp-server && scripts/start.sh --instance main'
```

source SQLite 在迁移中不会被删除，所以回滚通常只是恢复 config + 移走 DuckDB 文件。

## 证据表

| 结论 | 来源 | 日期 | 置信度 |
| --- | --- | --- | --- |
| CoreProtect 25.0 发布并支持 26.3 | https://github.com/PlayPro/CoreProtect/releases/tag/v25.0 | 2026-12-09 | 高 |
| 官方迁移命令 `/co migrate-db <backend> [--full-validation]` | https://github.com/PlayPro/CoreProtect/blob/v25.0/docs/database-migration.md | 2026-12-09 | 高 |
| 迁移仅 Patreon 构建可用 | 同上 + CE 25.0 JAR 本地检查 | 2026-12-10 | 高 |
| 已有 SQLite 升级 25.0 不会自动切 DuckDB | https://github.com/PlayPro/CoreProtect/blob/v25.0/docs/config.md | 2026-12-09 | 高 |
| `database-type` 优先于 `use-mysql`，缺失时自动写入 | 同上 | 2026-12-09 | 高 |
| 25.0 DuckDB 文件固定 `plugins/CoreProtect/database.duckdb` | 同上 + CE JAR `ConfigHandler` 字符串 | 2026-12-10 | 高 |
| `duckdb-file` 不是 25.0 功能 | v25.0 config 文档无此键 + CE JAR 无此字符串 | 2026-12-10 | 高 |
| 25.0 使用 `duckdb_jdbc:1.4.5.0` | CE 25.0 `plugin.yml` | 2026-12-10 | 高 |
| DuckDB 1.4 单进程写、多进程只读 | https://duckdb.org/docs/1.4/connect/concurrency.html | 2026-12-10 | 高 |
| DuckDB 文件集 `.duckdb` / `.wal` / `.tmp` | https://duckdb.org/docs/1.4/operations_manual/footprint_of_duckdb/files_created_by_duckdb.html | 2026-12-10 | 高 |
| 临时目录上限默认 10GB（CoreProtect） | v25.0 config 文档 | 2026-12-09 | 高 |
| CHECKPOINT 刷 WAL；VACUUM 不回收 deleted rows | https://duckdb.org/docs/1.4/sql/statements/checkpoint.html | 2026-12-10 | 高 |
| 迁移 bug #972/#971/#974/#976/#986 已关闭 | 对应 GitHub issue | 2026-09 | 高 |
| migrated DuckDB 的 v24 patch 修复 | https://github.com/PlayPro/CoreProtect/commit/9d93f9ca44b6af1043aee3b20c53dcc92964213b | 2026-10-14 | 高 |
| 生产每实例 CoreProtect 约 38M，根盘剩 2.7G，HD2 剩 558G | 2026-12-10 生产只读检查 | 2026-12-10 | 高 |
| 生产可访问 Maven Central 的 DuckDB 1.4.5.0 | 2026-12-10 生产 `curl` 检查，HTTP 200 | 2026-12-10 | 高 |

## Caveats / Not Found

- **没有 Patreon 构建的实际 JAR**，因此无法核对 Patreon 25.0 的文件名、SHA-256 或它是否与 CE 25.0 完全同代码。官方文档是“迁移仅 Patreon 构建”的唯一权威依据，CE JAR 检查是强佐证。
- **没有在 26.3 实机验证 DuckDB**；25.0 声明支持 26.3，但本研究的迁移结论基于 26.2 生产基线和官方文档。
- **没有做实际迁移演练**；38M 的耗时/空间是推断，不是实测。正式操作前应先在副本实例上跑一次。
- **没有找到 Reddit/SpigotMC 的可核实迁移教程**；社区证据主要来自 GitHub issues。Discord 无公开可检索归档。
- **没有找到社区维护的 CoreProtect -> DuckDB 转换工具**；不建议手工 SQL 复制表。
- `docs.coreprotect.net` 当前是 master 文档，可能包含 25.0 之后的功能（例如 `duckdb-file`）。本研究以 `v25.0` 标签文档和 CE 25.0 JAR 为准。
- 生产 `config.yml` 没有显式 `database-lock`；按默认值应为 true，但正式迁移前应确认运行时 `/co status` 或配置实际值。
