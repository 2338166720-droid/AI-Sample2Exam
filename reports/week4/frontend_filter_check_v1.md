# 前端过滤检查报告 v1

- 检查日期：2026-12-10
- 分支：`feature/cxj-week4`
- 正式数据源：`data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl`
- 完整基线：300 题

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

指标面板不跟随前端过滤，仍统计完整 300 题：

```text
total_questions = 300
validation_pass_rate = 1.0
knowledge_point_coverage = 110
source_type_distribution = {
  seed: 100,
  kg_rag_generated: 84,
  kg_rag_deterministic_fallback: 116
}

warning_count = 0
notice_count = 100  # draft_tag，已知基线提示，不计失败
placeholder_count = 116
```

## 4. 旧数据源检查

- 应用运行代码不再读取 `408_questions_v2_4_1.jsonl`；
- 正式主列表不再读取旧的 `generated_questions/408_question_bank_v3.csv`；
- 旧版 `408_question_bank_v3_dyh_mc_compatible.json` 已从正式数据目录移除；
- 历史说明文档中仍保留旧路径引用，仅用于追溯，不参与运行；
- 图片本轮豁免，正式 300 题 `images` 为空，不读取旧 846 题库补图。

## 5. 验证

自动化检查覆盖：

- 默认列表 184；
- `include_fallback=true` 返回 300；
- 回退题筛选项返回 116；
- `is_placeholder=true` 返回 116；
- 指标接口返回 300；
- 生成和组卷结果不含回退题或 placeholder。

## 6. 请求 ID 与缓存

- 后端所有 HTTP 响应返回 `X-Request-ID`；
- 前端每次请求主动传 `X-Request-ID`；
- 请求失败时，前端在错误信息后追加 `request_id`；
- `/api/question/validate`、`/api/question/calibrate`、`/api/quality/report*` 已接入 LRU 缓存；
- 指标页提供“预热缓存”按钮，默认预热 10 道非回退题；
- `use_cache=false` 可绕过单次缓存。

全仓库回归测试：106 项通过。

