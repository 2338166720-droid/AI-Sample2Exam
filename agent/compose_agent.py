"""组卷 Agent：按题型、难度和知识点约束从题目池生成 ExamPaper。"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from agent.base import BaseAgent
from core.api_models import ComposePaperRequest
from core.schemas import DifficultyLevel, ExamPaper, MCQuestion, QuestionType
from utils.logger import logger


class ComposeAgent(BaseAgent):
    """确定性约束组卷 Agent。

    选题顺序：题型配额 → 难度配额 → 知识点轮转 → 同题型补齐。
    题目池不足时返回实际题量，不构造缺字段的半成品种子题。
    """

    agent_name = "compose_agent"
    DEFAULT_TIMEOUT = 30.0
    _DIFFICULTY_SCORE = {
        DifficultyLevel.EASY: 0.3,
        DifficultyLevel.MEDIUM: 0.6,
        DifficultyLevel.HARD: 0.9,
    }
    _DIFFICULTY_ORDER = {
        DifficultyLevel.EASY: 0,
        DifficultyLevel.MEDIUM: 1,
        DifficultyLevel.HARD: 2,
    }

    def _validate_request(self, request_data: Any) -> ComposePaperRequest:
        """入参校验：dict / 模型实例统一转为 ComposePaperRequest。"""
        if isinstance(request_data, ComposePaperRequest):
            return request_data
        if isinstance(request_data, dict):
            return ComposePaperRequest(**request_data)
        raise ValueError(
            f"[{self.agent_name}] 入参类型错误，期望 dict/ComposePaperRequest，"
            f"实际为 {type(request_data).__name__}"
        )

    def _execute(self, req: ComposePaperRequest) -> ExamPaper:
        blueprint = req.blueprint
        rng = random.Random(req.seed)
        pool = [question for question in req.question_pool if not question.is_placeholder]
        rng.shuffle(pool)

        scope = set(blueprint.knowledge_scope or [])
        in_scope = [
            question
            for question in pool
            if not scope
            or question.knowledge_point in scope
            or question.primary_kp_id in scope
        ]
        type_targets = self._allocate(
            blueprint.total_question_count,
            blueprint.question_type_ratio,
        )
        difficulty_targets = self._allocate(
            blueprint.total_question_count,
            blueprint.difficulty_distribution,
        )

        selected: list[MCQuestion] = []
        selected_ids: set[str] = set()
        for question_type, type_count in type_targets.items():
            if type_count <= 0:
                continue
            typed = [
                question
                for question in in_scope
                if self._same_type(question.question_type, question_type)
                and self._question_key(question) not in selected_ids
            ]
            difficulty_plan = self._allocate(
                type_count,
                blueprint.difficulty_distribution,
            )
            for difficulty, count in difficulty_plan.items():
                candidates = [
                    question
                    for question in typed
                    if question.difficulty == difficulty
                    and self._question_key(question) not in selected_ids
                ]
                self._take_balanced(candidates, count, selected, selected_ids)

            # 题型内部若某难度不足，优先用同题型的其他难度补齐。
            remaining = [
                question
                for question in typed
                if self._question_key(question) not in selected_ids
            ]
            self._take_balanced(
                remaining,
                type_count - self._count_type(selected, question_type),
                selected,
                selected_ids,
            )

        # 若范围或题型配额不可满足，再使用题目池剩余题补齐实际题量。
        remaining = [
            question
            for question in pool
            if self._question_key(question) not in selected_ids
        ]
        self._take_balanced(
            remaining,
            blueprint.total_question_count - len(selected),
            selected,
            selected_ids,
        )

        selected.sort(
            key=lambda question: (
                self._DIFFICULTY_ORDER.get(question.difficulty, 1),
                question.primary_kp_id or question.knowledge_point,
                self._question_key(question),
            )
        )
        knowledge_coverage = sorted(
            {question.knowledge_point for question in selected if question.knowledge_point}
        )
        coverage_rate = (
            round(min(len(set(knowledge_coverage) & scope) / len(scope), 1.0), 2)
            if scope
            else 0.0
        )
        average_difficulty = (
            round(
                sum(
                    self._DIFFICULTY_SCORE.get(question.difficulty, 0.6)
                    for question in selected
                )
                / len(selected),
                2,
            )
            if selected
            else 0.0
        )
        paper_id = req.paper_id or (
            "paper-" + datetime.now(UTC).strftime("%Y%m%d%H%M%S%f")
        )
        logger.info(
            f"[{self.agent_name}] 题目池={len(req.question_pool)}，范围内={len(in_scope)}，"
            f"目标={blueprint.total_question_count}，实际={len(selected)}，"
            f"type_targets={self._enum_counts(type_targets)}，"
            f"difficulty_targets={self._enum_counts(difficulty_targets)}"
        )
        return ExamPaper(
            paper_id=paper_id,
            paper_title=blueprint.exam_title,
            total_score=blueprint.total_score,
            total_questions=len(selected),
            average_difficulty=average_difficulty,
            questions=selected,
            knowledge_coverage=knowledge_coverage,
            coverage_rate=coverage_rate,
            generate_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

    @staticmethod
    def _allocate(total: int, ratios: dict[Any, float]) -> dict[Any, int]:
        """按最大余数法把总题量分配到枚举比例，保证各项之和等于 total。"""
        if total <= 0 or not ratios:
            return {}
        normalized = {
            key: max(0.0, float(value))
            for key, value in ratios.items()
            if float(value) > 0
        }
        ratio_sum = sum(normalized.values())
        if ratio_sum <= 0:
            return {}
        raw = {key: total * value / ratio_sum for key, value in normalized.items()}
        result = {key: math.floor(value) for key, value in raw.items()}
        remainder = total - sum(result.values())
        order = sorted(
            normalized,
            key=lambda key: (
                -(raw[key] - result[key]),
                str(getattr(key, "value", key)),
            ),
        )
        for key in order[:remainder]:
            result[key] += 1
        return result

    @staticmethod
    def _same_type(actual: QuestionType, target: QuestionType) -> bool:
        choice_family = {
            QuestionType.SINGLE_CHOICE,
            QuestionType.MULTIPLE_CHOICE,
        }
        if actual in choice_family and target in choice_family:
            return True
        return actual == target

    @staticmethod
    def _question_key(question: MCQuestion) -> str:
        return question.question_id or (
            f"{question.question_type.value}:{question.primary_kp_id}:"
            f"{question.knowledge_point}:{question.stem[:80]}"
        )

    @staticmethod
    def _take_balanced(
        candidates: list[MCQuestion],
        count: int,
        selected: list[MCQuestion],
        selected_ids: set[str],
    ) -> None:
        """同难度候选中按知识点轮转，优先扩大知识点覆盖。"""
        if count <= 0:
            return
        by_knowledge: dict[str, list[MCQuestion]] = defaultdict(list)
        for question in candidates:
            key = ComposeAgent._question_key(question)
            if key in selected_ids:
                continue
            by_knowledge[question.primary_kp_id or question.knowledge_point].append(question)
        knowledge_order = sorted(
            by_knowledge,
            key=lambda kp_id: (-len(by_knowledge[kp_id]), kp_id),
        )
        taken = 0
        while taken < count and knowledge_order:
            next_order: list[str] = []
            for kp_id in knowledge_order:
                bucket = by_knowledge[kp_id]
                if not bucket:
                    continue
                question = bucket.pop(0)
                key = ComposeAgent._question_key(question)
                if key in selected_ids:
                    next_order.append(kp_id)
                    continue
                selected.append(question)
                selected_ids.add(key)
                taken += 1
                if bucket:
                    next_order.append(kp_id)
                if taken >= count:
                    break
            knowledge_order = next_order

    @staticmethod
    def _count_type(selected: list[MCQuestion], target: QuestionType) -> int:
        return sum(
            ComposeAgent._same_type(question.question_type, target)
            for question in selected
        )

    @staticmethod
    def _enum_counts(values: dict[Any, int]) -> dict[str, int]:
        return {
            str(getattr(key, "value", key)): count
            for key, count in values.items()
        }
