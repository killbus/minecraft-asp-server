# 26.2 / 26.3 登录对比验证记录

执行于 2026-12-14，全部在 `.tmp/login-lab` 的一次性夹具内，未连接生产、
未修改原实例与 profile。原始输入 66 个 SHA-256 在收尾时比对无变化。

## 夹具与共同口径

- 目录 `.tmp/login-lab`，独立 catalog v2，单实例串行，`127.0.0.1:25964`。
- `online-mode=false`、`network-compression-threshold=256`、PROXY protocol 关闭、
  无 Geyser/Floodgate、无 RCON/query，view/simulation distance 3。
- 每轮以控制台 `stop` 结束：`exit=0`、端口释放、三个维度均有
  `Saved ... chunks in world` 记录。
- 客户端是自研无界面协议客户端（26.4 = protocol 778，26.3 = 777），无 mod。
  它完成登录、配置、进服并保持 5 s，但**不回复 keepalive、不确认传送、不移动**
  （用于隔离 Grim 移动检查误判）。真实 26.4 客户端的接收路径未覆盖。
- 因此本记录不宣称逐字复现用户侧 `Received unknown packet id 1149`；该文本仍
  未在本地观察到。

## 26.2 系列

Paper 26.2-135、ViaVersion 5.13.1-SNAPSHOT build 1159、ViaBackwards 5.13.0。

| 用例 | Grim | 结果 |
| --- | --- | --- |
| `orig262` | 2.3.75-1299a2a（PE 2.14.1） | 简化路径 6/6 通过 |
| `off262` | 无 | 通过（3/3） |
| `new262` | 2.3.75-b87e1eb（PE 2.15.1） | 6/6 通过 |

但 `orig262` 在“回复传送确认 + 发送移动”的完整路径上出现过
`Failed to map the Packet ID 47 ... Connection state: CONFIGURATION` 并断开；
改为简化路径后原版与候选都连续通过。因此 26.2 原版**不是稳定的纯登录失败**，
不能用它判断 PacketEvents #28，也不能用简化路径的通过证明修复。

## 26.3 系列

Paper 26.3-273、ViaVersion 5.13.0、ViaBackwards 5.13.0、GriefPrevention 16.18.8。
26.3 的三份夹具按原 artifact 集复制为 `*263s`（原目录的 `.instance-control`
租约属于另一 Windows 账户，无法在沙箱内复用）；`orig263s` 沿用上一轮的存档与
被 Paper 重写过的 `server.properties`，其余口径与模板一致。

| 用例 | Grim | PE | 26.4 连接 | 原生 26.3 |
| --- | --- | --- | --- | --- |
| `orig263s` | 2.3.75-2771209 | 2.14.1+addb80e | 1/4 通过 | 通过 |
| `off263s` | 无 | — | 4/4 通过 | 通过 |
| `new263s` | 2.3.75-b87e1eb | 2.15.1+f34860d | 4/4 通过 | 通过 |

`orig263s` 的 3 次失败都在进服后 1–2 s 发生，服务端日志为：

```
[packetevents] An error occurred while processing a packet from <player>
  (state: PLAY, clientVersion: 26.3, serverVersion: 26.3, preVia: true)
PacketProcessException: Failed to map the Packet ID 47 to a PacketType constant.
  Bound: CLIENT, Connection state: CONFIGURATION, Server version: 26.3
[packetevents] Disconnected <player> due to an invalid packet!
```

指向 CONFIGURATION 的报文 ID 在三次失败中分别是 47、87、56。`off263s` 与
`new263s` 的整份日志中 `PacketProcessException` 与 invalid-packet 断开计数为 0。

另一个可复现差异：PE 2.14.1 下客户端只看到登录序列 `[3, 2]`，从未收到 26.4 的
APPLY_OPTIONS(6) 交换；PE 2.15.1（以及无 Grim 对照）为 `[3, 6, 2]`，客户端回
OPTIONS_APPLIED 后正常进服。其余插件与 Via 版本在两组间完全相同。

结论：26.3 的登录失败位于 Grim 内置 PacketEvents（PE 2.14.1）的翻译后状态跟踪
路径，ViaVersion 单独不足以解释。但 `b87e1eb` 仍 pin `2.15.1+f34860d`，
无法确认其是否包含 #28（d006ef9），所以只能判定“候选实测通过”，不能归因到
具体上游提交。

## 真实 26.4 客户端复核

在同一 `new263s` 夹具上用真实 Java 26.4 客户端复核（2026-12-14）：

| 时间 | 事件 |
| --- | --- |
| 14:37:47 | `Snorlax joined the game`，`logged in with entity id 1` |
| 14:37–15:42 | 持续游玩 65 分钟，有移动、挖掘与多项成就 |
| 15:42:39 | `left the game` |
| 16:15:57 | 重连进服，`logged in with entity id 6443` |

整份日志中 `PacketProcessException`、`invalid packet` 断开与 watchdog 线程转储均为 0。
首次进服耗时约 17 秒并出现 `[spark] Timed out waiting for world statistics`，重连为
3 秒；该延迟来自本实验启动器的控制台线程空转（`Server console handler` 持续占用
CPU），不是 Grim/Via 登录路径，夹具本身可正常游玩。

## 限制与未验证项

- 合成客户端不覆盖真实客户端的 mod、keepalive、传送确认与移动；用户的
  `unknown packet id 1149` 未在本地复现。真实客户端仅验证了原版（无 mod）进服、
  游玩与重连，未覆盖生产侧的 mod 组合。
- 一次旧 `orig263` 运行出现 60 s 同 IP 登录冷却，已判为无效测试；之后改用唯一
  用户名规避，冷却响应本身不计入结果。
- 一次 `orig263s` 运行在客户端不回 keepalive 后出现 keepalive 踢出、spark 超时与
  10 s 无响应线程转储；该次不计入登录结论。
- 真实客户端那轮以终止测试进程结束（启动器无法送控制台 `stop`），其退出日志不作
  为保存证据；保存证据来自 `run.py` 各轮的控制台停机。

## 建议

- 26.3：把 Grim 升到 2.3.75-b87e1eb（PE 2.15.1）后再上生产；真实 26.4 客户端的
  进服、65 分钟游玩与重连已在本夹具通过，可作为放行依据（生产侧 mod 组合仍需在
  变更后自测）。
- 26.2：不要把本记录的简化路径通过当成修复证明；候选同样带 PE 2.15.1，可作为
  同批升级对象，但需真实客户端复核完整传送/移动路径。
- 无法升级时的唯一稳定解在本夹具中是移除 Grim，仅属诊断结论，不建议用于生产。

## 生产落地（2026-12-14）

- 三个实例统一换到 `grimac-bukkit-2.3.75-b87e1eb.jar`：
  `main`（`profiles/paper-26-2-b135`）、`trials`
  （`profiles/paper-26-2-b135-trials`）、`mc263`（`profiles/paper-26-3-b273`）。
- 每个实例只改两处：`instances/<id>/plugins/` 的 jar 与
  `profiles/<profile>/runtime.lock.json` 的 grimac 条目；旧 jar 与旧锁备份在
  `var/rollback/`。
- 三实例 `verify_runtime.py` 全部 `OK`，`serverctl.py run <id> --check` 全部
  `preflight passed`。
- 启动验证已通过（操作者确认）。
- 本仓库 `baselines/paper-26-2-b135/runtime.lock.json` 同步到 `b87e1eb`，
  供后续新部署参考；26.3 的 profile 只存在于生产，仓库无对应 baseline。

## 证据位置

- 26.3 复现：`.tmp/login-lab/runs/20261214-135449-orig263s`
- 26.3 无 Grim 对照：`.tmp/login-lab/runs/20261214-135657-off263s`
- 26.3 候选：`.tmp/login-lab/runs/20261214-140007-new263s`
- 26.2 基线/候选：`.tmp/login-lab/runs/20261214-133630-orig262`、
  `.tmp/login-lab/runs/20261214-133138-new262`
