# 生产升级计划（Grim -> b87e1eb，三个实例）

范围：`main`(26.2)、`trials`(26.2)、`mc263`(26.3) 统一换 Grim 并同步各自的
`runtime.lock.json`，让 26.2 与 26.3 上的新客户端都能进服。本机
`instances/main`、`instances/trials` 已完成替换，余下是生产主机。

## 证据摘要

- 26.3 原版 Grim（`2771209` / PE 2.14.1）：4 次 26.4 连接中 3 次在进服 1–2 s
  报 `Failed to map Packet ID 47/87/56 ... CONFIGURATION`，服务端主动断开。
- 26.3 无 Grim 对照：5/5 通过，零 PE 异常。
- 26.3 候选（`b87e1eb` / PE 2.15.1）：合成客户端 5/5 通过；真实 26.4 客户端
  进服、游玩 65 分钟、退出后重连均正常，零 PE 异常。
- 26.2 候选：合成客户端简化路径 6/6 通过；真实客户端的完整传送/移动路径尚未
  在本机复核。
- 限制：候选仍 pin `2.15.1+f34860d`，无法确认包含 PacketEvents fork #28；
  生产侧 mod 组合未在本地覆盖。

## 目标产物

| 项 | 值 |
| --- | --- |
| 文件 | `plugins/grimac-bukkit-2.3.75-b87e1eb.jar` |
| SHA-256 | `acfe67388d64bac7e48c125bde93f08873ccf321f3cd07f884721a49978e0e9e` |
| 来源 | `https://cdn.modrinth.com/data/LJNGWSvH/versions/qGw0ZWYM/grimac-bukkit-2.3.75-b87e1eb.jar` |
| 版本 | `2.3.75-b87e1eb`，build `b87e1eb` |

## 步骤

1. 前置：公告维护窗口；确认该实例 0 人在线；记录当前 Grim jar 的 SHA-256
   （26.3 为 `2771209`，26.2 为 `1299a2a`）。`main` 另有一个未入锁的
   `plugins/GriefPrevention-16.18.7.jar`（12/11 遗留），会让 `verify_runtime`
   报 `UNMANAGED`；先决定是写进锁还是移出 plugins，否则 preflight 不通过。
2. 备份：按现有流程做一次实例备份（`serverctl.py backup <id>` 或等价 duplicacy
   快照），记录 revision；确认备份完成再继续。
3. 停服：控制台 `stop`，等待进程退出；确认 `Saving worlds` 完成、端口释放。
4. 换 jar：移除旧 Grim jar，放入上表文件，核对 SHA-256。
5. 改锁：更新 `profiles/<id>/runtime.lock.json` 中 grimac 条目的
   `path` / `version` / `build` / `source` / `download_url` / `sha256` 为上表值。
6. 校验：
   ```sh
   python -B scripts/verify_runtime.py --lock profiles/<id>/runtime.lock.json --server-dir instances/<id>
   python -B scripts/serverctl.py run <id> --check
   ```
7. 启动：沿用原来的 frpc 共享 TCP scene 命令（`frpc-shared-tcp.sh up --scene ... 
   --instance <id> ... --serve-packs`），确认监听与公告地址不变。
8. 验收：启动日志出现 `Grim Version: 2.3.75-b87e1eb` 与
   `Loaded packetevents v2.15.1+f34860d-SNAPSHOT`；真实 26.4 客户端进服、走动、
   `/tp`、退出后重连；服务端无 `PacketProcessException` / invalid-packet 断开。
9. 回滚：停服，恢复 `2771209` jar 与旧 `runtime.lock.json`，重启，确认
   `Grim Version: 2.3.75-2771209` 与登录正常。

## 本机已完成

- `instances/main`、`instances/trials` 已换成 `b87e1eb`，SHA-256 均为
  `acfe6738...78e0e9e`；旧包移到 `.tmp/login-lab/rollback/` 作为回滚件。
- 两个 26.2 profile 的 `runtime.lock.json` 已更新。
- `verify_runtime`：`trials` 全绿；`main` 仅剩上述 GP 遗留项。
- `serverctl run trials --check` 在本机仍因 `instances/trials/.instance-control`
  的跨账户 ACL 失败（历史遗留，与本次 jar 无关）；生产上由操作账户持有则不受影响。

## 注意

- 26.2 只验证到简化登录路径；生产放行后仍需用真实客户端走一次传送/移动。
- `noautoupdate.txt` 等既有约定不变；Grim 自带更新提示不影响运行。
- 生产变更与本地夹具无关，夹具可随时丢弃。
