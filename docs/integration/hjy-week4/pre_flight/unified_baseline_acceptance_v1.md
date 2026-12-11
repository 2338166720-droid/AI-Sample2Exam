# 统一基线确认书 v1

状态：**待三方结果回填**  
确认日期：待定  
负责人：HJY  
数据基线：`data/frozen/408/question_bank_v3/`
当前基线版本：`v3.3_unified_baseline`

## 结论

**暂不通过，不能恢复正式联调 / LLM 试点。**

本文件只有三方结果均为“通过”后，才能改为“通过”。

## 三方结果

| 角色 | 检查项 | 结果 | 证据 / 说明 |
| --- | --- | --- | --- |
| HJY | 数据基线自检 | 通过 | `hjy_independent_audit_v1.md` |
| HJY | 300 / 300 唯一 ID | 通过 | 300 |
| HJY | 300 / 300 `validation_status=passed` | 通过 | 300 |
| HJY | 116 条占位题标记一致 | 通过 | `is_placeholder=true` |
| HJY | 兼容题库 300 条且唯一 | 通过 | `408_question_bank_v3_dyh_mc_compatible.json` |
| DyH | `single_choice` 映射修复 | 待回填 | 待 DyH 提供 |
| DyH | `MCQuestion` 溯源字段补齐 | 待回填 | 待 DyH 提供 |
| DyH | 300 题重跑 validator | 待回填 | 待 DyH 提供 |
| DyH | validator 误报率明显下降 | 待回填 | 待 DyH 提供 |
| CxJ | 前端读取 `question_bank_v3` | 待回填 | 待 CxJ 提供 |
| CxJ | 前端展示 300 题 | 待回填 | 待 CxJ 提供 |
| CxJ | 指标面板路径正确 | 待回填 | 待 CxJ 提供 |
| CxJ | 前端过滤 `is_placeholder=true`，默认展示 184 题 | 待回填 | 待 CxJ 提供 |

## 回填标准

| 项目 | 通过标准 |
| --- | --- |
| DyH | 300 题全部重跑，`single_choice` 正确，`MCQuestion` 字段齐全，validator 误报率明显下降 |
| CxJ | 前端读取 `question_bank_v3`，展示 300 题，指标面板路径正确，占位题默认过滤 |
| HJY | 数据文件、ID、状态、占位标记、兼容库一致性通过 |

## 后续动作

1. DyH / CxJ 回填结果后，由 HJY 复核证据。
2. 三方结果均为通过后，将本文件状态改为“通过”。
3. 通过后才恢复 LLM 试点、指标面板和组卷任务。
