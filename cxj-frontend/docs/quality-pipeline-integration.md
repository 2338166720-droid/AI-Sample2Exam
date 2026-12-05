# 第三周交付对接说明 — 致陈星洁

- 交付人：邓誉华（dyh）
- 分支：`feature/dyh-llm`
- 交付时间：2026-12-05
- 用途：组卷模块直接使用 IRT 难度参数做难度分布约束；前端审核页面直接对接质量流水线接口；指标面板统一统计口径。

---

## 1. IRT 难度参数数据结构 + 批量校准接口（步骤 4）

### 1.1 难度参数 `DifficultyParams`（完整字段）

```json
{
  "question_id": "Q1",
  "difficulty_value": 0.19,      // 难度 b，范围 [-3, 3]，越大越难
  "discrimination": 1.32,        // 区分度 a，范围 [0, 2]，越大区分能力越强
  "guess_prob": 0.25,            // 猜测概率 c（四选一 = 0.25）
  "predict_accuracy": 0.86,      // 预测正确率 0~1（模型拟合精度）
  "calibrate_method": "girth_2pl"  // 校准方法：girth_2pl / moment_estimation_2pl
}
```

### 1.2 批量校准接口

```
POST /api/question/calibrate
请求体：
{
  "questions": [ ...MCQuestion... ],   // 一道或多道题
  "method": "simulated_student_irt"    // 可选，默认值
}
```

返回 `BaseResponse`，`data` 为 `List[DifficultyParams]`（与 `questions` 顺序一一对应）。

### 1.3 难度等级映射（对接组卷 `difficulty_distribution`）

`DifficultyParams.difficulty_value`（连续 b 值）通过 `difficulty_to_level` 映射为组卷模块的字符串等级：

| b 值范围 | 难度等级 | 组卷键名 |
|---|---|---|
| b < -0.5 | easy | `easy` |
| -0.5 ≤ b ≤ 0.5 | medium | `medium` |
| b > 0.5 | hard | `hard` |

```python
from core.irt_calibrator import IRTCalibrator
IRTCalibrator.difficulty_to_level(0.19)      # -> DifficultyLevel.MEDIUM（"medium"）
IRTCalibrator.normalize_difficulty(0.19)     # -> 0.53（b∈[-3,3] 归一化到 0~1）
```

> `difficulty_to_level` 输出值与组卷 `difficulty_distribution`（`{"easy":0.3,"medium":0.5,"hard":0.2}`）的键名完全一致，组卷时无需二次转换。

---

## 2. 人工审核队列标准字段 + 质量流水线接口（步骤 5）

### 2.1 质量报告字段定义（前端直接渲染）

```
POST /api/quality/report        单题
POST /api/quality/report/batch  批量
```

返回 `BaseResponse`，`data` 为质量报告（批量接口为列表）：

```json
{
  "question_id": "Q1",
  "review_status": "pending_review",
  "combined_confidence": 0.55,
  "validation_report": { "...ValidationReport..." },
  "difficulty_params": { "...DifficultyParams..." } | null,
  "fail_reasons": ["知识点「默认知识点」不在知识库内（最佳匹配度 0.0）"],
  "pipeline_steps": ["validation", "calibration"]
}
```

### 2.2 审核状态 `review_status`

| 值 | 含义 | 进入校准 |
|---|---|---|
| `passed` | 验证通过 + 综合置信度 ≥ 0.6 | 是 |
| `pending_review` | 验证通过 + 综合置信度 < 0.6，待人工审核 | 是 |
| `failed` | 验证不通过，直接返回失败原因 | 否 |

> 与现有人工审核决定 `approve/reject/return` 的关系：`pending_review` 是**系统自动预标记**（人工审核前的状态），人工审核后仍走 `POST /api/questions/{id}/review` 落 `approve/reject/return`。

### 2.3 综合置信度计算口径

```
综合置信度 = 0.5 × 验证置信度 + 0.5 × 校准置信度
- 验证置信度 = ValidationReport.confidence_score（= 1 - 0.2 × 失败维度数，限制 0~1）
- 校准置信度 = DifficultyParams.discrimination / 2（区分度归一化，限制 0~1）
阈值：0.6（低于则 pending_review）
```

---

## 3. 验证失败原因统计规则 + 实验指标计算口径（步骤 6）

### 3.1 失败原因分类（`fail_categories`，键 → 计数）

| 分类键 | 含义 |
|---|---|
| `schema` | Schema/格式错误 |
| `answer_consistency` | 答案不一致 |
| `option_conflict` | 选项冲突 |
| `knowledge_match` | 知识点不在库内 |
| `semantic_duplicate` | 语义重复 |
| `analysis` | 缺答案解析 |

### 3.2 实验指标统一计算口径

| 指标 | 口径 |
|---|---|
| 验证通过率 | `验证通过题数(is_valid=True) / 总题数` |
| 难度分布 | 按 `difficulty_to_level(difficulty_value)` 统计 easy/medium/hard 占比 |
| 知识点覆盖 | 覆盖的知识点 `kp_id` 去重数 / 110（锁定词表总数） |
| 审核状态分布 | `passed / pending_review / failed` 三态计数 |
| 编程题通过率 | `passed_count / total_count`（CodeExecutor 返回） |
| 综合置信度均值 | `mean(combined_confidence)` |

> 上述字段（`fail_categories`、`difficulty_value`、`review_status`、`combined_confidence`、`knowledge_match`）已全部存在于接口返回中，前端指标面板无需后端二次补字段；若你后续还有面板维度的新增需求，直接告诉我补。

---

## 4. 验证-校准全链路 Demo + 接口文档（步骤 6，全体共用）

### 4.1 全链路流水线

```python
from core.quality_pipeline import QualityPipeline
report = QualityPipeline.process_single_question(question)   # 单题
reports = QualityPipeline.batch_process(questions)            # 批量
```

### 4.2 对外接口清单

| 接口 | 方法 | 用途 |
|---|---|---|
| `/api/quality/report` | POST | 单题质量报告 |
| `/api/quality/report/batch` | POST | 批量质量报告 |
| `/api/question/calibrate` | POST | IRT 批量难度校准 |
| `/api/question/validate` | POST | 多维度自动验证 |

完整接口契约见 `docs/api_spec.md`（含统一返回格式 `BaseResponse`、错误码规范、质量报告字段说明）。

### 4.3 联调自测结论

- 批量 3 题（easy/medium/hard）全部通过，girth 2PL 校准出单调难度（easy b=-2.4 < medium -0.2 < hard 0.78）。
- 相似题、非法知识点题被正确拦截（`semantic_duplicate` / `knowledge_match` 失败）。
- 全链路日志完整，可直接用于周五联调。

---

## 附：本周期交付文件索引

| 文件 | 说明 |
|---|---|
| `core/irt_calibrator.py` | IRT 2PL 校准器（难度/区分度/等级映射/归一化） |
| `core/quality_pipeline.py` | 验证-校准串联流水线 + 审核标记 |
| `core/simulated_student.py` | 分层模拟学生作答引擎 |
| `app/main.py` | 质量报告/校准/验证接口 |
| `docs/api_spec.md` | 接口规范文档 |
