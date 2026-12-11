# 回填后统一基线验收核对表 v1

更新时间：2026-12-10  
负责人：HJY  
用途：邓誉华、陈星洁回填结果后，HJY 按本表逐项复核。  
当前基线版本：`v3.3_unified_baseline`

## 回填规则

1. `回填结果` 只能填：`通过` / `不通过` / `待验证`。
2. `回填证据 / 说明` 必须写清楚文件路径、接口输出、页面路径或截图文件名；不接受只写“已完成”。
3. 如果是 `不通过`，必须补一句当前问题和下一步修改计划。
4. `HJY 复核结果` 只能在看到证据后填写：`通过` / `不通过` / `待补证据`。
5. 三个人的 HJY 复核结果全部为 `通过` 后，才能把 `unified_baseline_acceptance_v1.md` 的状态改成“通过”。

## 邓誉华：智能体 / validator 侧

| 编号 | 核对项 | 通过标准 | 需要证据 | 回填结果 | 回填证据 / 说明 | HJY 复核结果 | HJY 复核说明 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| D-01 | `single_choice` 枚举修复 | 新数据、验证报告、入库数据都输出 `single_choice` | `core/schemas.py` 片段或 schema 运行输出 |  |  |  |  |
| D-02 | `MCQuestion` 溯源字段补齐 | 至少包含 `primary_kp_id`、`misconception_tag_id`、`subject`、`year`、`question_number`、`generation_status`、`validation_status`、`source_type`、`generation_trace` | schema 定义或 1 条转换结果 |  |  |  |  |
| D-03 | 冻结题库审计模式可用 | `--mode frozen_bank_audit` 可跑 300 题 | 运行命令和结果摘要 |  |  |  |  |
| D-04 | 新生成题验证模式可用 | `--mode new_generation` 可跑，且语义重复规则与冻结库不同 | 运行命令和结果摘要 |  |  |  |  |
| D-05 | 300 题重跑完成 | 全量 300 题，不是抽样 | `reports/week4/week4_bank_validation_report_v2.md` |  |  |  |  |
| D-06 | 失败明细可追溯 | 每条失败都有 `question_id`、`fail_category`、具体原因 | `reports/week4/week4_bank_validation_samples_v2.csv` |  |  |  |  |
| D-07 | `option_conflict` 误报下降 | 上一轮 8 条 `option_containment` 误报中至少 7 条消失 | 重跑前后数量对比 |  |  |  |  |
| D-08 | `draft_tag` 不再 hard fail | `draft` 标签降为 warning，不导致 invalid | validator 规则或运行结果 |  |  |  |  |
| D-09 | 无新增 hard fail | 与上一轮相比，没有引入新的 hard fail 类型 | 重跑结果对比 |  |  |  |  |
| D-10 | schema 迁移说明可读 | 说明旧字段如何兼容、新字段如何输出 | `reports/week4/schema_migration_note.md` |  |  |  |  |

## 陈星洁：前端 / 展示侧

| 编号 | 核对项 | 通过标准 | 需要证据 | 回填结果 | 回填证据 / 说明 | HJY 复核结果 | HJY 复核说明 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C-01 | 主题目列表读取新基线 | 路径为 `data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl` | `app/question_bank.py` 片段或接口输出 |  |  |  |  |
| C-02 | 页面展示 300 题 | 页面总数等于 300 | 页面截图或 `/health.dataset_questions` |  |  |  |  |
| C-03 | 指标面板读取新目录 | 路径为 `data/frozen/408/question_bank_v3/` | `app/question_metrics.py` 片段 |  |  |  |  |
| C-04 | 指标优先读 summary | 指标面板优先读取 `408_generation_metrics_v3_summary.json` | 页面截图或接口输出 |  |  |  |  |
| C-05 | 列表字段完整 | 展示题型、难度、Bloom、知识点、验证状态 | 页面截图或接口输出 |  |  |  |  |
| C-06 | 详情字段完整 | 展示选项、答案、解析、知识点、标签、来源、状态 | 任一题详情页截图 |  |  |  |  |
| C-07 | 占位题默认过滤 | `is_placeholder=true` 的题默认不出现在正式列表 | 过滤规则和页面数量 |  |  |  |  |
| C-08 | 状态颜色区分 | `passed` / `pending` / `candidate` / `rejected` 颜色可区分 | 页面截图 |  |  |  |  |
| C-09 | 图片缺失不崩溃 | 图片缺失显示“图片缺失”，页面不报错 | 有图或缺失图页面截图 |  |  |  |  |
| C-10 | 旧 846 题不再进入页面 | 页面总数不是 846，也不读取旧题库 | 路径 + 页面截图 |  |  |  |  |
| C-11 | 前端分支已推送远端 | `feature/cxj-week4` 有可审阅提交 | 分支链接或 commit hash |  |  |  |  |

## HJY：数据 / 仲裁侧

| 编号 | 核对项 | 通过标准 | 当前结果 | 复核结果 | 复核说明 |
| --- | --- | --- | --- | --- | --- |
| H-01 | 300 题唯一 ID | 300 / 300 | 通过 | 通过 | 见 `hjy_independent_audit_v1.md` |
| H-02 | 300 题全部 passed | 300 / 300 | 通过 | 通过 | 见 `hjy_independent_audit_v1.md` |
| H-03 | 116 条占位题标记一致 | 116 / 116 | 通过 | 通过 | 见 `baseline_release_v3_3.md` |
| H-04 | 兼容题库一致 | 300 / 300 | 通过 | 通过 | 见 `hjy_independent_audit_v1.md` |
| H-05 | 悬空图片引用修复 | `R029` 不再引用不存在图片 | 通过 | 通过 | 见 `question_fix_log_v1.md` |
| H-06 | 解析矛盾修复 | `R010` 不再与答案矛盾 | 通过 | 通过 | 见 `question_fix_log_v1.md` |

## 最终判定

| 项目 | 状态 |
| --- | --- |
| DyH 全部通过 | 待回填 |
| CxJ 全部通过 | 待回填 |
| HJY 全部通过 | 通过 |
| 统一基线是否可恢复正式联调 | 否 |

## 回填后动作

1. DyH / CxJ 把本表填完。
2. HJY 只复核有证据的行，不靠口头确认。
3. 如果某项 `不通过`，先修复，再重新回填该行。
4. 全部通过后，把 `unified_baseline_acceptance_v1.md` 状态改为“通过”。
5. 通过后才恢复 LLM 试点、指标面板和组卷任务。
