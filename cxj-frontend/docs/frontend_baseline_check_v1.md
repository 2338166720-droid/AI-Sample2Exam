# 前端 v3.3 统一基线自检

- 检查日期：2026-12-12
- 数据分支：`feature/hjy-data`
- 冻结提交：`315327a`
- 交接提交：`7e9adc7`
- 前端分支：`feature/cxj-week4`

## 1. 基线审计

执行：

```powershell
python utils/hjy-week4/audit_baseline.py
```

结果：

```text
audit_passed=True
```

## 2. 数据口径

| 项目 | 结果 |
|---|---:|
| 接口/统计基线 | 300 |
| 默认可用题 | 184 |
| 占位题 | 116 |
| 种子题 | 100 |
| KG-RAG 生成题 | 84 |
| 知识点覆盖 | 110 |

分布：

- 难度：easy 87 / medium 135 / hard 78
- Bloom：remember 4 / understand 90 / apply 166 / analyze 40
- 答案：A 148 / B 68 / C 50 / D 34
- Warning：0
- Notice：0

## 3. 过滤检查

- 默认列表：184 题；
- `include_fallback=true`：300 题；
- `source_type=kg_rag_deterministic_fallback`：116 题；
- `is_placeholder=true`：116 题；
- 生成和组卷默认排除占位题；
- 指标面板仍统计 300 题。

## 4. 字段检查

- 100 道种子题均已补齐 `difficulty_level` 和 `bloom_level`；
- 300 题 `question_type` 统一为 `single_choice`；
- 前端把 `single_choice` 显示为“单选题”；
- 不再将种子题特判为 `unlabeled`；
- 正式页面不读取旧 846 题文件；
- 正式运行不依赖预生成兼容 JSON。

## 5. 验证

- 合并 DyH `9715d67` 后全仓库测试：166 项通过；
- 前端 JavaScript 语法检查通过；
- 主要报告：
  - `reports/week4/frontend_filter_check_v1.md`
  - `cxj-frontend/docs/frontend_data_source_check.md`
  - `cxj-frontend/docs/frontend_checklist_v2.md`

