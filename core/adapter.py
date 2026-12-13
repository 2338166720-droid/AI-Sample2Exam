"""参数适配层：样例卷解析结果 → 出题请求 / 组卷约束 的标准转换。

隔离「解析模块」「出题模块」与「组卷模块」：
- 上游：解析 Agent 输出 ExamBlueprint
- 下游：出题 Agent 输入 GenerateQuestionRequest；组卷 Agent 输入 ComposeConstraints

后续解析结果格式变动，只需改本文件，下游 Agent 核心逻辑不动。
"""
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from core.api_models import GenerateQuestionRequest
from core.knowledge_points import KP_BY_ID, KP_BY_NAME, TAG_TO_NAME
from core.misconception_tags import TAG_BY_ID, TAG_BY_NAME
from core.schemas import DifficultyLevel, ExamBlueprint, QuestionType


@dataclass(frozen=True)
class ComposeConstraints:
    """从试卷蓝图提取出的完整组卷约束（纯数据，供组卷 Agent 使用）。"""

    exam_title: str
    total_score: int
    total_questions: int
    question_type_quotas: Dict[QuestionType, int]
    difficulty_quotas: Dict[DifficultyLevel, int]
    knowledge_scope: List[str]
    time_limit: Optional[int] = None


class BlueprintAdapter:
    """试卷蓝图 → 出题请求 适配转换层（类方法形式，无需实例化）。"""

    # 数量默认值（GenerateQuestionRequest.count 合法区间为 [1, 20]）
    DEFAULT_COUNT = 10
    # 蓝图占比缺失时使用的兜底题型 / 难度
    DEFAULT_QUESTION_TYPE = QuestionType.MULTIPLE_CHOICE
    DEFAULT_DIFFICULTY = DifficultyLevel.MEDIUM
    # 知识点完全缺失时的兜底哨兵：不在胡金燕锁定词表内（她明确要求「不自行新增知识点」），
    # 仅用于保证出题请求非空合法，验证环节会按未知知识点拦下。
    DEFAULT_KNOWLEDGE_POINT = "默认知识点"

    # 知识点库已对齐胡金燕锁定词表（见 core/knowledge_points.py）：
    # KP_BY_ID（kp_id→规范名）、KP_BY_NAME（规范名→kp_id）、TAG_TO_NAME（原始标签→规范名）
    # 误解标签库已对齐胡金燕误解标签库（见 core/misconception_tags.py）：
    # TAG_BY_ID（tag_id→tag_name）、TAG_BY_NAME（tag_name→tag_id）

    # 出题 Prompt 基础模板：预留知识点 / 题型 / 难度 / 误解标签 / 蓝图约束注入位。
    GENERATION_PROMPT_TEMPLATE = (
        "请根据以下约束生成标准化选择题，输出 JSON 数组：\n"
        "【知识点】{knowledge_points}\n"
        "【题型】{question_type}\n"
        "【难度】{difficulty}\n"
        "【误解标签】{misconception_tags}\n"
        "【蓝图约束】{blueprint_constraint}\n"
        "要求：每题含题干、4 个选项、唯一正确答案；干扰项基于误解标签设计。"
    )

    @classmethod
    def blueprint_to_generate_req(
        cls,
        blueprint: ExamBlueprint,
        knowledge_points: Optional[List[str]] = None,
        count: int = DEFAULT_COUNT,
        misconception_tags: Optional[List[str]] = None,
    ) -> GenerateQuestionRequest:
        """试卷蓝图 → 标准出题请求。

        映射规则：
        - 题型：取 blueprint.question_type_ratio 中占比最高者，缺失时默认选择题
        - 难度：取 blueprint.difficulty_distribution 中占比最高者，缺失时默认中等
        - 知识点：外部传入优先；为空回退 blueprint.knowledge_scope；再为空用默认值兜底
        - 数量：count 参数，自动钳制到 [1, 20]
        - 蓝图：整体透传到 blueprint_constraint，供出题 Agent 参考更细约束
        """
        question_type = cls.pick_dominant(
            blueprint.question_type_ratio, cls.DEFAULT_QUESTION_TYPE
        )
        difficulty = cls.pick_dominant(
            blueprint.difficulty_distribution, cls.DEFAULT_DIFFICULTY
        )

        return GenerateQuestionRequest(
            knowledge_points=cls.resolve_knowledge_points(
                knowledge_points, blueprint.knowledge_scope
            ),
            question_type=question_type,
            difficulty=difficulty,
            count=cls._clamp_count(count),
            misconception_tags=cls.resolve_misconception_tags(misconception_tags),
            blueprint_constraint=blueprint,
        )

    @classmethod
    def extract_compose_constraints(cls, blueprint: ExamBlueprint) -> ComposeConstraints:
        """试卷蓝图 → 完整组卷约束（题型数量、难度数量、知识点范围、题量、总分）。

        占比按「最大余数法」换算成整数题量，保证各维度的题量之和恰好等于
        `total_question_count`；占比缺失或全 0 时回退到默认题型 / 难度。
        """
        total = max(0, int(blueprint.total_question_count or 0))
        type_quotas = cls.allocate_counts(
            total, blueprint.question_type_ratio, cls.DEFAULT_QUESTION_TYPE
        )
        difficulty_quotas = cls.allocate_counts(
            total, blueprint.difficulty_distribution, cls.DEFAULT_DIFFICULTY
        )
        # 组卷约束里空知识点范围就是“不限制”，不能塞默认哨兵
        scope: List[str] = []
        seen = set()
        for kp in blueprint.knowledge_scope or []:
            name = cls.normalize_knowledge_point(kp)
            if name and name not in seen:
                scope.append(name)
                seen.add(name)
        return ComposeConstraints(
            exam_title=blueprint.exam_title,
            total_score=int(blueprint.total_score or 0),
            total_questions=total,
            question_type_quotas=type_quotas,
            difficulty_quotas=difficulty_quotas,
            knowledge_scope=scope,
            time_limit=blueprint.time_limit,
        )

    @classmethod
    def allocate_counts(
        cls,
        total: int,
        weights: Optional[Dict[Any, float]],
        fallback: Any = None,
    ) -> Dict[Any, int]:
        """按权重把总题量分配到各键：最大余数法，结果之和 == total。

        - 权重为空 / 全 0：全部给 fallback（fallback 为 None 时返回空字典）
        - 平票时按键的字符串排序，保证结果可复现
        """
        if total <= 0:
            return {}
        positive = {
            key: float(value)
            for key, value in (weights or {}).items()
            if value is not None and float(value) > 0
        }
        if not positive:
            return {fallback: total} if fallback is not None else {}
        weight_sum = sum(positive.values())
        raw = {key: total * value / weight_sum for key, value in positive.items()}
        counts = {key: int(value) for key, value in raw.items()}
        remainder = total - sum(counts.values())
        ranked = sorted(
            raw,
            key=lambda key: (-(raw[key] - counts[key]), str(key)),
        )
        for key in ranked[:remainder]:
            counts[key] += 1
        return {key: value for key, value in counts.items() if value > 0}

    @classmethod
    def type_family(cls, question_type: QuestionType) -> str:
        """题型归并：单选 / 多选同属选择题族，其余按原值。

        题库当前以选择题为主；蓝图中 `multiple_choice` 与生成题
        `single_choice` 可互相匹配，避免因枚举名不同导致整卷选不出题。
        """
        if question_type in {
            QuestionType.MULTIPLE_CHOICE,
            QuestionType.SINGLE_CHOICE,
        }:
            return "choice"
        return getattr(question_type, "value", str(question_type))

    @classmethod
    def pick_dominant(cls, ratio: Dict[Any, float], default: Any) -> Any:
        """从占比字典取占比最高的键；字典为空或全 0 时返回默认值。

        同时服务「题型映射」与「难度映射」，映射规则统一。
        """
        if not ratio:
            return default
        key, value = max(ratio.items(), key=lambda kv: kv[1])
        return key if value > 0 else default

    @classmethod
    def resolve_knowledge_points(
        cls,
        knowledge_points: Optional[List[str]],
        blueprint_scope: Optional[List[str]] = None,
    ) -> List[str]:
        """解析知识点列表：外部传入优先 → 蓝图 knowledge_scope → 默认兜底。

        统一命名规范（去空格、走别名表），去重保序，保证非空合法。
        """
        source = knowledge_points or blueprint_scope or []
        normalized: List[str] = []
        seen = set()
        for kp in source:
            kp = cls.normalize_knowledge_point(kp)
            if kp and kp not in seen:
                normalized.append(kp)
                seen.add(kp)
        return normalized or [cls.DEFAULT_KNOWLEDGE_POINT]

    @classmethod
    def normalize_knowledge_point(cls, kp: str) -> str:
        """知识点命名规范化，对齐胡金燕锁定词表。

        处理顺序：
        1. kp_id（KP-xxx）→ 规范中文名
        2. 原始网页标签 / 别名 → 规范中文名
        3. 已是规范中文名 → 原样返回
        4. 无法识别 → 原样返回（保留为候选，走 S1 复审，不自行新增）
        """
        if not isinstance(kp, str):
            return ""
        kp = kp.strip()
        if not kp:
            return ""
        if kp in KP_BY_ID:
            return KP_BY_ID[kp]
        if kp in TAG_TO_NAME:
            return TAG_TO_NAME[kp]
        return kp

    @classmethod
    def kp_name_to_id(cls, name: str) -> str:
        """规范中文名 → kp_id；未知返回空字符串。"""
        return KP_BY_NAME.get(name, "")

    @classmethod
    def kp_id_to_name(cls, kp_id: str) -> str:
        """kp_id → 规范中文名；未知返回原值。"""
        return KP_BY_ID.get(kp_id, kp_id)

    @classmethod
    def normalize_misconception_tag(cls, tag: str) -> str:
        """误解标签规范化，对齐胡金燕误解标签库。

        出题请求统一传 tag_id（如 MIS-DS-006）：
        1. tag_name → 转成 tag_id
        2. 已是 tag_id → 原样返回
        3. 无法识别 → 原样返回（保留为候选，不虚构 ID）
        """
        if not isinstance(tag, str):
            return ""
        tag = tag.strip()
        if not tag:
            return ""
        if tag in TAG_BY_NAME:
            return TAG_BY_NAME[tag]
        return tag

    @classmethod
    def resolve_misconception_tags(
        cls, misconception_tags: Optional[List[str]]
    ) -> Optional[List[str]]:
        """规范化误解标签列表：去重保序；空则返回 None。"""
        if not misconception_tags:
            return None
        normalized: List[str] = []
        seen = set()
        for tag in misconception_tags:
            tag = cls.normalize_misconception_tag(tag)
            if tag and tag not in seen:
                normalized.append(tag)
                seen.add(tag)
        return normalized or None

    @classmethod
    def misconception_tag_id_to_name(cls, tag_id: str) -> str:
        """tag_id → tag_name；未知返回原值。"""
        return TAG_BY_ID.get(tag_id, tag_id)

    @classmethod
    def misconception_tag_name_to_id(cls, name: str) -> str:
        """tag_name → tag_id；未知返回空字符串。"""
        return TAG_BY_NAME.get(name, "")

    @classmethod
    def build_generation_prompt(cls, req: GenerateQuestionRequest) -> str:
        """按出题请求填充 Prompt 基础模板，供出题 Agent 注入 LLM。"""
        return cls.GENERATION_PROMPT_TEMPLATE.format(
            knowledge_points="、".join(req.knowledge_points),
            question_type=req.question_type.value,
            difficulty=req.difficulty.value,
            misconception_tags=(
                "、".join(req.misconception_tags) if req.misconception_tags else "无"
            ),
            blueprint_constraint=cls._format_blueprint(req.blueprint_constraint),
        )

    @staticmethod
    def _clamp_count(count: int) -> int:
        """数量钳制到 GenerateQuestionRequest 合法区间 [1, 20]。"""
        try:
            count = int(count)
        except (TypeError, ValueError):
            return BlueprintAdapter.DEFAULT_COUNT
        return max(1, min(20, count))

    @classmethod
    def _format_blueprint(cls, blueprint: Optional[ExamBlueprint]) -> str:
        """把蓝图约束压缩成一句话摘要，注入 Prompt。"""
        if blueprint is None:
            return "无"
        parts = [
            f"试卷《{blueprint.exam_title}》",
            f"总分 {blueprint.total_score}",
            f"共 {blueprint.total_question_count} 题",
            f"知识点 {('、'.join(blueprint.knowledge_scope)) or '无'}",
        ]
        return "，".join(parts)
