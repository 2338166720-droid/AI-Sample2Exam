"""组卷 Agent：按题型、难度、知识点和题量约束从题目池生成 ExamPaper。

P5 步骤 4 实现：
1. 过滤 ``is_placeholder=true`` 的占位题；
2. 按蓝图题型/难度配额选题，同难度内按知识点轮转优先扩大覆盖；
3. 支持可选 ``seed`` / ``paper_id``，固定种子可复现；
4. 题目池不足时降级返回实际题量，不伪造题目。
"""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any

from agent.base import BaseAgent
from core.adapter import BlueprintAdapter, ComposeConstraints
from core.api_models import ComposePaperRequest
from core.schemas import DifficultyLevel, ExamPaper, MCQuestion, QuestionType
from utils.logger import logger


class ComposeAgent(BaseAgent):
    """确定性约束组卷 Agent。"""

    agent_name = "compose_agent"
    DEFAULT_TIMEOUT = 30.0
    DIFFICULTY_SCORE = {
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
        constraints = BlueprintAdapter.extract_compose_constraints(blueprint)
        rng = random.Random(req.seed)
        pool = [
            question
            for question in req.question_pool
            if not bool(getattr(question, "is_placeholder", False))
        ]
        rng.shuffle(pool)
        logger.info(
            f"[{self.agent_name}] 接收题目池 {len(req.question_pool)} 道，"
            f"可用（非占位）{len(pool)} 道，蓝图题量={constraints.total_questions}"
        )
        selected, stats = self._select(pool, constraints, blueprint, rng)
        selected.sort(
            key=lambda question: (
                self._DIFFICULTY_ORDER.get(question.difficulty, 1),
                self._kp_name(question),
                self._question_key(question),
            )
        )
        knowledge_coverage = sorted(
            {self._kp_name(q) for q in selected if self._kp_name(q)}
        )
        scope = set(constraints.knowledge_scope)
        coverage_rate = (
            round(min(len(set(knowledge_coverage) & scope) / len(scope), 1.0), 2)
            if scope
            else 0.0
        )
        average_difficulty = (
            round(
                sum(
                    self.DIFFICULTY_SCORE.get(question.difficulty, 0.6)
                    for question in selected
                )
                / len(selected),
                2,
            )
            if selected
            else 0.0
        )
        paper_id = req.paper_id or (
            "PAPER-" + datetime.now(UTC).strftime("%Y%m%d%H%M%S%f")
        )
        paper = ExamPaper(
            paper_id=paper_id,
            paper_title=constraints.exam_title,
            total_score=constraints.total_score,
            total_questions=len(selected),
            average_difficulty=average_difficulty,
            questions=selected,
            knowledge_coverage=knowledge_coverage,
            coverage_rate=max(0.0, min(1.0, coverage_rate)),
            generate_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        logger.info(
            f"[{self.agent_name}] 组卷完成：试卷={paper.paper_id}，"
            f"题量 {len(selected)}/{constraints.total_questions}，"
            f"难度={stats.get('difficulty', {})}，缺口={stats.get('shortages', {})}"
        )
        return paper

    def _select(
        self,
        pool: list[MCQuestion],
        constraints: ComposeConstraints,
        blueprint: Any,
        rng: random.Random,
    ) -> tuple[list[MCQuestion], dict[str, Any]]:
        total = constraints.total_questions
        if total <= 0 or not pool:
            return [], {"difficulty": {}, "type": {}, "shortages": {"questions": total}}
        family_targets: dict[str, int] = defaultdict(int)
        for question_type, count in constraints.question_type_quotas.items():
            family_targets[BlueprintAdapter.type_family(question_type)] += int(count)
        if not family_targets:
            family_targets["choice"] = total
        candidates = [
            question
            for question in pool
            if BlueprintAdapter.type_family(question.question_type) in family_targets
        ]
        if not candidates:
            return [], {"difficulty": {}, "type": {}, "shortages": {"questions": total}}
        scope = constraints.knowledge_scope
        if scope:
            scope_set = set(scope)
            scoped = [q for q in candidates if self._kp_name(q) in scope_set]
            if scoped:
                candidates = scoped
            else:
                logger.warning(
                    f"[{self.agent_name}] 题目池没有蓝图范围内知识点，降级从题型匹配池选题"
                )

        selected: list[MCQuestion] = []
        used_ids: set[str] = set()
        for family, family_count in family_targets.items():
            if family_count <= 0:
                continue
            family_candidates = [
                q
                for q in candidates
                if BlueprintAdapter.type_family(q.question_type) == family
                and self._question_key(q) not in used_ids
            ]
            if not family_candidates:
                continue
            diff_plan = self._allocate(
                family_count, getattr(blueprint, "difficulty_distribution", {})
            )
            for difficulty, count in diff_plan.items():
                diff_candidates = [
                    q
                    for q in family_candidates
                    if q.difficulty == difficulty
                    and self._question_key(q) not in used_ids
                ]
                self._take_balanced(diff_candidates, count, selected, used_ids)
            chosen_family = sum(
                1
                for q in selected
                if BlueprintAdapter.type_family(q.question_type) == family
            )
            remaining = [
                q
                for q in family_candidates
                if self._question_key(q) not in used_ids
            ]
            self._take_balanced(
                remaining, family_count - chosen_family, selected, used_ids
            )

        remaining = [
            q for q in candidates if self._question_key(q) not in used_ids
        ]
        self._take_balanced(remaining, total - len(selected), selected, used_ids)
        self._repair_coverage(selected, candidates, scope, used_ids, rng)

        actual_difficulty = Counter(q.difficulty.value for q in selected)
        actual_type = Counter(
            BlueprintAdapter.type_family(q.question_type) for q in selected
        )
        shortages: dict[str, Any] = {}
        if len(selected) < total:
            shortages["questions"] = total - len(selected)
        for difficulty, quota in constraints.difficulty_quotas.items():
            gap = quota - actual_difficulty.get(difficulty.value, 0)
            if gap > 0:
                shortages[f"difficulty:{difficulty.value}"] = gap
        coverage = {self._kp_name(q) for q in selected}
        missing = [kp for kp in scope if kp not in coverage]
        if missing:
            shortages["knowledge_scope"] = missing
        return selected, {
            "difficulty": dict(actual_difficulty),
            "type": dict(actual_type),
            "shortages": shortages,
        }

    def _repair_coverage(
        self,
        selected: list[MCQuestion],
        candidates: list[MCQuestion],
        scope: list[str],
        used_ids: set[str],
        rng: random.Random,
    ) -> None:
        if not scope:
            return
        scope_set = set(scope)
        kp_by_key = {self._question_key(q): self._kp_name(q) for q in candidates}
        by_diff: dict[DifficultyLevel, list[MCQuestion]] = defaultdict(list)
        for question in selected:
            by_diff[question.difficulty].append(question)
        kp_counts = Counter(self._kp_name(q) for q in selected)
        for kp in scope:
            if kp_counts.get(kp, 0) > 0:
                continue
            alternatives = [
                q
                for q in candidates
                if self._question_key(q) not in used_ids
                and kp_by_key.get(self._question_key(q)) == kp
            ]
            rng.shuffle(alternatives)
            for candidate in alternatives:
                swap_target = next(
                    (
                        q
                        for q in by_diff.get(candidate.difficulty, [])
                        if BlueprintAdapter.type_family(q.question_type)
                        == BlueprintAdapter.type_family(candidate.question_type)
                        and kp_by_key.get(self._question_key(q)) != kp
                        and (
                            kp_by_key.get(self._question_key(q)) not in scope_set
                            or kp_counts[kp_by_key.get(self._question_key(q))] > 1
                        )
                    ),
                    None,
                )
                if swap_target is None:
                    continue
                target_key = self._question_key(swap_target)
                target_kp = kp_by_key.get(target_key, "")
                selected.remove(swap_target)
                used_ids.discard(target_key)
                kp_counts[target_kp] -= 1
                by_diff[candidate.difficulty].remove(swap_target)
                selected.append(candidate)
                candidate_key = self._question_key(candidate)
                used_ids.add(candidate_key)
                kp_counts[kp] += 1
                by_diff[candidate.difficulty].append(candidate)
                break

    @staticmethod
    def _allocate(total: int, ratios: dict[Any, float]) -> dict[Any, int]:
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
        return {key: value for key, value in result.items() if value > 0}

    @staticmethod
    def _take_balanced(
        candidates: list[MCQuestion],
        count: int,
        selected: list[MCQuestion],
        selected_ids: set[str],
    ) -> None:
        if count <= 0:
            return
        by_knowledge: dict[str, list[MCQuestion]] = defaultdict(list)
        for question in candidates:
            key = ComposeAgent._question_key(question)
            if key in selected_ids:
                continue
            by_knowledge[ComposeAgent._kp_name(question)].append(question)
        knowledge_order = sorted(
            by_knowledge,
            key=lambda kp_id: (len(by_knowledge[kp_id]), kp_id),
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
    def _kp_name(question: MCQuestion) -> str:
        name = BlueprintAdapter.normalize_knowledge_point(question.knowledge_point or "")
        if name:
            return name
        if question.primary_kp_id:
            return BlueprintAdapter.kp_id_to_name(question.primary_kp_id)
        return ""

    @staticmethod
    def _question_key(question: MCQuestion) -> str:
        return question.question_id or (
            f"{question.question_type.value}:{question.primary_kp_id}:"
            f"{question.knowledge_point}:{question.stem[:80]}"
        )

    @staticmethod
    def _same_type(actual: QuestionType, target: QuestionType) -> bool:
        return BlueprintAdapter.type_family(actual) == BlueprintAdapter.type_family(target)
