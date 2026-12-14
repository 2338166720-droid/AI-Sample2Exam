# MVP P2.2 前端静态联调自检 v1

- 检查日期：2026-12-14
- 负责人：陈星洁
- 分支：`feature/mvp-wednesday`
- 起点提交：`be4297f`
- 任务：P2.2 前端静态联调

## 1. 输入与口径

| 项目 | 值 |
|---|---|
| MVP 题集 | `mvp_question_subset_v1.jsonl` |
| 题集 SHA256 | `5B790B11CCE3CA01F1C52F135AB31F500A685D5FB3663E884F35AC56196EF0BC` |
| P2/P3 交接文件 SHA256 | `E08C10D683FC47D7B0443AC9B8E757AF86173E3B9F0C8615E3B991BE2D244502` |
| 契约文件 SHA256 | `461342813F90B485FE62BCD932102CC5902ED246B99E9F3B8CB4D881FB34C9DF` |
| MVP 题量 | 60 |
| 占位题 | 0 |

前端题目页默认通过：

```text
GET /api/questions?mvp_only=true
```

读取 HJY 冻结的 60 道 MVP 题集。切换“184 道可用题”时不传 `mvp_only`，仍遵循原有
184 题口径。

## 2. 已完成内容

### 题目列表

- 默认展示 MVP 60 题；
- 分页仍为每页 20 题，共 3 页；
- 列表不返回答案和解析；
- 列表不展示 `is_placeholder=true` 的题。

### 题目详情

- 详情按 `question_id` 调用 `GET /api/questions/{question_id}`；
- 展示题干、四个选项、答案、解析、知识点、难度、Bloom、来源和验证状态；
- 题干、选项、答案、解析等字段缺失时显示明确占位文案，不导致页面崩溃。

### 筛选

已支持：

- 科目；
- 主知识点；
- 题型；
- 难度；
- Bloom；
- 年份；
- 验证状态；
- 图片状态；
- 关键词搜索。

`/api/questions/facets?mvp_only=true` 返回 60 题对应的分面统计。

### 异常兜底

- 空结果展示“没有符合当前 MVP 筛选条件的题目”；
- 接口失败沿用统一错误框并展示 `request_id`；
- 数组字段缺失时前端使用空数组降级；
- 详情字段缺失时显示“字段缺失”，不触发未捕获异常。

## 3. 数据自检

| 检查项 | 结果 |
|---|---:|
| MVP 总数 | 60 |
| 唯一 `question_id` | 60 |
| 占位题 | 0 |
| `validation_status=passed` | 60 |
| 数据结构 | 15 |
| 计算机组成原理 | 15 |
| 操作系统 | 15 |
| 计算机网络 | 15 |
| 难度 easy / medium / hard | 16 / 32 / 12 |
| Bloom remember / understand / apply / analyze | 2 / 23 / 25 / 10 |

## 4. 验证记录

### 自动化测试

```text
pytest tests/test_week2_api.py::test_mvp_question_subset_list_detail_and_filters
pytest tests/test_week2_api.py::test_main_question_bank_uses_300_baseline_contract
pytest tests/test_week2_api.py::test_facets_and_teacher_detail

3 passed
全仓库离线回归：167 passed
```

覆盖：

- 60 题总数；
- 无占位题；
- 字段完整性；
- 难度筛选 32 题；
- 学科 + Bloom 组合筛选；
- 空结果；
- 详情字段完整性；
- 原 184 / 300 口径不回归。

### 浏览器冒烟

使用无头 Edge 实际加载 `http://127.0.0.1:8016/app/#questions`：

| 检查项 | 结果 |
|---|---|
| 页面列表卡片 | 20（第一页） |
| 页面显示总数 | 60 |
| 详情按钮 | 20 |
| 占位题标记 | 0 |
| 难度筛选 | 存在 |
| Bloom 筛选 | 存在 |
| 知识点筛选 | 存在 |

## 5. 结论

P2.2 静态联调完成。当前页面能够稳定读取 60 道 MVP 冻结题，并具备列表、详情、
筛选和异常兜底能力。本轮未开始 P3，也未接入真实 LLM 生成。

## 6. 需要 HJY / DyH 配合的事项

### HJY

1. 将桌面交接文件 `mvp_p2_p3_handoff_v1.md` 补提交到
   `feature/mvp-wednesday`，当前提交 `3fad211` 中尚无该文件。
2. 在 P4 最终冻结前，在仓库根目录补充 `.gitattributes`：

   ```gitattributes
   *.jsonl -text
   ```

3. 提交 `.gitattributes` 后重新检出冻结 JSONL，确保 Windows 工作树保持 LF，
   再运行 `python utils/hjy-week4/audit_baseline.py`，确认
   `audit_passed=True`。
4. P4 冻结后通知 CxJ 最终题集版本，CxJ 再据此复核 P2.2 页面数据来源。

### DyH

1. P2.1 基线后的 `llm_smoke_test_v1.md` 与 `llm_latency_sample_v1.csv` 完成后，
   将缓存题字段口径同步给 CxJ。
2. P3 完成后提供：
   - `demo_llm_generation_cache_v1.jsonl`
   - `demo_llm_generation_trace_v1.jsonl`
   - `llm_failure_samples_v1.jsonl`
3. P3 缓存题不得包含 `is_placeholder=true`，字段保持 P1 契约不变；
   CxJ 在 P5/P6 接入时直接复用同一字段口径。
