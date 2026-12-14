# 前端过滤检查报告 v1

- 检查日期：2026-12-13
- 分支：`feature/cxj-week4`
- 正式数据源：`data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl`
- 完整基线：300 题
- 对接依据：`week4.zip / dyh_to_cxj_handoff_v3.md`

## 1. 默认可见题量

题目列表、生成题库页、题目生成和组卷候选池默认排除：

- 116 道 `kg_rag_deterministic_fallback`；
- `is_placeholder=true` 的占位题；当前 116 道回退题全部视为占位题。

结果：

| 项目 | 数量 |
|---|---:|
| 完整基线 | 300 |
| 默认可见 | 184 |
| seed | 100 |
| `kg_rag_generated` | 84 |
| 默认过滤回退题 | 116 |

## 2. `is_placeholder` 过滤

整改包提供的 9 道 placeholder 候选和全部 116 道回退题已通过运行期标记加入：

```text
data/frozen/408/question_bank_v3/placeholder_question_ids_v1.csv
```

接口支持：

```text
GET /api/questions?is_placeholder=true
GET /api/generated-questions?is_placeholder=true
```

检查结果：

- 默认列表不展示占位题；
- 显式请求 `is_placeholder=true` 返回 116 题；
- 116 道题均带 `is_placeholder=true`；
- 这 116 道题同时属于确定性回退题，因此默认 184 题数量不因 placeholder 过滤再次减少；
- 9 道优先修复候选是这 116 道题的子集。
- 题目生成和组卷也会排除 placeholder。

## 3. 指标面板

指标面板同时保留完整 300 题统计，并展示默认 184 题可用口径：

```text
total_questions = 300
validation_pass_rate = 1.0
knowledge_point_coverage = 110
usable_question_count = 184
usable_knowledge_point_coverage = 90
source_type_distribution = {
  seed: 100,
  kg_rag_generated: 84,
  kg_rag_deterministic_fallback: 116
}

warning_count = 0
notice_count = 100
placeholder_count = 116
```

前端展示规则：

- 300 题：接口与验证基线，知识点覆盖 110 / 110；
- 184 题：默认对外可用题，知识点覆盖 90 / 110；
- Warning 与 Notice 分开展示，Notice 不计入失败率；
- 种子题难度 / Bloom 按 DyH v3 口径暂显示 `unlabeled`，等待 HJY 最终确认。

## 4. 指标接口兼容

- 指标页使用 `GET /api/metrics/questions/summary`、`GET /api/metrics/experiment` 与最终版 `GET /api/metrics/dashboard`；
- Dashboard 已渲染质量报告数、状态分布、平均置信度、失败分类、组卷总数和最近试卷；
- 通过 `GET /api/generated-questions` 分页读取 184 道可用题并计算实际知识点覆盖；
- 阶段实验表由前端基于上述接口生成，不再依赖 `GET /api/metrics/stage4.csv`。

## 5. 旧数据源检查

- 应用运行代码不再读取 `408_questions_v2_4_1.jsonl`；
- 正式主列表不再读取旧的 `generated_questions/408_question_bank_v3.csv`；
- 旧版 `408_question_bank_v3_dyh_mc_compatible.json` 已从正式数据目录移除；
- 历史说明文档中仍保留旧路径引用，仅用于追溯，不参与运行；
- 图片本轮豁免，正式 300 题 `images` 为空，不读取旧 846 题库补图。

## 6. 验证

自动化检查覆盖：

- 默认列表 184；
- `include_fallback=true` 返回 300；
- 回退题筛选项返回 116；
- `is_placeholder=true` 返回 116；
- 指标接口返回 300；
- 指标页返回 184 道可用题并计算覆盖 90 / 110；
- 指标摘要返回 Warning 0、Notice 100；
- 生成和组卷结果不含回退题或 placeholder。

## 7. 请求 ID 与缓存

- 后端所有 HTTP 响应返回 `X-Request-ID`；
- 前端每次请求主动传 `X-Request-ID`；
- 请求失败时，前端在错误信息后追加 `request_id`；
- 浏览器网络错误同样补充本次请求的 `request_id`；
- `/api/question/validate`、`/api/question/calibrate`、`/api/quality/report*` 已接入 LRU 缓存；
- 指标页提供“预热缓存”按钮，默认预热 10 道非回退题；
- `use_cache=false` 可绕过单次缓存。

本轮相关回归测试：42 项通过；前端 JavaScript 语法检查通过。

## 8. 可选缺口知识点补充批次

`week4——v2.zip` 新增的 5 道 `optional_gap_kp_supplement` 已核验：

- 覆盖 KP-100 / 101 / 102 / 109 / 110；
- 全部 `is_placeholder=true`；
- 答案 A2 / B1 / C1 / D1；
- 验证状态 valid 5/5；审核状态 valid 4 / pending_review 1；
- 独立存放在可选目录，不混入 116 道主批次，也不进入当前默认 184 题和指标统计。

是否纳入该批次由 HJY 决定。详细核验见 `reports/week4/cxj_optional_gap_kp_supplement_check_v1.md`。

## 9. 第四周最终包复核

`week4_final_2026-12-14.zip` 的 `SHA256SUMS.txt` 已核验，25 个文件全部通过。

- `/api/paper/compose` 请求已支持可选 `seed` / `paper_id`，`data` 严格返回 `ExamPaper`；
- 固定题目池和 `seed` 时选题结果可复现；
- 指标页已接入最终版 `/api/metrics/dashboard`，渲染质量报告数、状态分布、组卷数和最近试卷；
- 交互式组卷页继续使用 `compose-preview`，保留约束报告、IRT 分布和实际/请求题量；
- 本轮不需要 `score_per_question`，严格 `ExamPaper` 不增加扩展字段；
- 全仓库回归测试：167 项通过；
- HTTP 冒烟：`paper-http-fixed`、4 题、严格 9 字段响应；dashboard 新增字段全部存在。

