# 第三周接口变化

## 新增接口

| 接口 | 方法 | 用途 |
|---|---|---|
| `/api/papers/personalized-preview` | POST | 按薄弱知识点权重生成个性化练习卷 |
| `/api/papers` | GET | 查询已生成试卷 |
| `/api/papers/{paper_id}` | GET | 查询试卷参数、题目与约束结果 |
| `/api/metrics/dashboard` | GET | 汇总验证、审核、组卷和资源指标 |

## 扩展字段

### `ComposeParameters`

| 字段 | 说明 |
|---|---|
| `personalization_weights` | `{kp_id: weight}`，0—1 |
| `only_approved` | 仅从教师已通过题目中组卷 |
| `question_pool_ids` | 显式限制题目池 |
| `blueprint_id` | 使用官方 Blueprint |

### `ComposeResult`

- `personalization_weights`：本次使用的权重；
- `pool_restriction`：`approved_only` 或 `explicit_question_pool`；
- `constraint_report`：题量、总分、四科、题型、知识覆盖和难度检查。

## 数据持久化

新增表：

```text
validation_runs
composed_papers
```

这两张表保存在：

```text
data/runtime/week2.sqlite3
```

运行数据被 `.gitignore` 排除，不进入 GitHub。

## 固定接口保持不变

第三周没有修改邓誉华固定接口路径或请求模型。扩展通过新增接口和扩展 `ComposeParameters` 完成。

## 待评审

1. 固定 `/api/paper/compose` 是否合并第三周扩展参数。
2. 是否需要真实学生薄弱点接口，替代前端手工权重。
3. 是否新增独立 `PaperDetail` 响应模型。
4. 验证记录是否进入正式实验数据库。
5. 个性化权重是否需要归一化和教师上限。
