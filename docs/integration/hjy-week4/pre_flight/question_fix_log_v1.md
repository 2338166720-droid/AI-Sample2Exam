# Validator 样例复核后题目修复记录 v1

> 历史记录说明：本文记录的是第一轮 9 条优先修复题。
> 当前统一基线 `v3.3_unified_baseline` 已把 116 道确定性回退题全部标记为 `is_placeholder=true`，因此下文中的 9 条只是子集。

修复日期：2026-12-09  
负责人：HJY  
执行脚本：`utils/hjy-week4/fix_reviewed_questions.py`

## 修复原则

- 不删除题目，不重写 300 题库。
- 9 条低质量回退题只标记为占位题，保留接口联调数据规模。
- `R010` 只修正解析中与答案矛盾的表述。
- `R029` 只移除解析中对不存在图片的悬空引用。

## 修复明细

| Review ID | Question ID | 处理方式 | 修改前问题 | 修改后状态 |
| --- | --- | --- | --- | --- |
| R006 | GEN-408-V3F-003-KP-003 | 标记占位题 | 干扰项与单链表知识点无实质关联 | `is_placeholder=true` |
| R013 | GEN-408-V3F-059-KP-053 | 标记占位题 | 误解标签为机械拼接标签 | `is_placeholder=true` |
| R014 | GEN-408-V3F-077-KP-071 | 标记占位题 | 误解标签为机械拼接标签 | `is_placeholder=true` |
| R015 | GEN-408-V3F-002-KP-002 | 标记占位题 | 误解标签为机械拼接标签 | `is_placeholder=true` |
| R016 | GEN-408-V3F-016-KP-016 | 标记占位题 | 标签语义错误且题目质量不足 | `is_placeholder=true` |
| R017 | GEN-408-V3F-030-KP-027 | 标记占位题 | 误解标签为机械拼接标签 | `is_placeholder=true` |
| R018 | GEN-408-V3F-046-KP-043 | 标记占位题 | 误解标签为机械拼接标签 | `is_placeholder=true` |
| R019 | GEN-408-V3F-095-KP-078 | 标记占位题 | 误解标签为机械拼接标签 | `is_placeholder=true` |
| R020 | GEN-408-V3F-105-KP-088 | 标记占位题 | 误解标签为机械拼接标签 | `is_placeholder=true` |
| R010 | GEN-408-V3-000041 | 修正解析 | 解析写“A 是发送窗口”，与正确答案 A 矛盾 | 改为“A 正确”，并逐项说明 B/C/D |
| R029 | 408-2019-002 | 修正悬空图片引用 | 解析使用“对于上图，我们发现”，但题目无图 | 改为“根据树转二叉树的规则” |

占位题统一使用：

```json
{
  "is_placeholder": true,
  "placeholder_reason": "validator_sample_review_v1 real_issue"
}
```

## 同步修改文件

- `data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl`
- `data/frozen/408/question_bank_v3/408_generated_questions_v3.jsonl`
- `data/frozen/408/question_bank_v3/408_generated_candidates_v3.jsonl`
- `data/frozen/408/question_bank_v3/408_question_bank_v3.csv`
- `data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json`
- `docs/integration/hjy-week4/pre_flight/validator_sample_action_items_v1.csv`

## 校验结果

| 检查项 | 结果 |
| --- | --- |
| 主库 JSONL 总题数 | 300 |
| 主库唯一 `question_id` | 300 |
| 主库 `validation_status=passed` | 300 |
| `is_placeholder=true`（第一轮） | 9 |
| CSV 总题数 | 300 |
| CSV 唯一 `question_id` | 300 |
| CSV `validation_status=passed` | 300 |
| CSV `is_placeholder=true`（第一轮） | 9 |
| 邓誉华兼容库总题数 | 300 |
| 邓誉华兼容库唯一 ID | 300 |
| `R010` 解析矛盾已移除 | 通过 |
| `R029` 悬空图片引用已移除 | 通过 |

## 后续约束

1. 前端、验证和演示流程默认应过滤 `is_placeholder=true` 的题目。
2. 后续重新生成题目时，不允许直接复用这 9 条占位题作为 few-shot 示例；当前基线下也不允许复用 116 道确定性回退题。
3. 邓誉华完成 validator 修复、陈星洁确认前端过滤后，再合并形成统一验收基线。
