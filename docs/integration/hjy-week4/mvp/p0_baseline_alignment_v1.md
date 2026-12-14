# MVP P0 基准确认与集成分支对齐说明 v1

更新时间：2026-12-14  
负责人：DyH（邓誉华）  
状态：步骤 0 已完成（本地校验 PASS，3 项路径/分支告警）

## 1. P0 文档来源

已在本地 `mvp/` 交接目录找到 HJY 的 P0 文档：

| 文件 | 状态 |
|---|---|
| `mvp/mvp_baseline_decision_v1.md` | 状态为“P0 基准确认”，P0 已通过 |
| `mvp/mvp_contract_hjy_to_dyh_cxj_v1.md` | 状态为“P1 字段契约冻结” |
| `mvp/mvp_p2_p3_handoff_v1.md` | P0/P1 完成，进入 P2/P3 |

P0 决策中的统一集成分支路径为：

```text
origin/feature/cxj-week4 → feature/mvp-wednesday
```

## 2. 三项核心规则确认

### 2.1 MVP 可用题 184 道

| 口径 | 约定值 | 本地校验值 |
|---|---:|---:|
| 冻结题库总量 | 300 | 300 |
| 占位题 | 116 | 116 |
| 可用题 | 184 | 184 |
| 可用题来源 `seed` | 100 | 100 |
| 可用题来源 `kg_rag_generated` | 84 | 84 |
| 占位题来源 `kg_rag_deterministic_fallback` | 116 | 116 |

### 2.2 占位题 `is_placeholder=true` 不进入前端

已确认运行时过滤行为：

| 检查 | 约定值 | 本地校验值 |
|---|---:|---:|
| 默认列表可用题数 | 184 | 184 |
| `mvp_only=true` 题数 | 60 | 60 |
| 显式占位题审计数 | 116 | 116 |
| `mvp_only` 结果中的占位题 | 0 | 0 |
| `mvp_only` 结果中的回退题 | 0 | 0 |

MVP 60 题文件内占位题为 0，且 60 个 `question_id` 全部来自 184 道可用题。

### 2.3 接口契约文件路径

P0 文档约定的契约路径：

```text
docs/integration/hjy-week4/mvp/mvp_contract_hjy_to_dyh_cxj_v1.md
```

当前本地实际可读路径：

```text
mvp/mvp_contract_hjy_to_dyh_cxj_v1.md
```

说明：

1. 当前分支的 `docs/integration/hjy-week4/mvp/` 已包含 `mvp_question_subset_v1.jsonl`、`mvp_input_examples_v1.json`、`mvp_selection_summary_v1.json`。
2. 契约文档和 P0 基准确认文档目前只在本地 `mvp/` 交接目录，未提交到本分支的 `docs/` 集成路径。
3. 已在基线校验脚本中记为 WARN，不阻塞本地校验；需 HJY 在统一集成分支发布到 docs 路径，或确认以 `mvp/` 目录作为权威路径。

## 3. 集成分支对齐情况

### 3.1 HJY 给出的统一方案

```text
origin/feature/cxj-week4 → feature/mvp-wednesday
```

### 3.2 本地实际情况

| 项目 | 情况 |
|---|---|
| 当前 git 分支 | `feature/dyh-llm` |
| 本地聚合快照 | `AI-Sample2Exam-feature-mvp-wednesday/`（无 `.git`，只读参考） |
| 远端 `origin/feature/cxj-week4` | 与 `feature/dyh-llm` 在 `1bae009` 分叉，不包含 Week4 冻结提交 `2d5e445` 与 MVP 对齐提交 `6ccde19` |
| 远端 `feature/mvp-wednesday` | 本地远端分支列表中不存在 |
| 队友目录 | `AI-Sample2Exam-feature-mvp-wednesday/`、`cxj_mvp_p2.2_handoff_20261214_v3/`、`mvp/` 均保持未修改 |

### 3.3 本步骤采用的处理

1. 不直接切换到 `origin/feature/cxj-week4`，避免丢失 Week4 冻结与 P3 缓存成果。
2. 不修改 `AI-Sample2Exam-feature-mvp-wednesday/` 快照目录，也不将其提交到本分支。
3. MVP 开发保留在 `feature/dyh-llm`，接口和字段按统一快照及 P0/P1 契约对齐。
4. 所有“统一集成分支”相关差异在校验脚本中显式输出为 WARN，便于向 HJY 反馈。

### 3.4 需要对方确认 / 我方后续注意

| 对象 | 事项 |
|---|---|
| HJY | 发布可提交的 `feature/mvp-wednesday` 远端分支，或确认以 `feature/dyh-llm` 作为合并来源 |
| HJY | 将 `mvp_contract_hjy_to_dyh_cxj_v1.md`、`mvp_baseline_decision_v1.md` 发布到 `docs/integration/hjy-week4/mvp/` |
| DyH | 后续 P4 接入 `/api/generation/request` 三级兜底时，继续遵守 60 题 MVP 题集与 184 题可用题库口径 |
| DyH | 如需合入统一集成分支，先确认目标分支，再按接口契约逐个文件对照，避免整分支 merge 冲突 |

## 4. 基准校验脚本

脚本：

```text
scripts/check_mvp_baseline.py
```

执行命令：

```bash
venv/Scripts/python.exe scripts/check_mvp_baseline.py
```

校验内容：

1. P0 文件与契约路径是否存在。
2. 题库 300 / 116 / 184 口径与来源构成。
3. 占位题过滤规则与可用题字段完整性。
4. MVP 60 题数量、唯一性、学科/难度/Bloom/来源分布、字段别名一致性。
5. `FrozenQuestionBank` 运行时默认列表、`mvp_only`、显式占位题审计与 facets 分布。
6. 集成分支工作副本状态。

本次结果：

```text
checks : 52
pass   : 49
warn   : 3
fail   : 0
总判定 : PASS
```

输出文件：

```text
reports/week4_mvp/p0_baseline_check_v1.json
reports/week4_mvp/p0_baseline_check_v1.md
```

## 5. 步骤 0 产出

| 产出 | 路径 |
|---|---|
| 基准校验脚本 | `scripts/check_mvp_baseline.py` |
| 校验结果（JSON） | `reports/week4_mvp/p0_baseline_check_v1.json` |
| 校验结果（Markdown） | `reports/week4_mvp/p0_baseline_check_v1.md` |
| 本对齐说明 | `docs/integration/hjy-week4/mvp/p0_baseline_alignment_v1.md` |
