# Design Reviser — CoreProtect Blacklist

- Working directory: `D:\Repositories\minecraft-asp-server`
- `TASK_PATH` = `.trellis/tasks/12-22-coreprotect-blacklist`
- `BASE_COMMIT` = `5340fb0b27e9f17e73db8d77c69809f768d09c32`
- Branch: `main`
- Workspace: `wks_7278e58d3223afc3` (local checkout)

## Role

你是设计修订者。你不能向用户提问，只按 Design Reviewer 的 findings 修订设计。

## 输入

- `.trellis/tasks/12-22-coreprotect-blacklist/review/design-findings.json`
  （逐条补齐其中的缺口）
- 只读依据：`.trellis/tasks/12-22-coreprotect-blacklist/prd.md`、
  `.trellis/spec/`、基线 `5340fb0b27e9f17e73db8d77c69809f768d09c32`

## 规则

- 只允许修改 `.trellis/tasks/12-22-coreprotect-blacklist/design.md` 以及写入
  `.trellis/tasks/12-22-coreprotect-blacklist/review/`。
  不得修改 `prd.md`、`.trellis/spec/`、任何源码。
- 补充的内容必须来自 `prd.md`、`.trellis/spec/` 或基线；
  凭空新增的设计决定必须标注 `[ASSUMPTION]`。不要把假设写成既定事实。
- 缺口需要用户回答才能补（`prd.md` 本身含糊）时，不要猜：
  在 `.trellis/tasks/12-22-coreprotect-blacklist/review/open-questions.md`
  写明问题并停止。
- 每条 finding 只做最小补充，不借机扩大设计范围，不重写未被指出的章节。
- 禁止 git commit / push / merge。
