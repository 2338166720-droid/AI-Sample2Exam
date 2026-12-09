"""题目通用校验工具：所有 Agent 复用的格式校验能力。

提供比 Pydantic 基础类型校验更细的业务规则校验，从源头拦截不合格题目。
用法（类方法形式，无需实例化）：
    ok, err = QuestionValidator.schema_validate(question)
    ok, reasons = QuestionValidator.business_validate(question)
"""
from typing import List, Tuple

from pydantic import ValidationError

from core.knowledge_points import KP_BY_ID, TAG_TO_NAME
from core.misconception_tags import TAG_BY_ID, TAG_BY_NAME, TAG_DETAIL, TAG_STATUS
from core.schemas import MCQuestion


# ===== 6 大类标准失败原因标签（与胡金燕对齐） =====
FAILURE_CATEGORIES = (
    "schema_error",
    "answer_error",
    "knowledge_mismatch",
    "semantic_duplicate",
    "option_conflict",
    "code_run_error",
)

# 验证模块内部 fail_categories 键 → 6 大类标准标签
CATEGORY_TO_LABEL = {
    "schema": "schema_error",
    "answer_consistency": "answer_error",
    "analysis": "answer_error",
    "knowledge_match": "knowledge_mismatch",
    "misconception_tag": "knowledge_mismatch",
    "semantic_duplicate": "semantic_duplicate",
    "option_conflict": "option_conflict",
}


class QuestionValidator:
    """题目通用校验工具（类方法/静态方法形式，无需实例化即可调用）。"""

    STEM_MIN_LEN = 5
    STEM_MAX_LEN = 500

    # ---------- 1. 基础 Schema 校验 ----------
    @classmethod
    def schema_validate(cls, question: dict | MCQuestion) -> Tuple[bool, str]:
        """基础 Schema 校验：字段完整性、类型合法性。

        - dict：绑定 MCQuestion 模型做 Pydantic 校验，捕获 ValidationError；
        - MCQuestion 实例：认为已通过构造期校验，直接返回通过；
        - 其它类型：返回失败。
        """
        if isinstance(question, MCQuestion):
            return True, ""
        if isinstance(question, dict):
            try:
                MCQuestion(**question)
                return True, ""
            except ValidationError as e:
                return False, f"Schema校验失败: {e}"
        return False, (
            f"Schema校验失败: 入参类型错误，期望 dict 或 MCQuestion，"
            f"实际为 {type(question).__name__}"
        )

    # ---------- 2. 业务规则校验（聚合） ----------
    @classmethod
    def business_validate(cls, question: MCQuestion) -> Tuple[bool, List[str]]:
        """业务规则校验：本周实现 4 项基础检查。

        返回 (是否全部通过, 失败原因列表)。后续可在此追加新检查项。
        """
        checks = [
            cls.check_stem,
            cls.check_answer,
            cls.check_options_unique,
            cls.check_knowledge_point,
        ]
        fail_reasons: List[str] = []
        for check in checks:
            reason = check(question)
            if reason:
                fail_reasons.append(reason)
        return len(fail_reasons) == 0, fail_reasons

    # ---------- 3. 细粒度检查（每个返回失败原因，"" 表示通过） ----------
    @staticmethod
    def check_stem(question: MCQuestion) -> str:
        """1. 题干长度合规：5 ≤ 字符数 ≤ 500。"""
        stem_len = len(question.stem.strip())
        if stem_len < QuestionValidator.STEM_MIN_LEN:
            return f"题干过短（{stem_len} 字，要求 ≥{QuestionValidator.STEM_MIN_LEN}）"
        if stem_len > QuestionValidator.STEM_MAX_LEN:
            return f"题干过长（{stem_len} 字，要求 ≤{QuestionValidator.STEM_MAX_LEN}）"
        return ""

    @staticmethod
    def check_answer(question: MCQuestion) -> str:
        """2. 答案合法性：答案必须存在于选项 key 中，且该选项内容唯一。"""
        if not question.answer or not question.answer.strip():
            return "正确答案为空"
        if question.answer not in question.options:
            return f"正确答案「{question.answer}」不在选项列表中"
        ans_text = question.options[question.answer].strip().lower()
        dup_keys = [
            k
            for k, v in question.options.items()
            if k != question.answer and v.strip().lower() == ans_text
        ]
        if dup_keys:
            return (
                f"正确答案「{question.answer}」与选项「{dup_keys[0]}」内容相同，答案不唯一"
            )
        return ""

    @staticmethod
    def check_options_unique(question: MCQuestion) -> str:
        """3. 选项去重：选项 value 不能有完全重复内容（去空格/大小写）。"""
        seen = {}
        for key, text in question.options.items():
            norm = text.strip().lower()
            if norm in seen:
                return f"选项「{seen[norm]}」与「{key}」内容重复"
            seen[norm] = key
        return ""

    @staticmethod
    def check_knowledge_point(question: MCQuestion) -> str:
        """4. 知识点非空：knowledge_point 字段不能为空字符串。"""
        if not question.knowledge_point or not question.knowledge_point.strip():
            return "知识点为空"
        return ""

    @staticmethod
    def check_option_conflict(question: MCQuestion) -> str:
        """选项冲突：选项 value 是否存在语义包含关系（基础版）。

        检测某选项文本是否为另一选项文本的子串（去空格/大小写后）；
        完全重复由 check_options_unique 负责，此处只处理包含关系。
        """
        items = list(question.options.items())
        for i in range(len(items)):
            ki, vi = items[i]
            ni = vi.strip().lower()
            for j in range(i + 1, len(items)):
                kj, vj = items[j]
                nj = vj.strip().lower()
                if not ni or not nj or ni == nj:
                    continue
                shorter, longer = (ni, nj) if len(ni) <= len(nj) else (nj, ni)
                if len(shorter) >= 2 and shorter in longer:
                    return f"选项「{ki}」与「{kj}」存在语义包含关系（{shorter} 是 {longer} 的子串）"
        return ""

    @staticmethod
    def check_duplicate(
        question: MCQuestion,
        existing_questions: List[MCQuestion],
        threshold: float = 0.8,
    ) -> str:
        """基础重复检测：基于关键词（字符集）重叠率，检测与已有题库的重复度。

        本周为关键词匹配基础版，后续升级为向量相似度。
        需传入已有题库列表；题库为空时返回空（不判定重复）。
        """
        if not existing_questions:
            return ""
        stem_chars = set(question.stem.strip())
        if not stem_chars:
            return ""
        for idx, other in enumerate(existing_questions):
            other_stem = other.stem if isinstance(other, MCQuestion) else str(other)
            other_chars = set(other_stem.strip())
            if not other_chars:
                continue
            overlap = len(stem_chars & other_chars) / min(
                len(stem_chars), len(other_chars)
            )
            if overlap >= threshold:
                return f"与题库第{idx}道题重复度过高（重叠率 {overlap:.0%}）"
        return ""

    # ===== 第三周新增：多维度校验（知识点命中 / 语义查重 / 选项冲突） =====

    SEMANTIC_DUP_THRESHOLD = 0.8

    # 互斥矛盾检测的基础反义词对（轻量版，不依赖 NLP）
    CONTRADICT_PAIRS = (
        ("是", "不是"), ("正确", "错误"), ("对", "错"),
        ("有", "无"), ("增大", "减小"), ("升高", "降低"),
        ("上升", "下降"), ("先进先出", "后进先出"), ("fifo", "lifo"),
    )

    @classmethod
    def knowledge_match_validate(
        cls, question: MCQuestion, knowledge_base: List[str] | None = None
    ) -> Tuple[bool, float]:
        """知识点命中校验：判断题目声明知识点是否在知识库范围内。

        - 归一化：kp_id / 原始别名 → 规范名（对齐胡金燕锁定词表）
        - 精确命中：规范名在知识库内 → (True, 1.0)
        - 未命中：取与库内所有条目的字符二元组相似度最大值作为匹配度 → (False, score)

        返回 (是否命中, 匹配度 0~1)。未命中时 score 即与库内最接近条目的相似度，
        供下游「低置信度 → 人工审核」与分类统计使用。
        """
        if knowledge_base is None:
            knowledge_base = list(KP_BY_ID.values())
        declared = (question.knowledge_point or "").strip()
        if not declared:
            return False, 0.0
        normalized = cls._normalize_knowledge_point(declared)
        if not normalized:
            return False, 0.0
        if normalized in knowledge_base:
            return True, 1.0
        best = max(
            (cls._bigram_similarity(normalized, entry) for entry in knowledge_base),
            default=0.0,
        )
        return False, round(best, 3)

    @classmethod
    def semantic_duplicate_validate(
        cls, question: MCQuestion, question_pool: List[MCQuestion] | None = None
    ) -> Tuple[bool, float]:
        """语义重复校验：与已有题库对比，检测高度相似题目。

        基于题干字符二元组 Dice 相似度（词频/关键词重合度的基础版），
        超过阈值判定为重复。返回 (是否重复, 最大相似度)。

        预留扩展位：后续可替换为向量相似度（sentence-transformers 已就绪）。
        """
        if not question_pool:
            return False, 0.0
        stem = (question.stem or "").strip()
        if not stem:
            return False, 0.0
        max_score = 0.0
        for other in question_pool:
            other_stem = (getattr(other, "stem", "") or "").strip()
            score = cls._bigram_similarity(stem, other_stem)
            if score > max_score:
                max_score = score
        is_dup = max_score >= cls.SEMANTIC_DUP_THRESHOLD
        return is_dup, round(max_score, 3)

    @classmethod
    def option_conflict_validate(cls, question: MCQuestion) -> Tuple[bool, List[str]]:
        """选项冲突校验：检测选项语义包含、互斥矛盾、表述重复。

        返回 (是否存在冲突, 冲突原因列表)。
        """
        conflicts: List[str] = []
        items = list((question.options or {}).items())
        n = len(items)

        # 1. 表述重复（去空格/大小写后内容相同）
        seen: dict = {}
        for key, text in items:
            norm = (text or "").strip().lower()
            if norm in seen:
                conflicts.append(f"选项「{seen[norm]}」与「{key}」表述重复")
            else:
                seen[norm] = key

        # 2. 语义包含（某选项是另一选项的子串）
        for i in range(n):
            ki, vi = items[i]
            ni = (vi or "").strip().lower()
            for j in range(i + 1, n):
                kj, vj = items[j]
                nj = (vj or "").strip().lower()
                if not ni or not nj or ni == nj:
                    continue
                shorter, longer = (ni, nj) if len(ni) <= len(nj) else (nj, ni)
                if len(shorter) >= 2 and shorter in longer:
                    conflicts.append(
                        f"选项「{ki}」与「{kj}」存在语义包含（{shorter} 是 {longer} 的子串）"
                    )

        # 3. 互斥矛盾（基础反义词对）
        for i in range(n):
            ki, vi = items[i]
            for j in range(i + 1, n):
                kj, vj = items[j]
                if cls._is_contradictory(vi, vj):
                    conflicts.append(f"选项「{ki}」与「{kj}」语义互斥矛盾")

        return len(conflicts) > 0, conflicts

    # ---------- 多维度校验辅助方法 ----------
    @staticmethod
    def _normalize_knowledge_point(kp: str) -> str:
        """知识点命名规范化（对齐胡金燕锁定词表）。"""
        kp = (kp or "").strip()
        if not kp:
            return ""
        if kp in KP_BY_ID:
            return KP_BY_ID[kp]
        if kp in TAG_TO_NAME:
            return TAG_TO_NAME[kp]
        return kp

    @staticmethod
    def _char_bigrams(text: str) -> set:
        """字符二元组集合（中文无空格场景下的基础分词替代）。"""
        text = (text or "").strip().lower()
        if len(text) < 2:
            return {text} if text else set()
        return {text[i : i + 2] for i in range(len(text) - 1)}

    @classmethod
    def _bigram_similarity(cls, a: str, b: str) -> float:
        """两个字符串的字符二元组 Dice 相似度（0~1）。"""
        a = (a or "").strip().lower()
        b = (b or "").strip().lower()
        if not a and not b:
            return 1.0
        if not a or not b:
            return 0.0
        if a == b:
            return 1.0
        ba = cls._char_bigrams(a)
        bb = cls._char_bigrams(b)
        if not ba or not bb:
            return 0.0
        inter = len(ba & bb)
        return round(2 * inter / (len(ba) + len(bb)), 3)

    @classmethod
    def _is_contradictory(cls, a: str, b: str) -> bool:
        """轻量级互斥矛盾检测：命中基础反义词对即判为矛盾。"""
        a = (a or "").strip().lower()
        b = (b or "").strip().lower()
        if not a or not b:
            return False
        for p, q in cls.CONTRADICT_PAIRS:
            if (p in a and q in b) or (q in a and p in b):
                return True
        return False

    # ===== 第三周步骤6：对齐胡金燕生成失败样例清单新增规则 =====
    @staticmethod
    def check_option_ambiguity(question: MCQuestion) -> List[str]:
        """选项歧义：选项文本与其标签同名（如选项 A 的文本也是「A」）。

        对应失败样例 OPTION-001（选项文本与标签同名，未说明按元素名还是下标作答）。
        """
        issues: List[str] = []
        for key, text in (question.options or {}).items():
            t = (text or "").strip()
            if t and t.lower() == key.strip().lower():
                issues.append(f"选项「{key}」文本与标签同名，存在歧义")
        return issues

    @staticmethod
    def check_answer_analysis_consistency(question: MCQuestion) -> str:
        """答案/解析一致性：解析若明确写出「答案为 X」，应与答案一致。

        对应失败样例 ANS-001（答案与解析冲突）、EXPLAIN-001（解析无法复核答案）。
        """
        analysis = (question.analysis or "").strip()
        if not analysis:
            return ""  # 缺解析由 check_analysis 独立处理
        answer = question.answer.strip().upper()
        import re
        for match in re.finditer(r'答案\s*[为是:：]\s*([A-Da-d])', analysis):
            letter = match.group(1).upper()
            if letter != answer:
                return f"解析明确指向「答案为 {letter}」，与答案「{answer}」不一致"
        return ""

    @staticmethod
    def check_misconception_tag_informativeness(question: MCQuestion) -> str:
        """误解标签信息量：标签是否仍为通用模板（未人工复核具体误区）。

        对应失败样例 TAG-001（description / wrong_pattern 为全库通用模板）。
        """
        tag = (question.misconception_tag or "").strip()
        if not tag:
            return ""
        tag_id = TAG_BY_NAME.get(tag, tag if tag in TAG_BY_ID else "")
        if not tag_id:
            return ""
        if TAG_STATUS.get(tag_id, "draft") != "reviewed":
            return f"误解标签「{tag}」仍为通用模板（未人工复核具体误区）"
        return ""

    @classmethod
    def check_distractor_tag_relevance(cls, question: MCQuestion) -> List[str]:
        """干扰项与误解标签相关性：干扰项应体现误解标签的具体误区。

        对应失败样例 OPTION-002（干扰项与考点无关）。仅对已复核（reviewed）标签生效，
        检查每个错误选项与标签具体 wrong_pattern 是否有字符二元组重合。
        """
        tag = (question.misconception_tag or "").strip()
        if not tag:
            return []
        tag_id = TAG_BY_NAME.get(tag, tag if tag in TAG_BY_ID else "")
        if not tag_id:
            return []
        detail = TAG_DETAIL.get(tag_id)
        if not detail or detail.get("status") != "reviewed":
            return []  # 仅已复核标签有具体误区可对照
        wrong_pattern = (detail.get("wrong_pattern") or "").strip()
        pattern_bigrams = cls._char_bigrams(wrong_pattern)
        if not pattern_bigrams:
            return []
        issues: List[str] = []
        answer = question.answer
        for key, text in (question.options or {}).items():
            if key == answer:
                continue  # 只检查干扰项（错误选项）
            option_bigrams = cls._char_bigrams((text or "").strip())
            if not (option_bigrams & pattern_bigrams):
                issues.append(f"干扰项「{key}」与误解标签「{tag}」的误区无关")
        return issues

    @staticmethod
    def check_stem_solvability(question: MCQuestion) -> str:
        """题干可解性：代码片段中循环变量在 while 前未初始化。

        对应失败样例 STEM-001（while(i<n) i*=2 缺少变量 i 的初始值）。
        轻量启发式：检测 while(...) 循环变量在循环前是否已有声明或赋值。
        """
        stem = (question.stem or "").strip()
        import re
        for match in re.finditer(r'while\s*\(\s*([a-zA-Z_]\w*)\s*[<>=!]', stem):
            var = match.group(1)
            before = stem[: match.start()]
            declared = re.search(rf'(?:int|float|double|long|char)\s+{var}\b', before)
            assigned = re.search(rf'\b{var}\s*=', before)
            if not declared and not assigned:
                return f"题干代码片段中变量「{var}」在 while 循环中使用但未见初始化"
        return ""

    @staticmethod
    def check_missing_image_risk(question: MCQuestion) -> str:
        """无图风险：解析引用了图信息，但题干未提供图内容（无图硬约束）。

        对应失败样例 MEDIA-001（题干缺少拓扑图信息但解析引用图中接口地址）。
        """
        analysis = (question.analysis or "").strip()
        stem = (question.stem or "").strip()
        import re
        markers = re.compile(r'(如图|图中|上图|下图|图\s*\d+|图所示|见上图|见下图|拓扑图|示意图)')
        if markers.search(analysis) and not markers.search(stem):
            return "解析引用了图信息，但题干未提供图内容（无图硬约束）"
        return ""

    @staticmethod
    def check_misconception_tag_exists(question: MCQuestion) -> str:
        """误解标签 ID 存在性：若提供标签，须在误解标签库内（hard fail）。"""
        tag = (question.misconception_tag or "").strip()
        if not tag:
            return ""
        tag_id = TAG_BY_NAME.get(tag, tag if tag in TAG_BY_ID else "")
        if not tag_id:
            return f"误解标签「{tag}」不在误解标签库内"
        return ""

    @classmethod
    def semantic_duplicate_detail(
        cls, question: MCQuestion, question_pool, exclude_same_source: bool = False
    ):
        """语义重复明细：返回 (是否重复, 最大相似度, 最相似题目ID)。

        exclude_same_source=True 时跳过与当前题同源（source/source_type 相同）的题目。
        """
        if not question_pool:
            return False, 0.0, None
        stem = (question.stem or "").strip()
        if not stem:
            return False, 0.0, None
        own_source = (
            getattr(question, "source", "") or getattr(question, "source_type", "") or ""
        ).strip()
        own_id = (getattr(question, "question_id", "") or "").strip()
        max_score = 0.0
        similar_to = None
        for other in question_pool:
            other_id = (getattr(other, "question_id", "") or getattr(other, "id", "") or "").strip()
            if own_id and other_id and own_id == other_id:
                continue  # 排除自身
            if exclude_same_source and own_source:
                other_source = (
                    getattr(other, "source", "") or getattr(other, "source_type", "") or ""
                ).strip()
                if other_source and other_source == own_source:
                    continue  # 排除同源
            other_stem = (getattr(other, "stem", "") or "").strip()
            score = cls._bigram_similarity(stem, other_stem)
            if score > max_score:
                max_score = score
                similar_to = other_id or None
        is_dup = max_score >= cls.SEMANTIC_DUP_THRESHOLD
        return is_dup, round(max_score, 3), similar_to
