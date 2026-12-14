# 第四周前端展示检查清单 v1

- 检查日期：2026-12-13
- 对应 DDL：2026-12-10
- 页面入口：`http://127.0.0.1:8000/app/`
- 检查范围：现有 300 题冻结生成题库、分页筛选、详情和基础指标。
- 数据版本：胡金燕 `data/frozen/408/question_bank_v3/` 最新版。

## 1. 生成题库

| 检查项 | 页面 / 接口 | 结果 | 说明 |
|---|---|---|---|
| 300 题总量 | `#generated-bank` / `GET /api/generated-questions` | 通过 | 接口返回总数 300 |
| 分页 | 同左 | 通过 | 默认每页 20 题，共 15 页 |
| 科目筛选 | `GET /api/generated-questions?subject=...` | 通过 | 使用冻结题库科目字段 |
| 来源筛选 | `source_type` | 通过 | seed 100、KG-RAG 生成 84、规则回退 116 |
| 验证状态 | `validation_status` | 通过 | 当前 300 题均为 passed |
| 关键词搜索 | `search` | 通过 | 检索题干、主知识点和误解标签 |
| 列表隐藏答案 | 列表接口 | 通过 | 列表只返回题干预览，不返回答案和解析 |
| 详情展示 | `GET /api/generated-questions/{id}` | 通过 | 返回全文、四个选项、答案和解析 |

## 2. 指标展示

| 检查项 | 页面 / 接口 | 结果 |
|---|---|---|
| 300 题质量摘要 | `#metrics` / `GET /api/metrics/questions/summary` | 通过 |
| 300 / 184 双口径 | `#metrics` / summary + experiment + generated-questions | 通过 |
| 难度、科目、Bloom、答案分布 | 同左 | 通过 |
| 当前题量与来源统计 | `#generated-bank` 顶部指标 | 通过 |
| 指标导出 | 前端基于稳定指标接口生成 CSV | 通过 |

## 3. 完整页面链路

| 流程 | 结果 | 备注 |
|---|---|---|
| 样例卷上传 | 通过 | PDF/DOCX 保存；自动结构化解析未接通 |
| 题目列表与详情 | 通过 | 使用 300 题正式冻结题库 |
| 人工审核 | 通过 | 通过、退回、拒绝及历史记录 |
| 组卷预览 | 通过 | 四科、题型、难度、知识覆盖约束 |
| Word / JSON 导出 | 通过 | 自动测试验证文件可解析 |
| 匿名整卷盲评 | 通过 | 记录评分并更新阶段指标 |

## 4. 数据字段检查

- 300 题原始题型混用 `单选题` 与 `single_choice`，前端统一显示为“单选题”，源数据仍保留原值。
- 100 道种子题数据已有难度和 Bloom，但当前按 DyH v3 交接口径暂显示 `unlabeled`，等待 HJY 确认后启用。
- 生成题库详情只使用题目数据，不暴露外部来源网址。
- 新 300 题基线没有图片引用；旧 846 题中的图片资源仍保留，但不会混入正式 300 题展示。
- 正式数据只读取 `408_question_bank_v3.jsonl` / CSV；旧版 `multiple_choice` 兼容 JSON 已弃用，不作为本轮输入。

## 5. 自动化证据

```text
tests/test_week2_api.py
tests/test_week4_experiment_tools.py
```

合并 DyH 稳定性和测试后，全仓库回归测试共 166 项通过。界面正式展示前仍需按 `frontend_e2e_demo.md` 做一次人工点击验收。

