# MVP Baseline Decision v1

更新时间：2026-12-14  
负责人：HJY  
状态：P0 基准确认

## 1. 决策结论

1. MVP 统一使用 **184 道可用题**作为题库口径。
2. MVP 不展示、不导出、不使用 `is_placeholder=true` 的题目。
3. MVP 不把 116 道占位题纳入演示数据。
4. 数据字段冲突由 **HJY 最终仲裁**。
5. DyH 与 CxJ 在 HJY 冻结字段契约前，不得自行变更字段。

## 2. 集成分支

统一从以下分支继续：

```text
origin/feature/cxj-week4
```

本次已创建工作分支：

```text
feature/mvp-wednesday
```

选择原因：

1. 该分支包含当前较完整的后端与前端集成内容。
2. 相比 `feature/hjy-data` 更接近可运行系统。
3. 相比 `feature/dyh-llm` 更适合作为 MVP 集成起点。
4. 后续 DyH 的 LLM 相关改动再按需合入本分支。

## 3. 数据口径

当前基线文件：

```text
data/frozen/408/v3.3_unified_baseline_release/408_question_bank_v3.jsonl
```

当前统计：

| 口径 | 数量 |
|---|---:|
| 总题量 | 300 |
| 占位题 | 116 |
| 可用题 | 184 |

可用题构成：

| 来源 | 数量 |
|---|---:|
| seed | 100 |
| kg_rag_generated | 84 |

## 4. 占位题过滤规则

所有 MVP 链路必须满足：

```text
is_placeholder=true 的题不得进入题目列表、详情、组卷、导出
```

涉及位置：

1. 后端题目查询。
2. 后端组卷。
3. 前端题目列表。
4. 前端题目详情。
5. 试卷导出。
6. 指标展示。

## 5. 后续契约文件

HJY 将在 P1 输出统一契约：

```text
docs/integration/hjy-week4/mvp/mvp_contract_hjy_to_dyh_cxj_v1.md
```

该文件将作为 DyH 与 CxJ 的共同依据。

## 6. 责任边界

### HJY

1. 冻结 MVP 数据。
2. 冻结字段契约。
3. 仲裁字段冲突。
4. 巡检占位题过滤。

### DyH

1. 打通 LLM 生成链路。
2. 预生成缓存题。
3. 接入 `/api/generation/request`。
4. 提供失败兜底。

### CxJ

1. 完成前端展示。
2. 完成筛选。
3. 完成组卷预览。
4. 完成导出。
5. 做异常兜底。

## 7. 完成确认

| 检查项 | 状态 |
|---|---|
| 集成分支确认 | completed |
| MVP 口径确认 | completed |
| 占位题过滤口径确认 | completed |
| 字段仲裁人确认 | completed |
| 契约文件位置确认 | completed |

P0 通过。
