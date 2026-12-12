"""实验指标统计工具。

标准化实验指标计算，统一失败原因分类口径（6 大类），自动统计验证通过率、失败类型占比、
知识点覆盖率、难度分布、区分度分布、平均置信度等核心指标；输出结构化字典直接对接前端
指标面板，并支持生成 Markdown 报告与 JSON 落盘。
"""
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from core.knowledge_points import KP_BY_ID, KP_BY_NAME
from core.schemas import DifficultyLevel, DifficultyParams, MCQuestion, ValidationReport
from core.validator import CATEGORY_TO_LABEL, FAILURE_CATEGORIES


class ExperimentMetrics:
    """实验指标统计器（类方法形式，无需实例化）。"""

    # 区分度分布分桶阈值
    DISCRIMINATION_LOW = 0.5
    DISCRIMINATION_HIGH = 1.0
    # 典型失败样例最大条数
    MAX_FAILURE_SAMPLES = 10

    @classmethod
    def calculate_batch_metrics(
        cls,
        questions: List[MCQuestion] | Iterable[dict[str, Any]],
        validation_reports: Optional[List[ValidationReport]] = None,
        difficulty_params: Optional[List[DifficultyParams]] = None,
    ) -> Dict[str, Any]:
        """批量计算全量实验指标。

        :param questions: 题目列表
        :param validation_reports: 验证报告列表（与 questions 一一对应）
        :param difficulty_params: 可选，IRT 难度参数列表（与 questions 一一对应），用于区分度分布
        :return: 结构化指标字典（JSON 可序列化），含 overall / fail_category_distribution /
                 knowledge_coverage / difficulty_distribution / discrimination_distribution /
                 failure_samples
        """
        if validation_reports is None:
            return cls._calculate_row_metrics(questions)
        n = len(questions)

        # 1. overall：通过率 + 平均置信度
        passed = sum(1 for r in validation_reports if r.is_valid)
        pass_rate = round(passed / n, 4) if n else 0.0
        avg_confidence = (
            round(sum(r.confidence_score for r in validation_reports) / n, 4) if n else 0.0
        )

        # 2. fail_category_distribution：失败类型映射到 6 大类，统计数量与占比
        failure_counter: Counter = Counter()
        for r in validation_reports:
            for cat, cnt in (r.fail_categories or {}).items():
                label = CATEGORY_TO_LABEL.get(cat, cat)
                failure_counter[label] += cnt
        total_failures = sum(failure_counter.values())
        fail_category_distribution: Dict[str, Dict[str, float]] = {}
        for label in FAILURE_CATEGORIES:
            count = failure_counter.get(label, 0)
            fail_category_distribution[label] = {
                "count": count,
                "ratio": round(count / total_failures, 4) if total_failures else 0.0,
            }

        # 3. knowledge_coverage：知识点覆盖（primary_kp_id 优先，否则按名称反查）
        covered = set()
        for q in questions:
            kp_id = q.primary_kp_id or KP_BY_NAME.get(q.knowledge_point, "")
            if kp_id:
                covered.add(kp_id)
        total_kp = len(KP_BY_ID)
        knowledge_coverage = {
            "covered": len(covered),
            "total": total_kp,
            "coverage_rate": round(len(covered) / total_kp, 4) if total_kp else 0.0,
        }

        # 4. difficulty_distribution：难度等级分布（easy/medium/hard）
        difficulty_distribution = Counter()
        for q in questions:
            difficulty_distribution[q.difficulty.value] += 1

        # 5. discrimination_distribution：区分度分布（low/medium/high）
        discrimination_distribution = {"low": 0, "medium": 0, "high": 0}
        if difficulty_params:
            for p in difficulty_params:
                a = p.discrimination
                if a < cls.DISCRIMINATION_LOW:
                    discrimination_distribution["low"] += 1
                elif a >= cls.DISCRIMINATION_HIGH:
                    discrimination_distribution["high"] += 1
                else:
                    discrimination_distribution["medium"] += 1

        # 6. failure_samples：典型失败样例（前 N 条）
        failure_samples: List[Dict[str, Any]] = []
        for q, r in zip(questions, validation_reports):
            if r.is_valid or len(failure_samples) >= cls.MAX_FAILURE_SAMPLES:
                continue
            first_cat = next(iter(r.fail_categories), "") if r.fail_categories else ""
            failure_samples.append(
                {
                    "question_id": q.question_id or "temp",
                    "fail_category": CATEGORY_TO_LABEL.get(first_cat, first_cat),
                    "reasons": r.fail_reasons,
                }
            )

        return {
            "overall": {
                "total": n,
                "passed": passed,
                "pass_rate": pass_rate,
                "avg_confidence": avg_confidence,
            },
            "fail_category_distribution": fail_category_distribution,
            # 兼容前端/队友文档中的历史命名，内容与 fail_category_distribution 一致
            "failure_distribution": fail_category_distribution,
            "knowledge_coverage": knowledge_coverage,
            "difficulty_distribution": dict(difficulty_distribution),
            "discrimination_distribution": discrimination_distribution,
            "failure_samples": failure_samples,
        }

    @staticmethod
    def _calculate_row_metrics(results: Iterable[dict[str, Any]]) -> dict[str, Any]:
        """兼容以现成统计行调用 ExperimentMetrics 的前端聚合接口。"""
        rows = list(results)
        total = len(rows)
        passed = sum(
            bool(
                row.get("is_valid")
                if row.get("is_valid") is not None
                else row.get("review_status") == "valid"
            )
            for row in rows
        )
        confidences = [
            float(row.get("confidence_score", row.get("combined_confidence", 0.0)) or 0.0)
            for row in rows
        ]
        failure_counts = Counter()
        failure_samples = []
        for row in rows:
            categories = row.get("fail_categories") or {}
            for category, count in categories.items():
                if category in FAILURE_CATEGORIES:
                    failure_counts[category] += int(count)
            if categories:
                failure_samples.append(
                    {
                        "question_id": row.get("question_id"),
                        "fail_category": next(iter(categories)),
                        "reasons": row.get("fail_reasons") or [],
                    }
                )
        kp_ids = {
            row.get("primary_kp_id")
            or row.get("knowledge_point_id")
            or row.get("knowledge_point")
            for row in rows
            if row.get("primary_kp_id")
            or row.get("knowledge_point_id")
            or row.get("knowledge_point")
        }
        difficulty = Counter(
            row.get("difficulty_level") or row.get("difficulty") or "unlabeled"
            for row in rows
        )
        discrimination = Counter(
            row.get("discrimination_level")
            or ExperimentMetrics._row_discrimination_level(row.get("discrimination"))
            for row in rows
        )
        total_failures = sum(failure_counts.values())
        ratio = lambda count, denominator: round(count / denominator, 4) if denominator else 0.0
        return {
            "overall": {
                "total": total,
                "passed": passed,
                "pass_rate": ratio(passed, total),
                "avg_confidence": round(sum(confidences) / total, 4) if total else 0.0,
            },
            "failure_distribution": {
                category: {
                    "count": failure_counts.get(category, 0),
                    "ratio": ratio(failure_counts.get(category, 0), total_failures),
                }
                for category in FAILURE_CATEGORIES
            },
            "knowledge_coverage": {
                "covered": len(kp_ids),
                "total": 110,
                "coverage_rate": ratio(len(kp_ids), 110),
            },
            "difficulty_distribution": {
                key: difficulty.get(key, 0)
                for key in ("easy", "medium", "hard", "unlabeled")
            },
            "discrimination_distribution": {
                key: discrimination.get(key, 0)
                for key in ("low", "medium", "high")
            },
            "failure_samples": failure_samples,
        }

    @staticmethod
    def _row_discrimination_level(value: Any) -> str:
        if value is None:
            return "unknown"
        number = float(value)
        if number < 0.8:
            return "low"
        if number < 1.4:
            return "medium"
        return "high"

    @classmethod
    def group_by_dimension(cls, data: List[MCQuestion], dimension: str) -> Dict[str, int]:
        """按指定维度分组统计题目数量。

        :param dimension: knowledge_point / difficulty / question_type / subject / source_type
        """
        counter: Counter = Counter()
        for q in data:
            if dimension == "difficulty":
                key = q.difficulty.value
            elif dimension == "question_type":
                key = q.question_type.value
            else:
                key = getattr(q, dimension, None)
            counter[str(key)] += 1
        return dict(counter)

    @classmethod
    def generate_markdown_report(cls, metrics: Dict[str, Any]) -> str:
        """将指标统计结果渲染为结构化 Markdown 报告（5 个固定模块）。"""
        overall = metrics.get("overall", {})
        failure = metrics.get("fail_category_distribution", {})
        knowledge = metrics.get("knowledge_coverage", {})
        difficulty = metrics.get("difficulty_distribution", {})
        samples = metrics.get("failure_samples", [])

        lines: List[str] = []
        lines.append("# 实验指标统计报告")
        lines.append("")

        # 1. 整体概览
        lines.append("## 整体概览")
        lines.append("")
        lines.append(f"- 题目总数：{overall.get('total', 0)}")
        lines.append(f"- 验证通过：{overall.get('passed', 0)}")
        lines.append(f"- 验证通过率：{cls._pct(overall.get('pass_rate', 0.0))}")
        lines.append(f"- 平均置信度：{overall.get('avg_confidence', 0.0)}")
        lines.append("")

        # 2. 失败原因分布
        lines.append("## 失败原因分布")
        lines.append("")
        lines.append("| 失败类型 | 数量 | 占比 |")
        lines.append("| --- | ---: | ---: |")
        for label in FAILURE_CATEGORIES:
            item = failure.get(label, {"count": 0, "ratio": 0.0})
            lines.append(f"| {label} | {item.get('count', 0)} | {cls._pct(item.get('ratio', 0.0))} |")
        lines.append("")

        # 3. 难度分布
        lines.append("## 难度分布")
        lines.append("")
        for level in ("easy", "medium", "hard"):
            lines.append(f"- {level}：{difficulty.get(level, 0)}")
        lines.append("")

        # 4. 知识点覆盖
        lines.append("## 知识点覆盖")
        lines.append("")
        lines.append(
            f"- 覆盖知识点：{knowledge.get('covered', 0)} / {knowledge.get('total', 0)}"
        )
        lines.append(f"- 覆盖率：{cls._pct(knowledge.get('coverage_rate', 0.0))}")
        lines.append("")

        # 5. 典型失败样例
        lines.append("## 典型失败样例")
        lines.append("")
        if samples:
            for s in samples:
                reasons = "；".join(s.get("reasons", []))
                lines.append(
                    f"- **{s.get('question_id', '')}** [{s.get('fail_category', '')}]：{reasons}"
                )
        else:
            lines.append("- 无失败样例")
        lines.append("")

        return "\n".join(lines)

    @staticmethod
    def to_json(metrics: Dict[str, Any]) -> str:
        """将指标字典序列化为 JSON 字符串（便于落盘）。"""
        return json.dumps(metrics, ensure_ascii=False, indent=2)

    @staticmethod
    def _pct(ratio: float) -> str:
        """将 0~1 比例格式化为百分比字符串。"""
        return f"{ratio * 100:.2f}%"
