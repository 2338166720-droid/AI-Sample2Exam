# 第四周步骤 G：三方联调复核记录（本地）

- 复核日期：2026-12-13
- 复核人：邓誉华（DyH）
- 复核环境：本地仓库 `c:\Projects\AI-Sample2Exam`，使用以下队友分支快照：
  - `AI-Sample2Exam-feature-hjy-data`（HJY 数据基线 v3.3）
  - `AI-Sample2Exam-feature-cxj-week4`（CXJ 第四周前后端）
  - `AI-Sample2Exam-feature-cxj-frontend`（CXJ 前端旧快照，仅对照）
- 冻结基线：**未修改**。所有回填验收在 `data/runtime/week4/review_g/` 临时副本中完成。

## 1. 复核结论

| 侧 | 复核项 | 结论 |
|---|---|---|
| HJY 数据 | v3.3 基线独立审计 | **通过**（`audit_passed=True`） |
| HJY 数据 | 116 道占位题按映射回填后的 300 题审计 | **通过**（`audit_passed=True`，300/300，116 placeholder） |
| DyH 验证 | 回填后 300 题 validator 重跑 | **通过**（300/300，覆盖 110/110） |
| DyH 验证 | 回填后后端列表/详情模型转换 | **通过**（116 道 llm_generated 全部可转换） |
| CXJ 接口 | `/api/metrics/dashboard`、`/api/metrics/stage4.csv` | **已补齐**（本地接口返回 200） |
| CXJ 前端 | 使用 `cxj-week4` 前端（`review_status=valid`） | 待 CXJ 最终确认 |
| CXJ 前端 | 旧 `cxj-frontend` 使用 `review_status=passed` | **不通过**，改用 `cxj-week4` 前端 |

> 结论：数据侧与 DyH 侧满足进入下一步的条件；最终门禁仍需 HJY 对 116 道题内容复核、CXJ 对本机联调页面复核。复核通过前不恢复组卷演示。

## 2. 关键冲突与仲裁结果

| 编号 | 冲突 | 仲裁 / 处理 |
|---|---|---|
| G-01 | 占位题是 `MCQuestion`（`options` 为字典），HJY 冻结题库是内部格式（`options` 为 `[{"label","text"}]`） | 新增 `scripts/backfill_placeholders.py`，按映射转换后再回填；禁止直接把 `placeholders_v1.jsonl` 整条写入冻结题库 |
| G-02 | 占位题 `validation_status=valid`，HJY 题库口径为 `passed` | 回填工具统一映射为 `validation_status=passed`、`generation_status=passed` |
| G-03 | 只替换 JSONL 会导致 CSV / 兼容库 / summary 内容与哈希不一致 | 回填工具同步更新 JSONL、CSV、`dyh_mc_compatible` JSON、summary 与 metrics CSV |
| G-04 | 回填后 `is_placeholder` 是否保留 | 默认保留 `true`（前端仍按 184 展示）；`--mark-usable` 仅在 HJY 明确同意后使用 |
| G-05 | CXJ 前端调用 `/api/metrics/dashboard`、`/api/metrics/stage4.csv`，根应用原先无路由 | 已在根应用补齐兼容路由，返回真实题库指标；盲评/组卷/导出未产生数据时保持 `pending`，不填模拟值 |
| G-06 | 旧 `cxj-frontend` 判断 `review_status === "passed"` | 以 `cxj-week4` 前端为准（使用 `valid`）；不全局替换题库数据层的 `passed` |
| G-07 | LLM 试点在步骤 G 门禁前已生成 | 试点仅作为候选交付物，不进入演示/组卷；复核通过后才允许使用 |

## 3. DyH 侧核对表（对应 HJY `unified_baseline_acceptance_review_checklist_v1.md`）

| 编号 | 核对项 | 回填结果 | 证据 |
|---|---|---|---|
| D-01 | `single_choice` 枚举修复 | 通过 | `core/schemas.py`；`data/placeholders_v1.jsonl` 全部 `single_choice` |
| D-02 | `MCQuestion` 溯源字段补齐 | 通过 | 占位题含 `primary_kp_id`、`misconception_tag_id`、`subject`、`generation_status`、`validation_status`、`source_type`、`generation_trace` |
| D-03 | 冻结题库审计模式可用 | 通过 | `scripts/validate_question_bank.py` 默认 `frozen_bank_audit`；300/300 |
| D-04 | 新生成题验证模式可用 | 通过 | `agent/validate_agent.py` 支持 `frozen_bank_audit` / `new_generation` |
| D-05 | 300 题重跑完成 | 通过 | `reports/week4_bank_validation_report.md`（300/300，覆盖 110/110） |
| D-06 | 失败明细可追溯 | 通过 | `reports/week4/week4_bank_validation_samples_v3.csv`；当前失败 0 |
| D-07 | `option_conflict` 误报下降 | 通过 | 当前 300 题 `option_conflict=0` |
| D-08 | `draft_tag` 不再 hard fail | 通过 | 当前 `warning=0`、`notice=100`，不计 invalid |
| D-09 | 无新增 hard fail | 通过 | 300/300 通过；无新增失败类别 |
| D-10 | schema 迁移说明可读 | 通过 | `reports/week4/schema_migration_note.md` |

## 4. 回填验收数据（临时副本）

- 回填命令（不修改冻结基线）：

```bash
venv/Scripts/python.exe scripts/backfill_placeholders.py
```

- 产出目录：`data/runtime/week4/backfill_review/`
- HJY 审计副本：`data/runtime/week4/review_g/`（使用 HJY `audit_baseline.py` 原脚本）
- 结果：
  - `audit_passed=True`
  - 主库 300 / 唯一 ID 300 / `validation_status=passed` 300
  - `is_placeholder=true` 116
  - CSV 300 / 兼容库 300 / summary 哈希一致
  - source_type：`seed 100`、`kg_rag_generated 84`、`llm_generated 116`
  - validator：300/300，覆盖 110/110，llm_generated 批内重复 0
  - 后端 `FrozenQuestionBank` 对 116 道新题全部可生成列表项和详情

## 5. 仍需队友确认

1. **HJY**：按本记录复核 116 道题内容；确认是否保留 `is_placeholder=true`，或批准 `--mark-usable`。
2. **HJY**：确认回填后的 CSV / 兼容库 / summary 同步口径（本工具已生成，正式回填需 HJY 执行或授权）。
3. **CXJ**：在 `cxj-week4` 前端上验证新增的两个指标接口；旧 `cxj-frontend` 不要使用。
4. **三方**：确认步骤 G 门禁是否关闭后，再恢复 LLM 试点演示与组卷环节。
