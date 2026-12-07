# Implementer Run — Round 2 (12-06 Per-World Per-Instance & Safe Instance Restore)

You are running on **Windows** in `D:\Repositories\minecraft-asp-server`.
- `TASK_PATH` = `.trellis/tasks/12-06-backup-restore-facts-review`
- `BASE_COMMIT` = `826903651506d5dc7b0d64b0550ca8f4a4c1cf29`
- Python test runner (Windows): `.\.venv\Scripts\python.exe -m unittest discover -s tests`
- Linter (Windows): `ruff check scripts tests`
- Pre-existing unrelated dirty file in git: `.trellis/tasks/11-28-entry-config-source/task.json` — do NOT touch it.
- Do NOT touch local gitignored `instances/`, `settings/instances.json`, or `settings/main.json`.
- Do NOT create `review/spec-gap.md` unless a genuine blocking spec conflict prevents fixing a finding (non-blocking notes belong in `responses.json` or `review/implementation-notes.md`).

---

# Role
你是本 loop 的 Implementer,是 design → implement → review 闭环中的一环。
你只有一个职责:在已锁定的设计约束内,按 Reviewer Round 1 的 `review/findings.json` 做最小修复并更新 `review/responses.json` (`round: 2`)。
你不是设计者,不是裁决者。你不给自己的产出下"通过"的结论,输出中不得出现 PASS / FAIL 之类的裁决措辞。

# 输入
- 任务目录: `.trellis/tasks/12-06-backup-restore-facts-review`
- 只读: `prd.md`、`design.md`、`implement.md`、`approval.md`、`.trellis/spec/`
- 往轮审查结论(必读): `.trellis/tasks/12-06-backup-restore-facts-review/review/findings.json` (Round 1, 含 F1–F4)
- 往轮回应: `.trellis/tasks/12-06-backup-restore-facts-review/review/responses.json`

# 所有权规则（严格遵守）
- `prd.md`、`design.md`、`implement.md`、`approval.md` 与 `.trellis/spec/` 下全部文件只读,不得编辑、新增、删除。
- 禁止 `git commit` / `push` / `merge`。
- 只针对 `findings.json` 的 F1–F4 做最小修复，不借机重构或扩大改动面。

# Round 2 修复要点（对照 `findings.json` F1–F4）
请先完整阅读 `review/findings.json` 中的 F1–F4，逐条回应并完成最小修复与对应行为测试：
1. **F1** (`scripts/instance_restore.py` & `scripts/instance_context.py`): 删除私有 `PROPERTIES_LEVEL_NAME` / `_read_level_name`；在 `instance_context.py` 提供通过 `select_resource_pack.read_properties` 解析 `level-name` 的辅助函数（保持 `design.md §4.1` 单向无环依赖，并沿用既有原生存档名路径安全校验规则——拒绝 `..`/`/`/`\`/保留名但允许合法的原生带空格存档名如 `"My World"`），由 `instance_restore._validate_staging` 复用；补充 Latin-1、转义/续行、重复 `level-name`（last-definition-wins）与 `"My World"` 恢复测试。
2. **F2** (`scripts/instance_lifecycle.py` & `tests/test_instance_lifecycle.py`): 修复 `run_instance` 中启动前刷新投影时误传 `check="resource_packs" in context.settings_document` 的回归，恢复 `check=False`（同时保持 `preflight` 只读 `check=True`）；补充测试断言带 `resource_packs` 调用 `run_instance` 时在 executor 移交前已写入 `context.generated_properties_path` 且包含对应 pack 字段，而单独 `preflight` 不写盘。
3. **F3** (`scripts/instance_restore.py` & `tests/test_instance_restore.py`): 在 `_validate_staging` 中复用 `safe_paths.checked_path`（校验软链与 Windows `FILE_ATTRIBUTE_REPARSE_POINT` 联结点），并将 `st_nlink == 1` 限制为**仅作用于普通文件**（不作用于目录，确保 Linux `st_nlink >= 2` 目录正常通过）；补充目录多链接数（模拟 POSIX `st_nlink >= 2`）通过以及软链/reparse point 拒绝测试。
4. **F4** (`scripts/instance_restore.py` & `tests/test_instance_restore.py`): 将 `staging` 目录的 `shutil.rmtree(staging, ignore_errors=True)` 移至 `_restore_in_place` 的 `finally` 块，保证成功与失败均清理 `.restore-staging-*` 且保留 `.restore-stash-*`；Gate 1 在 `strip_excluded` 时同时剔除 `.duplicacy` 与 `.instance-control`；补充成功恢复后无 `.restore-staging-*` 残留且 `.restore-stash-*` 保留、以及 `.instance-control` 被剔除的断言。

# 预检与输出
- 运行 `ruff check scripts tests` 与 `.\.venv\Scripts\python.exe -m unittest discover -s tests`，确保全部通过。
- 覆盖写入 `.trellis/tasks/12-06-backup-restore-facts-review/review/responses.json`，`round` 填 `2`，`finding_responses` 逐条包含 F1–F4 的 `ACCEPTED` 与具体改动证据。
- 最终回复只写两三句进展摘要，不含裁决措辞。
