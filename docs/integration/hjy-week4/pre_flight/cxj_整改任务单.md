# cxj 启动前整改任务单

负责人：陈星洁  
分支：`feature/cxj-frontend`  
目标：将前端题目列表、指标面板和图片展示统一到 300 题正式数据源。

## 1. 任务背景

当前 `app/question_bank.py` 仍读取旧文件：

```text
data/frozen/408/408_questions_v2_4_1.jsonl
```

`app/question_metrics.py` 读取：

```text
data/frozen/408/generated_questions/
```

这两个都不是当前冻结基线目录。

## 2. 必改项

### P0-1：切换题目列表

修改 `app/question_bank.py`：

```python
QUESTION_FILE = FROZEN_DIR / question_bank_v3 / 408_question_bank_v3.jsonl
```

页面展示数量必须是 300。

### P0-2：切换指标路径

修改 `app/question_metrics.py`：

```python
METRICS_DIR = ROOT_DIR / data / frozen / 408 / question_bank_v3
QUESTION_CSV = METRICS_DIR / 408_question_bank_v3.csv
METRICS_CSV = METRICS_DIR / 408_generation_metrics_v3.csv
```

### P0-3：统一字段映射

列表页至少展示：

```text
question_id
subject
question_type
stem
difficulty_level
bloom_level
primary_kp_name
validation_status
```

详情页展示：

```text
options
answer
analysis
primary_kp_id
misconception_tag_id
source_type
generation_status
validation_status
images
generation_trace
```

### P0-4：图片展示

图片按题库 `images` 字段解析，根目录为：

```text
data/frozen/408/images/
```

规则：

1. 图片存在则展示。
2. 图片缺失显示“图片缺失”，不能让整题崩溃。
3. SVG 优先使用 PNG 预览或浏览器稳定渲染方案。

### P0-5：状态展示

至少区分：

| 状态 | 展示 |
|---|---|
| `passed` | 绿色 |
| `pending` | 黄色 |
| `candidate` | 灰色 |
| `rejected` | 红色 |

## 3. 交付物

| 文件 | 说明 |
|---|---|
| `app/question_bank.py` | 题目列表切换 300 题库 |
| `app/question_metrics.py` | 指标面板切换正确路径 |
| `reports/week4/frontend_data_source_check.md` | 记录旧路径、新路径和验证截图 |
| `reports/week4/frontend_checklist_v2.md` | 前端整改验收清单 |

## 4. 验收标准

1. 题目列表数量为 300。
2. 指标面板读取 `question_bank_v3/`。
3. 至少打开 10 道有图题，图片不导致页面崩溃。
4. 至少打开 10 道生成题，知识点、难度、Bloom 和标签不空白。
5. 记录旧路径和新路径，不能只口头确认。

## 5. DDL

| 时间 | 任务 |
|---|---|
| 12/09 | 修改题库路径和指标路径 |
| 12/10 上午 | 跑通 300 题列表 |
| 12/10 下午 | 检查字段映射和图片展示 |
| 12/10 晚上 | 输出前端整改清单 |
| 12/10 晚上 | 通过后才开始指标扩展 Demo |
