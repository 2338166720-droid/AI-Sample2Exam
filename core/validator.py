"""题目通用校验工具：所有 Agent 复用的格式校验能力。

提供比 Pydantic 基础类型校验更细的业务规则校验，从源头拦截不合格题目。
用法（类方法形式，无需实例化）：
    ok, err = QuestionValidator.schema_validate(question)
    ok, reasons = QuestionValidator.business_validate(question)
"""
from typing import List, Tuple

from pydantic import ValidationError

from core.schemas import MCQuestion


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
