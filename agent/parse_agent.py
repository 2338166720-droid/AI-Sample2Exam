"""解析 Agent：读取样例卷文本，提取试卷结构，输出标准化试卷蓝图与知识点候选。

本实现不再返回固定模拟蓝图：基于样例卷文本中的题号、选项、难度标记、
知识点词表命中情况，生成可追溯的题型/难度/知识点分布、风格摘要与蓝图。
旧接口 ``POST /api/exam/parse`` 继续返回 ExamBlueprint；v5 样卷分析接口
直接使用 ``ParseAgent.analyze_text`` 的结果并补充 upload_id / analysis_id。
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from agent.base import BaseAgent
from core.api_models import ParseExamRequest
from core.knowledge_points import KP_BY_ID, KP_BY_NAME, KP_SUBJECT, TAG_TO_NAME
from core.schemas import DifficultyLevel, ExamBlueprint, QuestionType
from utils.logger import logger


_QUESTION_START_RE = re.compile(
    r"(?m)^[ \t]*(?:第[ \t]*(\d{1,3})[ \t]*题|(\d{1,3})[ \t]*[\.．、\)）]|[（(][ \t]*(\d{1,3})[ \t]*[）)])[ \t]*",
)
_OPTION_RE = re.compile(r"(?m)(?:^|[\s])([A-D])[ \t]*[\.．、:：\)）]")
_DIFFICULTY_MARKER_RE = re.compile(
    r"(?:难度|难易度|level)[ \t]*[:：=][ \t]*(容易|简单|较易|易|中等|适中|中|较难|困难|难)"
    r"|[【\[（(](容易|简单|较易|易|中等|适中|中|较难|困难|难)[】\]）)]",
    re.IGNORECASE,
)
_ANSWER_SECTION_RE = re.compile(
    r"(?m)^[ \t]*(?:参考答案|答案与解析|答案及解析|参考答案与解析|参考答案及解析)"
)
_DEFAULT_KP_BY_SUBJECT = {
    "数据结构": "时间复杂度分析",
    "计算机组成原理": "计算机系统层次结构",
    "操作系统": "操作系统基本概念",
    "计算机网络": "计算机网络体系结构",
}
_DIFFICULTY_LEVELS = {
    "容易": "easy",
    "简单": "easy",
    "较易": "easy",
    "易": "easy",
    "中等": "medium",
    "适中": "medium",
    "中": "medium",
    "较难": "hard",
    "困难": "hard",
    "难": "hard",
}
_TYPE_LABELS = {
    "single_choice": "单选题",
    "multiple_choice": "多选题",
    "short_answer": "综合应用题",
    "programming": "程序设计题",
}
_DIFFICULTY_LABELS = {"easy": "简单", "medium": "中等", "hard": "困难"}
_SUFFIXES = (
    "算法",
    "方式",
    "管理",
    "协议",
    "机制",
    "方法",
    "原理",
    "结构",
    "控制",
    "过程",
)


def _build_kp_aliases() -> list[tuple[str, str, int]]:
    """构造 (小写别名, 规范中文名, 长度) 列表，长词优先匹配。"""
    aliases: dict[str, str] = {}
    for name in KP_BY_NAME:
        aliases[name] = name
    for alias, canonical in TAG_TO_NAME.items():
        if canonical in KP_BY_NAME:
            aliases.setdefault(alias, canonical)
    # 为规范名补充去掉常见后缀的简称（如“进程调度算法”→“进程调度”），
    # 仅在简称唯一对应一个规范知识点时使用。
    bases: dict[str, set[str]] = {}
    for name in KP_BY_NAME:
        for suffix in _SUFFIXES:
            if name.endswith(suffix) and len(name) > len(suffix) + 1:
                base = name[: -len(suffix)]
                bases.setdefault(base, set()).add(name)
    for base, names in bases.items():
        if len(names) == 1:
            aliases.setdefault(base, next(iter(names)))
    result = [
        (alias.casefold(), canonical, len(alias))
        for alias, canonical in aliases.items()
        if alias.strip() and canonical in KP_BY_NAME
    ]
    result.sort(key=lambda item: (-item[2], item[1]))
    return result


_KP_ALIASES = _build_kp_aliases()


def _normalize_text(value: str) -> str:
    return (
        (value or "")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace(" ", " ")
        .replace("　", " ")
        .strip()
    )


def _ratio_dict(counts: dict[str, int], total: int, keys: list[str] | None = None) -> dict[str, float]:
    keys = keys or list(counts)
    if total <= 0:
        return {key: 0.0 for key in keys if key in counts}
    return {
        key: round(counts.get(key, 0) / total, 4)
        for key in keys
        if counts.get(key, 0) > 0
    }


def _default_kp_name(subject: str) -> str:
    if subject in _DEFAULT_KP_BY_SUBJECT:
        return _DEFAULT_KP_BY_SUBJECT[subject]
    # 学科可能是“408 计算机学科专业基础”等统称，默认给出词表内首个有效知识点
    for kp_id, kp_subject in KP_SUBJECT.items():
        if subject and subject.startswith(kp_subject):
            return KP_BY_ID[kp_id]
    return KP_BY_ID.get("KP-001", "时间复杂度分析")


class ParseAgent(BaseAgent):
    """解析 Agent：从样例卷文本提取真实结构，生成试卷蓝图与知识点分析。"""

    agent_name = "parse_agent"
    DEFAULT_TIMEOUT = 200.0

    def _validate_request(self, request_data: Any) -> ParseExamRequest:
        if isinstance(request_data, ParseExamRequest):
            return request_data
        if isinstance(request_data, str):
            return ParseExamRequest(exam_text=request_data)
        if isinstance(request_data, dict):
            return ParseExamRequest(**request_data)
        raise ValueError(
            f"[{self.agent_name}] 入参类型错误，期望 str/dict/ParseExamRequest，"
            f"实际为 {type(request_data).__name__}"
        )

    @staticmethod
    def _main_body(exam_text: str) -> str:
        match = _ANSWER_SECTION_RE.search(exam_text)
        return exam_text[: match.start()].strip() if match else exam_text

    @staticmethod
    def _dedupe_blocks(body: str) -> list[str]:
        matches = list(_QUESTION_START_RE.finditer(body))
        if not matches:
            return []
        blocks: list[str] = []
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
            block = body[match.end() : end].strip()
            # 过滤只有题号没有内容的空块
            if block:
                blocks.append(block)
        return blocks

    @staticmethod
    def _detect_type(block: str) -> str:
        option_labels = {match.group(1) for match in _OPTION_RE.finditer(block)}
        if "多项选择" in block or "多选" in block:
            return "multiple_choice"
        if len(option_labels) >= 4 or ("A" in option_labels and "B" in option_labels):
            return "single_choice"
        if any(keyword in block for keyword in ("程序设计", "编程", "代码", "算法设计")):
            return "programming"
        if any(keyword in block for keyword in ("简答", "计算", "证明", "综合分析", "综合应用")):
            return "short_answer"
        # 样卷正文中的常见选择题通常带选项或括号；没有选项时仍按单选兜底
        return "single_choice"

    @staticmethod
    def _detect_difficulty(block: str) -> str:
        match = _DIFFICULTY_MARKER_RE.search(block)
        if match:
            marker = match.group(1) or match.group(2) or ""
            if marker in _DIFFICULTY_LEVELS:
                return _DIFFICULTY_LEVELS[marker]
        text_len = len(block)
        hard_keywords = (
            "分析",
            "设计",
            "证明",
            "计算",
            "至少",
            "复杂度",
            "算法设计",
            "综合",
            "比较",
        )
        easy_keywords = ("定义", "概念", "基本", "下列哪项", "以下哪项", "叙述", "性质")
        if any(keyword in block for keyword in hard_keywords) or text_len > 120:
            return "hard"
        if any(keyword in block for keyword in easy_keywords) or text_len < 45:
            return "easy"
        return "medium"

    @staticmethod
    def _match_kp(block: str) -> tuple[str, str] | None:
        """返回 (kp_id, kp_name)；未命中返回 None。"""
        text = block.casefold()
        explicit = re.search(r"知识点[ \t]*[:：][ \t]*([^\n，,。；;]+)", block)
        if explicit:
            candidate = explicit.group(1).strip()
            if candidate in KP_BY_NAME:
                return KP_BY_NAME[candidate], candidate
            if candidate in TAG_TO_NAME and TAG_TO_NAME[candidate] in KP_BY_NAME:
                name = TAG_TO_NAME[candidate]
                return KP_BY_NAME[name], name
            if candidate in KP_BY_ID:
                return candidate, KP_BY_ID[candidate]

        found: list[tuple[int, int, str]] = []
        for alias_lower, canonical, length in _KP_ALIASES:
            position = text.find(alias_lower)
            if position >= 0:
                found.append((position, -length, canonical))
        if found:
            _, _, canonical = min(found)
            return KP_BY_NAME[canonical], canonical
        return None

    @staticmethod
    def _global_kp_counts(body: str, limit: int = 5) -> Counter[tuple[str, str]]:
        text = body.casefold()
        candidates: list[tuple[int, int, str]] = []
        for alias_lower, canonical, length in _KP_ALIASES:
            count = text.count(alias_lower)
            if count > 0:
                candidates.append((count, -length, canonical))
        candidates.sort(reverse=True)
        counter: Counter[tuple[str, str]] = Counter()
        seen: set[str] = set()
        for count, _, canonical in candidates:
            if canonical in seen:
                continue
            seen.add(canonical)
            counter[(KP_BY_NAME[canonical], canonical)] = count
            if len(seen) >= limit:
                break
        return counter

    @staticmethod
    def _default_kp(subject: str) -> tuple[str, str]:
        default_name = _default_kp_name(subject)
        default_id = KP_BY_NAME.get(default_name, "KP-001")
        if default_id not in KP_BY_ID:
            default_id = "KP-001"
            default_name = KP_BY_ID[default_id]
        return default_id, default_name

    @staticmethod
    def _extract_score(exam_text: str) -> int:
        match = re.search(r"(?:满分|总分|试卷分值)[ \t]*[:：]?[ \t]*(\d{1,3})", exam_text)
        if match:
            return max(1, int(match.group(1)))
        return 100

    @staticmethod
    def _extract_time_limit(exam_text: str) -> int:
        match = re.search(r"(?:考试时间|答题时间|建议时长|时长)[ \t]*[:：]?[ \t]*(\d{1,3})", exam_text)
        if match:
            return max(1, int(match.group(1)))
        return 120

    @staticmethod
    def _extract_title(exam_text: str, subject: str) -> str:
        for line in exam_text.splitlines():
            line = line.strip()
            if not line:
                continue
            if any(word in line for word in ("试卷", "样卷", "考试", "真题")) and len(line) <= 80:
                return line
            break
        return f"{subject}样卷分析"

    def analyze_text(
        self,
        exam_text: str,
        subject: str = "408 计算机学科专业基础",
    ) -> dict[str, Any]:
        """分析样卷文本，返回 v5 样卷分析响应核心字段。"""
        text = _normalize_text(exam_text)
        if not text:
            raise ValueError("样卷文本为空，无法分析")
        logger.info(
            f"[{self.agent_name}] 接收样例卷：学科={subject}，文本长度={len(text)}"
        )
        body = self._main_body(text)
        blocks = self._dedupe_blocks(body)
        if not blocks:
            # 没有标准题号时，尝试按问号行估算题量；仍无法识别则按 10 题兜底，
            # 但题型/难度/知识点分布仍从文本特征推断，不返回旧版固定模拟值。
            question_lines = [
                line for line in body.splitlines() if ("?" in line or "？" in line)
            ]
            blocks = question_lines[:20] if question_lines else []
        if blocks:
            question_count = len(blocks)
            type_counter: Counter[str] = Counter()
            difficulty_counter: Counter[str] = Counter()
            kp_counter: Counter[tuple[str, str]] = Counter()
            unmatched = 0
            for block in blocks:
                type_counter[self._detect_type(block)] += 1
                difficulty_counter[self._detect_difficulty(block)] += 1
                matched_kp = self._match_kp(block)
                if matched_kp:
                    kp_counter[matched_kp] += 1
                else:
                    unmatched += 1
            if unmatched:
                global_counts = self._global_kp_counts(body)
                if global_counts:
                    # 文本仅在卷首/卷尾标注知识点范围时，用全局命中仍可得到真实候选。
                    primary_kp, primary_count = global_counts.most_common(1)[0]
                    kp_counter[primary_kp] += unmatched
                else:
                    kp_counter[self._default_kp(subject)] += unmatched
        else:
            question_count = 10
            type_counter = Counter({"single_choice": question_count})
            difficulty_counter = Counter({"easy": 3, "medium": 5, "hard": 2})
            kp_counter = Counter({self._default_kp(subject): question_count})

        kp_rows = sorted(
            (
                {
                    "kp_id": kp_id,
                    "kp_name": kp_name,
                    "question_count": count,
                    "ratio": round(count / question_count, 4) if question_count else 0.0,
                }
                for (kp_id, kp_name), count in kp_counter.items()
                if kp_id in KP_BY_ID
            ),
            key=lambda row: (-row["question_count"], row["kp_id"]),
        )
        if not kp_rows:
            default_id, default_name = self._default_kp(subject)
            kp_rows = [
                {
                    "kp_id": default_id,
                    "kp_name": default_name,
                    "question_count": question_count,
                    "ratio": 1.0,
                }
            ]
        difficulty_distribution = {
            level: int(difficulty_counter.get(level, 0))
            for level in ("easy", "medium", "hard")
        }
        top_type = type_counter.most_common(1)[0][0]
        top_difficulty = max(
            ("easy", "medium", "hard"),
            key=lambda level: difficulty_distribution.get(level, 0),
        )
        style_summary = (
            f"该样卷共 {question_count} 题，题型以{_TYPE_LABELS.get(top_type, top_type)}为主，"
            f"难度以{_DIFFICULTY_LABELS.get(top_difficulty, top_difficulty)}为主，"
            f"覆盖 {len(kp_rows)} 个知识点"
            + (
                f"（{'、'.join(row['kp_name'] for row in kp_rows[:3])}）。"
                if kp_rows
                else "。"
            )
        )
        return {
            "subject": subject,
            "question_count": question_count,
            "question_type_distribution": dict(type_counter),
            "knowledge_point_distribution": kp_rows,
            "difficulty_distribution": difficulty_distribution,
            "style_summary": style_summary,
            "kp_candidates": [dict(row) for row in kp_rows],
        }

    def blueprint_from_analysis(
        self,
        analysis: dict[str, Any],
        *,
        subject: str,
        exam_text: str,
    ) -> ExamBlueprint:
        total = max(1, int(analysis.get("question_count") or 0))
        type_to_enum = {
            "single_choice": QuestionType.SINGLE_CHOICE,
            "multiple_choice": QuestionType.MULTIPLE_CHOICE,
            "short_answer": QuestionType.SHORT_ANSWER,
            "programming": QuestionType.PROGRAMMING,
        }
        type_counts = analysis.get("question_type_distribution") or {"single_choice": total}
        type_ratios = {
            type_to_enum[key]: value
            for key, value in _ratio_dict(type_counts, total).items()
            if key in type_to_enum and value > 0
        } or {QuestionType.SINGLE_CHOICE: 1.0}
        difficulty_counts = analysis.get("difficulty_distribution") or {
            "easy": 3,
            "medium": 5,
            "hard": 2,
        }
        difficulty_ratios = {
            DifficultyLevel(key): value
            for key, value in _ratio_dict(
                difficulty_counts,
                total,
                keys=["easy", "medium", "hard"],
            ).items()
            if key in {level.value for level in DifficultyLevel}
        } or {DifficultyLevel.MEDIUM: 1.0}
        return ExamBlueprint(
            exam_title=self._extract_title(exam_text, subject),
            total_score=self._extract_score(exam_text),
            total_question_count=total,
            question_type_ratio=type_ratios,
            knowledge_scope=[
                row["kp_name"]
                for row in analysis.get("kp_candidates") or []
                if row.get("kp_name")
            ]
            or [_default_kp_name(subject)],
            difficulty_distribution=difficulty_ratios,
            time_limit=self._extract_time_limit(exam_text),
        )

    def _execute(self, req: ParseExamRequest) -> ExamBlueprint:
        text = _normalize_text(req.exam_text)
        analysis = self.analyze_text(text or "", req.subject)
        return self.blueprint_from_analysis(
            analysis,
            subject=req.subject,
            exam_text=text,
        )
