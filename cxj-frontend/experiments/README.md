# 第四周及后续实验工具

本目录用于提前搭建消融实验和 A/B 卷一致性校验框架。胡金燕中后期给出正式实验设计后，直接替换配置中的样本量和变量说明，不需要改动分析脚本结构。

## 消融实验

四组固定为：

1. `no_blueprint`：无蓝图；
2. `no_validation`：无验证；
3. `no_kg`：无知识图谱；
4. `no_misconception_tag`：无误解标签。

输入格式见 `ablation_input_schema.json`。汇总：

```powershell
..\..\.venv\Scripts\python.exe ..\scripts\evaluate_ablation.py runs.jsonl --output ablation_summary_v1.csv
```

当前配置要求每组至少 20 条，正式实验前由胡金燕确认。

## A/B 卷一致性

先从工作台分别下载两套试卷的 JSON 文件，然后运行：

```powershell
..\..\.venv\Scripts\python.exe ..\scripts\check_ab_consistency.py paper_a.json paper_b.json
```

默认检查：

- 题量和总分一致；
- 四科分布最大偏差不超过 0.05；
- 题型分布最大偏差不超过 0.05；
- 难度分布最大偏差不超过 0.05；
- 知识点覆盖相似度不低于 0.80；
- 题目重合率不高于 0.50。

脚本输出每项检查值、通过状态和两套卷的结构摘要。退出码为 0 表示全部通过，1 表示存在不一致。

