# 第二周三方接口对接总表

> 第四周更新：以 `week4-interface-lock.md` 和新目录 `data/frozen/408/question_bank_v3/` 为准；本文保留第二、三周历史记录。

更新日期：2026-11-29  
前端负责人：陈星洁  
GitHub 分支：`feature/cxj-week2`  
远程地址：<https://github.com/2338166720-droid/AI-Sample2Exam/tree/feature/cxj-week2>  
推送状态：已推送，尚未合并 `main`

## 1. 对接材料来源

### 邓誉华：后端与 Agent 契约

- 第二周对接文档：`第二周对接：邓——陈.docx`
- 仓库接口说明：`docs/api_spec.md`
- 请求/响应模型：`core/api_models.py`
- 统一数据结构：`core/schemas.py`
- FastAPI 路由：`app/main.py`

固定约定：

- 服务端口 `127.0.0.1:8000`；
- 5 个业务接口路径和签名不直接修改；
- 所有 HTTP 响应使用 `BaseResponse`：

```json
{
  "success": true,
  "data": {},
  "msg": "ok",
  "confidence": 0.92
}
```

### 胡金燕：题库、蓝图、误解标签与 RAG

- 集成说明：`docs/integration/hjy-week2/README.md`
- 解析字段：`01_样例卷解析字段清单.md`
- 知识点规范：`02_知识点命名规范与示例.md`
- 误解标签：`03_误解标签库结构与示例.md`
- 解析调用契约：`04_解析模块调用契约.md`
- Blueprint 映射：`05_BlueprintAdapter映射说明.md`
- 数据校验：`08–10` 报告

可用数据：

| 数据 | 数量 | 路径 |
|---|---:|---|
| 冻结主题库 | 846 | `data/frozen/408/408_questions_v2_4_1.jsonl` |
| 锁定知识点 | 110 | `data/frozen/408/408_knowledge_points_final_v1_locked.jsonl` |
| Gold v2 | 50 | `data/frozen/408/evaluation/408_gold_samples_v2_frozen_v1.jsonl` |
| 增强种子题 | 100 | `data/frozen/408/seed_questions/408_seed_questions_v1_enriched.jsonl` |
| 误解标签 | 110 | `data/frozen/408/misconception_tags/misconception_tags_v1.jsonl` |
| 试卷蓝图 | 89 | `data/frozen/408/blueprints/408_paper_blueprints_v1.json` |
| RAG 语料 | 100 | `data/frozen/408/rag/rag_corpus_v1.jsonl` |
| 前端 MC 示例 | 10 | `data/frozen/408/frontend_examples/mc_question_examples_v1.json` |

## 2. 固定接口与新增接口

### 2.1 邓誉华固定接口

| 路径 | 方法 | 请求/响应 | 当前状态 |
|---|---|---|---|
| `/health` | GET | `BaseResponse` | 已实现 |
| `/api/exam/parse` | POST | `ParseExamRequest → ExamBlueprint` | Agent 骨架已接通，真实文件解析待接入 |
| `/api/question/generate` | POST | `GenerateQuestionRequest → List[MCQuestion]` | QuestionAgent 骨架已接通 |
| `/api/question/validate` | POST | `ValidationReport` | ValidateAgent 已接通基础校验 |
| `/api/question/calibrate` | POST | `List[DifficultyParams]` | CalibrateAgent 骨架已接通 |
| `/api/paper/compose` | POST | `ComposePaperRequest → ExamPaper` | ComposeAgent 骨架已接通 |

### 2.2 第二周附加接口

| 路径 | 方法 | 用途 | 状态 |
|---|---|---|---|
| `/api/exams/upload` | POST | 保存 PDF/DOCX | 已实现 |
| `/api/questions` | GET | 题目分页筛选 | 已实现 |
| `/api/questions/facets` | GET | 科目、年份、知识点、误解标签筛选项 | 已实现 |
| `/api/questions/{id}` | GET | 教师题目详情 | 已实现 |
| `/api/reviews/pending` | GET | 待审核队列 | 已实现 |
| `/api/questions/{id}/review` | POST | 通过/拒绝/退回 | 已实现 |
| `/api/questions/{id}/review-history` | GET | 审核历史 | 已实现 |
| `/api/generation/request` | POST | 创建生成任务 | 已接 RAG |
| `/api/generation/{job_id}` | GET | 查询生成结果 | 已实现 |
| `/api/paper/compose-preview` | POST | 扩展组卷参数 | 已实现 |
| `/api/papers/export` | POST | 导出接口预留 | 已实现预留 |
| `/api/blueprints` | GET | 89 套官方蓝图 | 已实现 |
| `/api/rag/search` | GET | 100 条种子题 RAG | 已实现 |

## 3. 数据模型映射

### 3.1 题目

| 胡金燕字段 | 邓誉华 `MCQuestion` | 前端视图字段 | 状态 |
|---|---|---|---|
| `id` | `question_id` | `question_id` | 已对齐 |
| `stem_text` | `stem` | `stem_text/stem_preview` | 已对齐 |
| `options[]` | `Dict[str, str]` | `options[]` | 格式不同，已适配 |
| `answer` | `answer` | 仅教师详情 | 已隔离 |
| `knowledge_points[0].kp_name` | `knowledge_point` | 多知识点数组 | 单值兼容，多值保留 |
| `difficulty_level` | `difficulty` | `difficulty` | 种子题已对齐 |
| `bloom_level` | `bloom_level` | `bloom_level` | 种子题已对齐 |
| `misconception_tag` | `misconception_tag` | `misconception_tags[]` | 已对齐 |
| `explanation_text` | `analysis` | `explanation_text` | 已对齐 |
| `year/question_number/subject` | 无 | 列表字段 | 需要扩展视图 |
| `images/has_images` | 无 | 图片状态 | 需要扩展视图 |
| `review_status` | 无 | 审核状态 | 需要扩展视图 |

当前采用两套模型：

1. `MCQuestion`：保持邓誉华固定的出题 Agent 交换格式；
2. `QuestionListItem/QuestionDetail`：前端完整题库展示格式。

这样避免把年份、图片、多个知识点和审核状态私自塞进 `MCQuestion`。

### 3.2 试卷蓝图

| 需求 | 邓誉华 `ExamBlueprint` | 胡金燕 Blueprint | 前端 |
|---|---|---|---|
| 总分 | 有 | `exam_blueprint.total_score` | 可编辑 |
| 题量 | 有 | `question_count` | 可从蓝图自动填充 |
| 题型比例 | 有 | 有 | 可从蓝图自动填充 |
| 难度分布 | 有 | 有 | 可从蓝图自动填充 |
| 知识点范围 | 名称数组 | `knowledge_counts` | 按 ID 与名称使用 |
| 四科分布 | 无 | 年整卷数据可推导 | `subject_ratios` 扩展 |
| 各题型分值 | 无 | 无 | `score_per_type` 扩展 |
| 年份范围 | 无 | `year` | `year_from/year_to` |
| Blind Test 开关 | 无 | 默认排除 2026 | `include_blind_test` |

结论：固定 `ExamBlueprint` 适合 Agent 间最小交换，不能完整表达 408 整卷。当前通过 `compose-preview + blueprint_id` 扩展，不修改邓誉华固定签名。

### 3.3 误解标签

胡金燕结构：

```json
{
  "tag_id": "MIS-DS-006",
  "tag_name": "栈的定义与操作顺序/边界误判",
  "kp_id": "KP-006",
  "kp_name": "栈的定义与操作"
}
```

邓誉华 `MCQuestion.misconception_tag` 是单字符串。当前映射规则：

- Agent 接口传 `tag_name`；
- 完整视图同时保留 `tag_id` 和 `tag_name`；
- 生成筛选使用 `tag_id`；
- 不伪造不存在的标签。

## 4. 已对齐的业务链路

```text
上传样例卷
→ 保存本地文件
→ （解析 Agent 待接入）
→ 选择官方 Blueprint
→ 按知识点/误解标签/Bloom/难度检索 100 道增强种子题
→ TF-IDF RAG 排序
→ 返回候选题目
→ 教师查看全题并审核
→ 按蓝图/自定义参数组卷
→ 留出导出任务
```

### 当前验证结果

- 846 道主题库可浏览；
- 100 道种子题可生成；
- 110 个误解标签可筛选；
- 89 套蓝图可选择；
- RAG 查询“栈的定义与操作”Top 1 为 `KP-006`；
- 默认 408 蓝图可生成 47 题、150 分；
- 22 项接口、数据和 Agent 测试通过。

## 5. 仍需三方确认

| 问题 | 建议负责人 | 影响 |
|---|---|---|
| 固定 `/api/paper/compose` 是否升级为扩展参数模型 | 邓誉华、陈星洁 | 避免固定与预览两套长期并存 |
| `BaseResponse` 是否加入 `code/request_id` | 邓誉华 | 前端无法稳定区分 1001/2001/4001 |
| 综合/算法题是否建立独立 Pydantic 模型 | 邓誉华 | 当前 `MCQuestion` 无法表达开放答案 |
| 完整题目 Schema 是否从 delta 文档升级为可校验 JSON Schema | 胡金燕 | 数据校验仍依赖手工规则 |
| 图片资源 220 个引用如何交付 | 胡金燕/陈星洁 | 已安装并映射；部分 PNG 水印需清理 |
| 99 道种子题默认 `medium` 是否接受 | 胡金燕、邓誉华 | 难度分布目前无法充分验证 |
| 解析上传文件后如何返回 Blueprint | 邓誉华、胡金燕 | `/api/exams/upload` 与 `/api/exam/parse` 尚未串联 |
| 教师/学生角色权限 | 三人 | 当前仅适合本地开发 |

## 6. 当前边界

- 第二周改进已推送到 `feature/cxj-week2`，尚未合并 `main` 或创建 Pull Request。
- 生成是“种子题 + RAG 排序”演示，不是 LLM 生成。
- 文件上传只保存文件，没有真正解析。
- 导出只创建预留任务。
- 固定接口已接 Agent 骨架，但解析、出题、校准仍是模拟或基础算法。
- 图片资源已补齐，但仍需清理水印。
- 2026 Blind Test 默认不进入生成和组卷。
