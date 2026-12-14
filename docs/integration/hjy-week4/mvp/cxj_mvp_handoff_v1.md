# CxJ MVP Handoff v1

更新时间：2026-12-14  
接收人：CxJ  
发布人：HJY  
分支：`feature/mvp-wednesday`

## 1. 你负责的 MVP 链路

```text
/api/questions
/api/questions/facets
/api/generation/request
/api/paper/compose-preview
/api/papers/personalized-preview
/api/papers/{paper_id}/export
```

不要使用 `/api/question/generate` 作为 MVP 主链路。

## 2. 输入

1. `mvp_question_subset_v1.jsonl`
2. `mvp_input_examples_v1.json`
3. `mvp_contract_hjy_to_dyh_cxj_v1.md`

## 3. 你要完成

1. 题目列表、详情、筛选。
2. 过滤 `is_placeholder=true`。
3. 接入 `/api/generation/request`。
4. 接入组卷预览。
5. 接入个性化练习。
6. 接入导出 JSON / DOCX。
7. 完成空数据、超时、接口失败兜底。

## 4. 硬性约束

1. MVP 展示 60 道冻结题集或过滤后的可用题。
2. 不展示占位题。
3. 生成请求使用 `question_types=["单选题"]`。
4. 组卷请求使用中文题型 `"单选题"`。
5. 不修改 HJY 冻结字段。

## 5. 交付

```text
docs/integration/hjy-week4/mvp/mvp_frontend_handoff_cxj_to_team_v1.md
docs/integration/hjy-week4/mvp/frontend_mvp_checklist_v1.md
```
