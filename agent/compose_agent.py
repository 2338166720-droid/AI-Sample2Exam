"""组卷 Agent：按蓝图约束从题目池选题，拼装成完整试卷。

第四周步骤 D：
1. `BlueprintAdapter.extract_compose_constraints` 提取题型 / 难度 / 知识点 /
   题量 / 总分等完整约束；
2. 最简随机组卷算法：先按知识点配额铺开覆盖，再按难度缺口补齐，最后在
   题目池不足时降级填充并记录缺口；
3. 输出严格对齐 `ExamPaper` 统一 Schema，可直接对接前端展示。
"""
import random
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from agent.base import BaseAgent
from core.adapter import BlueprintAdapter, ComposeConstraints
from core.api_models import ComposePaperRequest
from core.schemas import DifficultyLevel, ExamPaper, MCQuestion
from utils.logger import logger


class ComposeAgent(BaseAgent):
    """组卷 Agent。

    输入：ComposePaperRequest（题目池 + 试卷蓝图约束 + 可选种子）
    输出：ExamPaper

    选题策略（最简随机算法）：
    - 题型：按蓝图题型配额筛选；选择题族内 single/multiple 视为同类；
    - 知识点：按知识点范围平均分配配额，先铺覆盖；
    - 难度：每步优先消耗仍有缺口的难度，保证分布尽量贴合蓝图；
    - 兜底：题目池不足时降级填充，实际题量以选中数量为准。
    """

    agent_name = "compose_agent"
    # 约束组卷为纯内存计算，超时兜底防止异常大题目池卡死
    DEFAULT_TIMEOUT = 30.0

    DIFFICULTY_SCORE = {
        DifficultyLevel.EASY: 0.3,
        DifficultyLevel.MEDIUM: 0.6,
        DifficultyLevel.HARD: 0.9,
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
        """按蓝图约束执行随机组卷，输出标准 ExamPaper。"""
        blueprint = req.blueprint
        constraints = BlueprintAdapter.extract_compose_constraints(blueprint)
        logger.info(
            f"[{self.agent_name}] 接收题目池 {len(req.question_pool)} 道，"
            f"蓝图《{constraints.exam_title}》题量={constraints.total_questions}，"
            f"总分={constraints.total_score}，"
            f"题型配额={self._format_quotas(constraints.question_type_quotas)}，"
            f"难度配额={self._format_quotas(constraints.difficulty_quotas)}"
        )

        seed = req.seed
        selected, stats = self._select(req.question_pool, constraints, seed)

        selected.sort(
            key=lambda q: (
                self._difficulty_rank(q.difficulty),
                self._kp_name(q),
                q.question_id or q.stem[:20],
            )
        )
        average_difficulty = (
            round(
                sum(self.DIFFICULTY_SCORE.get(q.difficulty, 0.6) for q in selected)
                / len(selected),
                2,
            )
            if selected
            else 0.0
        )
        knowledge_coverage = sorted({self._kp_name(q) for q in selected if self._kp_name(q)})
        scope = set(constraints.knowledge_scope)
        matched = scope & set(knowledge_coverage)
        coverage_rate = round(len(matched) / len(scope), 2) if scope else 0.0

        paper = ExamPaper(
            paper_id=req.paper_id or f"PAPER-{datetime.now():%Y%m%d%H%M%S}",
            paper_title=constraints.exam_title,
            total_score=constraints.total_score,
            total_questions=len(selected),
            average_difficulty=average_difficulty,
            questions=selected,
            knowledge_coverage=knowledge_coverage,
            coverage_rate=min(max(coverage_rate, 0.0), 1.0),
            generate_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        logger.info(
            f"[{self.agent_name}] 组卷完成：试卷={paper.paper_id}，"
            f"题量 {len(selected)}/{constraints.total_questions}，"
            f"难度实际={stats['difficulty']}，题型实际={stats['type']}，"
            f"知识点 {len(knowledge_coverage)} 个（覆盖率 {coverage_rate:.2f}），"
            f"缺口={stats['shortages'] or '无'}"
        )
        return paper

    # ---------- 选题核心 ----------
    def _select(
        self,
        pool: List[MCQuestion],
        constraints: ComposeConstraints,
        seed: Optional[int],
    ) -> Tuple[List[MCQuestion], Dict[str, Any]]:
        """执行随机选题，返回选中题目与统计信息。

        步骤：
        1. 按题型族与知识点范围筛选候选；
        2. 逐难度按配额选题，同难度内轮转知识点以最大化覆盖面；
        3. 用同难度题目交换，补齐蓝图范围内仍缺失的知识点；
        4. 题目池不足时降级填充，并记录缺口。
        """
        rng = random.Random(seed)
        total = constraints.total_questions

        allowed_families = {
            BlueprintAdapter.type_family(question_type)
            for question_type in constraints.question_type_quotas
        }
        candidates = [
            question
            for question in pool
            if BlueprintAdapter.type_family(question.question_type) in allowed_families
        ]
        scope = constraints.knowledge_scope
        if scope:
            scope_set = set(scope)
            scoped = [q for q in candidates if self._kp_name(q) in scope_set]
            if scoped:
                candidates = scoped
            else:
                logger.warning(
                    f"[{self.agent_name}] 题目池没有蓝图范围内的知识点题目，"
                    f"降级为全题型池选题"
                )
        if not candidates:
            logger.warning(
                f"[{self.agent_name}] 题目池中没有与蓝图题型匹配的题目，"
                f"请求题型={self._format_quotas(constraints.question_type_quotas)}"
            )
            return [], {
                "difficulty": {},
                "type": {},
                "shortages": {"questions": total},
            }

        used: set[int] = set()
        selected: List[MCQuestion] = []

        # 1. 逐难度按配额选题；同难度内按知识点轮转（稀有知识点优先）
        difficulty_order = [
            difficulty
            for difficulty in (
                DifficultyLevel.EASY,
                DifficultyLevel.MEDIUM,
                DifficultyLevel.HARD,
            )
            if constraints.difficulty_quotas.get(difficulty, 0) > 0
        ]
        for difficulty in difficulty_order:
            quota = constraints.difficulty_quotas[difficulty]
            buckets: Dict[str, List[MCQuestion]] = defaultdict(list)
            for question in candidates:
                if question.difficulty == difficulty:
                    buckets[self._kp_name(question)].append(question)
            for bucket in buckets.values():
                rng.shuffle(bucket)
            while quota > 0:
                eligible = [(kp, bucket) for kp, bucket in buckets.items() if bucket]
                if not eligible:
                    break
                eligible.sort(key=lambda item: (len(item[1]), item[0]))
                for _kp, bucket in eligible:
                    if quota <= 0:
                        break
                    question = bucket.pop(0)
                    selected.append(question)
                    used.add(id(question))
                    quota -= 1

        # 2. 覆盖修复：用同难度题目交换，补齐仍缺失的蓝图知识点
        self._repair_coverage(selected, candidates, scope, rng, used)

        # 3. 题目池不足（或难度极端）时降级填充，尽量接近目标题量
        leftovers = [q for q in candidates if id(q) not in used]
        rng.shuffle(leftovers)
        while len(selected) < total and leftovers:
            selected.append(leftovers.pop())

        actual_difficulty = Counter(q.difficulty.value for q in selected)
        actual_type = Counter(
            BlueprintAdapter.type_family(q.question_type) for q in selected
        )
        shortages: Dict[str, Any] = {}
        if len(selected) < total:
            shortages["questions"] = total - len(selected)
        for difficulty, quota in constraints.difficulty_quotas.items():
            gap = quota - actual_difficulty.get(difficulty.value, 0)
            if gap > 0:
                shortages[f"difficulty:{difficulty.value}"] = gap
        for question_type, quota in constraints.question_type_quotas.items():
            family = BlueprintAdapter.type_family(question_type)
            gap = quota - actual_type.get(family, 0)
            if gap > 0:
                shortages[f"type:{family}"] = gap
        coverage = {self._kp_name(q) for q in selected}
        if scope:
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
        selected: List[MCQuestion],
        candidates: List[MCQuestion],
        scope: List[str],
        rng: random.Random,
        used: set[int],
    ) -> None:
        """用同难度题目做等量交换，补齐蓝图范围内未覆盖的知识点。"""
        if not scope:
            return
        scope_set = set(scope)
        kp_of = {id(question): self._kp_name(question) for question in candidates}
        selected_by_diff: Dict[DifficultyLevel, List[MCQuestion]] = defaultdict(list)
        for question in selected:
            selected_by_diff[question.difficulty].append(question)
        kp_counts = Counter(kp_of[id(question)] for question in selected)

        for kp in scope:
            if kp_counts.get(kp, 0) > 0:
                continue
            alternatives = [
                question
                for question in candidates
                if id(question) not in used and kp_of[id(question)] == kp
            ]
            rng.shuffle(alternatives)
            for candidate in alternatives:
                swap_target = next(
                    (
                        question
                        for question in selected_by_diff.get(candidate.difficulty, [])
                        if kp_of[id(question)] != kp
                        and (
                            kp_of[id(question)] not in scope_set
                            or kp_counts[kp_of[id(question)]] > 1
                        )
                    ),
                    None,
                )
                if swap_target is None:
                    continue
                target_kp = kp_of[id(swap_target)]
                selected.remove(swap_target)
                used.discard(id(swap_target))
                kp_counts[target_kp] -= 1
                selected_by_diff[candidate.difficulty].remove(swap_target)
                selected.append(candidate)
                used.add(id(candidate))
                kp_counts[kp] += 1
                selected_by_diff[candidate.difficulty].append(candidate)
                break

    # ---------- 工具方法 ----------
    @staticmethod
    def _kp_name(question: MCQuestion) -> str:
        """题目的规范知识点名：优先 knowledge_point，回退 primary_kp_id。"""
        name = BlueprintAdapter.normalize_knowledge_point(question.knowledge_point or "")
        if name:
            return name
        if question.primary_kp_id:
            return BlueprintAdapter.kp_id_to_name(question.primary_kp_id)
        return ""

    @classmethod
    def _difficulty_rank(cls, difficulty: DifficultyLevel) -> int:
        order = {
            DifficultyLevel.EASY: 0,
            DifficultyLevel.MEDIUM: 1,
            DifficultyLevel.HARD: 2,
        }
        return order.get(difficulty, 1)

    @staticmethod
    def _format_quotas(quotas: Dict[Any, int]) -> Dict[str, int]:
        return {
            getattr(key, "value", str(key)): value for key, value in quotas.items()
        }
