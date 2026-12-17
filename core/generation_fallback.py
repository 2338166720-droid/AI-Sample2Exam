"""P5 生成接口三级兜底调度器。

兜底顺序遵循 HJY P4 冻结口径：

1. LLM 实时生成（source=llm）
2. 预生成 LLM 缓存题（source=cache）
3. 冻结题库可用题（source=frozen）

所有层级都会过滤 ``is_placeholder=true`` 的题目；对外返回的
``QuestionDetail`` 与现有 ``/api/generation/request`` 契约保持一致。
``source`` 是 P5 新增的来源标识，不改变冻结数据文件中的 25 个字段。
"""

from __future__ import annotations

import json
import os
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from agent.question_agent import QuestionAgent
from core.knowledge_input import resolve_kp_values
from core.knowledge_points import KP_SUBJECT
from core.schemas import DifficultyLevel, MCQuestion
from core.week2_models import (
    GenerationConstraints,
    KnowledgePointView,
    MisconceptionTagView,
    OptionView,
    QuestionDetail,
)
from utils.llm_client import llm_client
from utils.logger import logger

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CACHE_PATH = (
    ROOT_DIR / "data" / "frozen" / "408" / "mvp" / "demo_llm_generation_cache_v1.jsonl"
)
DEFAULT_CACHE_TRACE_PATH = (
    ROOT_DIR / "data" / "frozen" / "408" / "mvp" / "demo_llm_generation_trace_v1.jsonl"
)
DEFAULT_TRACE_PATH = (
    ROOT_DIR / "data" / "runtime" / "mvp_generation" / "p5_live_generation_trace_v1.jsonl"
)
DEFAULT_FAILURE_PATH = (
    ROOT_DIR / "data" / "runtime" / "mvp_generation" / "p5_live_failure_samples_v1.jsonl"
)

ALLOWED_DIFFICULTY = {"easy", "medium", "hard"}
ALLOWED_BLOOM = {"remember", "understand", "apply", "analyze"}
RAW_FIELDS = {
    "stem_text",
    "options",
    "answer",
    "explanation_text",
    "primary_kp_id",
    "primary_kp_name",
    "subject",
    "question_type",
    "knowledge_points",
    "difficulty_level",
    "bloom_level",
}
SYSTEM_PROMPT = (
    "你是 408 计算机学科考研命题专家，只输出严格合法的 JSON 对象，"
    "禁止输出解释、Markdown 或 JSON 之外的字符。"
)
_WRITE_LOCK = threading.Lock()


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _question_type_cn(value: Any) -> str:
    text = str(value or "")
    return {
        "single_choice": "单选题",
        "multiple_choice": "单选题",
        "short_answer": "综合应用题",
        "programming": "综合应用题",
    }.get(text, text)


def _stem_preview(stem: str, limit: int = 160) -> str:
    return stem if len(stem) <= limit else f"{stem[: limit - 3]}..."


@dataclass
class FallbackOutcome:
    """一次生成请求的调度结果。"""

    items: list[QuestionDetail] = field(default_factory=list)
    source: Optional[str] = None
    mode: str = "none"
    note: str = ""
    attempts: list[dict[str, Any]] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return bool(self.items) and self.source in {"llm", "cache", "frozen"}

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "source": self.source,
            "mode": self.mode,
            "note": self.note,
            "items": [item.model_dump(mode="json") for item in self.items],
            "attempts": list(self.attempts),
        }


class GenerationFallback:
    """三级兜底调度器：LLM 实时 → 缓存题 → 冻结题库。"""

    def __init__(
        self,
        cache_path: str | Path | None = None,
        frozen_bank_path: str | Path | None = None,
        *,
        cache_trace_path: str | Path | None = None,
        trace_path: str | Path | None = None,
        failure_path: str | Path | None = None,
        question_bank: Any = None,
        llm_client: Any = None,
        question_agent: Any = None,
        max_workers: int = 4,
    ) -> None:
        self.cache_path = Path(
            cache_path or os.getenv("A2E_MVP_CACHE_PATH") or DEFAULT_CACHE_PATH
        )
        self.cache_trace_path = Path(
            cache_trace_path
            or os.getenv("A2E_MVP_CACHE_TRACE_PATH")
            or DEFAULT_CACHE_TRACE_PATH
        )
        self.frozen_bank_path = Path(frozen_bank_path) if frozen_bank_path else None
        self.trace_path = Path(
            trace_path or os.getenv("A2E_MVP_TRACE_PATH") or DEFAULT_TRACE_PATH
        )
        self.failure_path = Path(
            failure_path or os.getenv("A2E_MVP_FAILURE_PATH") or DEFAULT_FAILURE_PATH
        )
        self._question_bank = question_bank
        self._llm_client = llm_client
        self._question_agent = question_agent
        self.max_workers = max(1, int(max_workers))

    # ------------------------------------------------------------------
    # 通用工具
    # ------------------------------------------------------------------
    @property
    def question_bank(self):
        if self._question_bank is None:
            from app.question_bank import question_bank as global_bank

            self._question_bank = global_bank
        return self._question_bank

    def _append_jsonl(self, path: Path, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        try:
            with _WRITE_LOCK:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8", newline="\n") as handle:
                    for row in rows:
                        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        except Exception as exc:  # 落盘失败不影响主流程
            logger.warning(f"[generation_fallback] 写入 {path} 失败：{exc}")

    @staticmethod
    def _valid_options(options: Any) -> list[OptionView]:
        if not isinstance(options, list) or len(options) != 4:
            return []
        result: list[OptionView] = []
        for item in options:
            if not isinstance(item, dict) or not _nonempty(item.get("text")):
                return []
            label = str(item.get("label") or "").strip().upper()
            result.append(OptionView(label=label, text=str(item["text"]).strip()))
        if [item.label for item in result] != ["A", "B", "C", "D"]:
            return []
        return result

    @staticmethod
    def _valid_question_record(row: dict[str, Any]) -> bool:
        if bool(row.get("is_placeholder")):
            return False
        if row.get("source_type") not in {None, "seed", "kg_rag_generated"}:
            return False
        if row.get("validation_status") not in {None, "passed"}:
            return False
        if not _nonempty(row.get("stem_text") or row.get("stem")):
            return False
        if not _nonempty(row.get("explanation_text") or row.get("analysis")):
            return False
        if _question_type_cn(row.get("question_type")) == "综合应用题":
            return (
                _nonempty(row.get("answer"))
                and not row.get("options")
                and _nonempty(row.get("primary_kp_id"))
                and _nonempty(row.get("primary_kp_name"))
            )
        if str(row.get("answer") or "").strip().upper() not in {"A", "B", "C", "D"}:
            return False
        if len(GenerationFallback._valid_options(row.get("options"))) != 4:
            return False
        if not _nonempty(row.get("primary_kp_id")) or not _nonempty(
            row.get("primary_kp_name")
        ):
            return False
        return True

    def _record_to_detail(
        self,
        row: dict[str, Any],
        *,
        source: str,
        trace: dict[str, Any] | None = None,
    ) -> QuestionDetail:
        stem = str(row.get("stem_text") or row.get("stem") or "").strip()
        explanation = str(
            row.get("explanation_text") or row.get("analysis") or ""
        ).strip()
        options = self._valid_options(row.get("options"))
        knowledge_points = [
            KnowledgePointView(
                kp_id=str(item.get("kp_id") or row.get("primary_kp_id") or ""),
                kp_name=str(item.get("kp_name") or row.get("primary_kp_name") or ""),
            )
            for item in (row.get("knowledge_points") or [])
            if isinstance(item, dict) and item.get("kp_id")
        ]
        if not knowledge_points:
            knowledge_points = [
                KnowledgePointView(
                    kp_id=str(row.get("primary_kp_id") or ""),
                    kp_name=str(row.get("primary_kp_name") or ""),
                )
            ]
        tag_id = row.get("misconception_tag_id")
        tag_name = row.get("misconception_tag") or tag_id
        misconception_tags = (
            [MisconceptionTagView(tag_id=str(tag_id), tag_name=str(tag_name))]
            if tag_id
            else []
        )
        difficulty_level = (
            row.get("difficulty_level")
            if row.get("difficulty_level") in ALLOWED_DIFFICULTY
            else row.get("difficulty")
        )
        if difficulty_level not in ALLOWED_DIFFICULTY:
            difficulty_level = "medium"
        is_generated = source in {"llm", "cache"}
        source_label = (
            "llm_live" if source == "llm" else "llm_cached" if source == "cache" else "frozen_bank"
        )
        raw_type = _question_type_cn(row.get("question_type") or "single_choice")
        output_type = "single_choice" if raw_type == "单选题" else raw_type
        return QuestionDetail(
            question_id=str(row.get("question_id") or row.get("id") or ""),
            year=int(row.get("year") or 0),
            question_number=int(row.get("question_number") or 0),
            question_type=output_type,
            subject=str(row.get("subject") or ""),
            stem_preview=_stem_preview(stem),
            options=options,
            knowledge_points=knowledge_points,
            tags=list(row.get("tags") or []),
            difficulty=difficulty_level,
            bloom_level=row.get("bloom_level") if row.get("bloom_level") in ALLOWED_BLOOM else "understand",
            difficulty_source=source_label,
            bloom_level_source=source_label,
            primary_kp_id=str(row.get("primary_kp_id") or ""),
            primary_kp_name=str(row.get("primary_kp_name") or ""),
            source_type=row.get("source_type") or "kg_rag_generated",
            generation_status=row.get("generation_status") or ("llm_cached" if is_generated else "passed"),
            validation_status=row.get("validation_status") or "passed",
            is_placeholder=False,
            misconception_tags=misconception_tags,
            seed_priority=row.get("seed_priority"),
            review_status=str(row.get("review_status") or "unknown"),
            review_decision=None,
            has_images=False,
            image_count=0,
            images_available=True,
            blind_test=bool(row.get("year") == 2026),
            answer_available=True,
            stem_text=stem,
            answer=(
                str(row.get("answer") or "").strip()
                if _question_type_cn(row.get("question_type")) == "综合应用题"
                else str(row.get("answer") or "").strip().upper()
            ),
            explanation_text=explanation,
            images=[],
            image_resources=[],
            shared_context_id=str(row.get("shared_context_id") or ""),
            generation_trace=trace,
            source=source,  # type: ignore[call-arg]
        )


    # ------------------------------------------------------------------
    # 第二级：预生成缓存题
    # ------------------------------------------------------------------
    def _cache_matches(self, row: dict[str, Any], req: GenerationConstraints) -> bool:
        if not self._valid_question_record(row):
            return False
        if req.subject and row.get("subject") != req.subject:
            return False
        requested_types = {
            _question_type_cn(item) for item in (req.question_types or ["单选题"])
        }
        if _question_type_cn(row.get("question_type") or "single_choice") not in requested_types:
            return False
        if req.difficulty and row.get("difficulty_level") != req.difficulty:
            return False
        if req.knowledge_points:
            ids = {str(row.get("primary_kp_id") or "")}
            ids.update(str(item) for item in (row.get("knowledge_point_ids") or []))
            names = {str(row.get("primary_kp_name") or "")}
            names.update(
                str(item.get("kp_name") or "")
                for item in (row.get("knowledge_points") or [])
                if isinstance(item, dict)
            )
            wanted = {str(item) for item in req.knowledge_points}
            if not (wanted & (ids | names)):
                return False
        if req.misconception_tag_ids:
            if row.get("misconception_tag_id") not in set(req.misconception_tag_ids):
                return False
        row_year = int(row.get("year") or 0)
        if row_year and not (req.year_from <= row_year <= req.year_to):
            return False
        if not req.include_blind_test and row_year == 2026:
            return False
        return True

    def _select_cache(
        self,
        req: GenerationConstraints,
        *,
        desired_count: int | None = None,
    ) -> list[QuestionDetail]:
        rows = _read_jsonl(self.cache_path)
        if not rows:
            return []
        traces = {
            str(trace.get("final_question_id")): trace
            for trace in _read_jsonl(self.cache_trace_path)
            if trace.get("final_question_id")
        }
        matched = [row for row in rows if self._cache_matches(row, req)]
        needed = max(1, int(desired_count or req.count))
        if len(matched) < needed:
            return []
        rng = random.Random(req.seed) if req.seed is not None else random.Random()
        chosen = rng.sample(matched, needed)
        items: list[QuestionDetail] = []
        for row in chosen:
            question_id = str(row.get("question_id") or row.get("id") or "")
            detail = self._record_to_detail(
                row,
                source="cache",
                trace=traces.get(question_id),
            )
            if not detail.is_placeholder:
                items.append(detail)
        return items if len(items) >= req.count else []

    # ------------------------------------------------------------------
    # 第三级：冻结题库
    # ------------------------------------------------------------------
    def _frozen_row_matches(self, row: dict[str, Any], req: GenerationConstraints) -> bool:
        if not self._valid_question_record(row):
            return False
        if not req.include_fallback and row.get("source_type") == "kg_rag_deterministic_fallback":
            return False
        if req.subject and row.get("subject") != req.subject:
            return False
        requested_types = {
            _question_type_cn(item) for item in (req.question_types or ["单选题"])
        }
        if _question_type_cn(row.get("question_type") or "single_choice") not in requested_types:
            return False
        row_year = int(row.get("year") or 0)
        if row_year and not (req.year_from <= row_year <= req.year_to):
            return False
        if not req.include_blind_test and row_year == 2026:
            return False
        if req.difficulty and row.get("difficulty_level") != req.difficulty:
            if row.get("difficulty") != req.difficulty:
                return False
        if req.knowledge_points:
            ids = {str(row.get("primary_kp_id") or "")}
            ids.update(str(item) for item in (row.get("knowledge_point_ids") or []))
            names = {str(row.get("primary_kp_name") or "")}
            names.update(
                str(item.get("kp_name") or "")
                for item in (row.get("knowledge_points") or [])
                if isinstance(item, dict)
            )
            wanted = {str(item) for item in req.knowledge_points}
            if not (wanted & (ids | names)):
                return False
        if req.misconception_tag_ids:
            if row.get("misconception_tag_id") not in set(req.misconception_tag_ids):
                return False
        return True

    def _select_frozen(
        self, req: GenerationConstraints, decisions: dict[str, str]
    ) -> list[QuestionDetail]:
        if self.frozen_bank_path is not None:
            rows = [
                row
                for row in _read_jsonl(self.frozen_bank_path)
                if self._frozen_row_matches(row, req)
            ]
            rows = rows[: req.count]
            items = [
                self._record_to_detail(row, source="frozen") for row in rows
            ]
            return [item for item in items if not item.is_placeholder]
        items = self.question_bank.select_for_generation(req, decisions)
        result: list[QuestionDetail] = []
        for item in items:
            if item.is_placeholder:
                continue
            if item.validation_status not in {None, "passed"}:
                continue
            # v5 生成批次单选题统一输出 single_choice；综合题保留原题型，冻结查询接口不变。
            if item.question_type in {"单选题", "single_choice", "multiple_choice"}:
                item.question_type = "single_choice"
            item.source = "frozen"  # type: ignore[attr-defined]
            result.append(item)
        return result

    # ------------------------------------------------------------------
    # 第一级：LLM 实时生成
    # ------------------------------------------------------------------
    def _resolve_kp_entries(
        self, req: GenerationConstraints, kp_values: list[str] | None = None
    ) -> list[dict[str, str]]:
        kp_by_id: dict[str, dict[str, Any]] = getattr(
            self.question_bank, "kp_by_id", {}
        ) or {}
        by_name = {
            str(row.get("name") or row.get("kp_name") or ""): row
            for row in kp_by_id.values()
            if row.get("name") or row.get("kp_name")
        }

        def normalize(row: dict[str, Any], fallback: str = "") -> dict[str, str]:
            return {
                "kp_id": str(row.get("kp_id") or row.get("id") or fallback),
                "kp_name": str(row.get("name") or row.get("kp_name") or fallback),
                "subject": str(row.get("subject") or req.subject or ""),
            }

        selected_values = kp_values if kp_values is not None else req.knowledge_points
        if selected_values:
            entries: list[dict[str, str]] = []
            for resolved in resolve_kp_values(selected_values):
                row = kp_by_id.get(resolved.kp_id) or by_name.get(resolved.kp_name)
                normalized = normalize(row or {}, resolved.kp_id)
                normalized["subject"] = normalized["subject"] or KP_SUBJECT.get(
                    resolved.kp_id, ""
                )
                entries.append(normalized)
            return entries
        candidates = [
            row
            for row in kp_by_id.values()
            if not req.subject or row.get("subject") == req.subject
        ]
        if not candidates:
            candidates = list(kp_by_id.values())
        if not candidates:
            return [
                {
                    "kp_id": "KP-001",
                    "kp_name": "时间复杂度分析",
                    "subject": req.subject or "数据结构",
                }
            ]
        candidates.sort(
            key=lambda row: str(row.get("kp_id") or row.get("id") or "")
        )
        return [normalize(row) for row in candidates]

    def _build_llm_prompt(
        self, req: GenerationConstraints, slot: dict[str, Any]
    ) -> str:
        kp = slot["kp"]
        schema = {
            "stem_text": "题干纯文本",
            "options": [
                {"label": "A", "text": "选项内容"},
                {"label": "B", "text": "选项内容"},
                {"label": "C", "text": "选项内容"},
                {"label": "D", "text": "选项内容"},
            ],
            "answer": "A/B/C/D",
            "explanation_text": "解析纯文本",
            "primary_kp_id": kp["kp_id"],
            "primary_kp_name": kp["kp_name"],
            "subject": kp.get("subject") or req.subject or "数据结构",
            "question_type": (
                "short_answer"
                if raw.get("question_type") == "short_answer"
                else "single_choice"
            ),
            "knowledge_points": [
                {"kp_id": kp["kp_id"], "kp_name": kp["kp_name"]}
            ],
            "difficulty_level": slot["difficulty"],
            "bloom_level": "remember/understand/apply/analyze 四选一",
        }
        payload = {
            "subject": req.subject,
            "knowledge_points": req.knowledge_points,
            "difficulty": req.difficulty,
            "count": req.count,
            "seed": req.seed,
        }
        return (
            "请根据以下约束生成 1 道 408 计算机考研单选题，"
            "只返回一个严格合法的 JSON 对象，不要 Markdown 代码块，不要任何额外字段。\n"
            f"约束：\n- 知识点：{kp['kp_name']} ({kp['kp_id']})\n"
            f"- 学科：{kp.get('subject') or ''}\n- 难度：{slot['difficulty']}\n"
            f"- 请求摘要：{json.dumps(payload, ensure_ascii=False)}\n"
            f"JSON 字段必须恰好为以下 11 个键（不得缺失，不得多余）："
            f"{json.dumps(schema, ensure_ascii=False)}\n"
            "硬性要求：options 必须恰好 4 项且 label 为 A/B/C/D；answer 必须为 A/B/C/D；"
            "primary_kp_id 与 primary_kp_name 必须与约束一致；difficulty_level 必须与约束一致；"
            "bloom_level 必须是 remember/understand/apply/analyze 之一；"
            "knowledge_points 必须包含主知识点；explanation_text 必须给出解析。"
        )

    @staticmethod
    def _validate_llm_raw(
        raw: Any, slot: dict[str, Any]
    ) -> list[str]:
        issues: list[str] = []
        if not isinstance(raw, dict):
            return ["LLM 返回不是 JSON 对象"]
        keys = set(raw)
        for key in sorted(RAW_FIELDS - keys):
            issues.append(f"缺少字段 {key}")
        for key in sorted(keys - RAW_FIELDS):
            issues.append(f"多余字段 {key}")
        for key in (
            "stem_text",
            "explanation_text",
            "primary_kp_id",
            "primary_kp_name",
            "subject",
        ):
            if key in keys and not _nonempty(raw.get(key)):
                issues.append(f"{key} 为空")
        if raw.get("question_type") != "single_choice":
            issues.append("question_type 必须为 single_choice")
        if raw.get("difficulty_level") != slot["difficulty"]:
            issues.append(f"difficulty_level 应为 {slot['difficulty']}")
        if raw.get("bloom_level") not in ALLOWED_BLOOM:
            issues.append("bloom_level 不在允许范围")
        kp = slot["kp"]
        if raw.get("primary_kp_id") != kp["kp_id"]:
            issues.append("primary_kp_id 与约束不一致")
        if raw.get("primary_kp_name") != kp["kp_name"]:
            issues.append("primary_kp_name 与约束不一致")
        if not GenerationFallback._valid_options(raw.get("options")):
            issues.append("options 必须是 A/B/C/D 四项非空数组")
        if raw.get("answer") not in {"A", "B", "C", "D"}:
            issues.append("answer 必须为 A/B/C/D")
        kps = raw.get("knowledge_points")
        if not isinstance(kps, list) or not any(
            isinstance(item, dict) and item.get("kp_id") == kp["kp_id"]
            for item in kps
        ):
            issues.append("knowledge_points 未包含主知识点")
        return issues

    def _raw_to_record(
        self, raw: dict[str, Any], slot: dict[str, Any], question_id: str
    ) -> dict[str, Any]:
        kp = slot["kp"]
        stem = str(raw.get("stem_text") or "")
        explanation = str(raw.get("explanation_text") or "")
        options = raw.get("options") if isinstance(raw.get("options"), list) else []
        knowledge_points = raw.get("knowledge_points")
        if not isinstance(knowledge_points, list):
            knowledge_points = [
                {"kp_id": kp["kp_id"], "kp_name": kp["kp_name"]}
            ]
        return {
            "question_id": question_id,
            "id": question_id,
            "year": 0,
            "question_number": 0,
            "subject": str(raw.get("subject") or kp.get("subject") or ""),
            "question_type": (
                "short_answer"
                if raw.get("question_type") == "short_answer"
                else "single_choice"
            ),
            "stem_text": stem,
            "stem": stem,
            "options": options,
            "answer": str(raw.get("answer") or "").strip(),
            "explanation_text": explanation,
            "analysis": explanation,
            "primary_kp_id": str(raw.get("primary_kp_id") or kp["kp_id"]),
            "primary_kp_name": str(raw.get("primary_kp_name") or kp["kp_name"]),
            "knowledge_points": knowledge_points,
            "knowledge_point_ids": [
                str(item.get("kp_id"))
                for item in knowledge_points
                if isinstance(item, dict) and item.get("kp_id")
            ],
            "difficulty": None,
            "difficulty_level": str(raw.get("difficulty_level") or slot["difficulty"]),
            "bloom_level": str(raw.get("bloom_level") or ""),
            # P4 冻结口径：不新增 llm_generated；P5 来源由 source 字段与 trace 区分
            "source_type": "kg_rag_generated",
            "generation_status": "llm_cached",
            "validation_status": "passed",
            "is_placeholder": False,
            "misconception_tag_id": None,
            "misconception_tag": None,
        }

    def _comprehensive_prompt(
        self,
        kp: dict[str, Any],
        slot: dict[str, Any],
        req: GenerationConstraints,
    ) -> str:
        payload = {
            "subject": kp.get("subject") or req.subject or "",
            "knowledge_point": {"kp_id": kp["kp_id"], "kp_name": kp["kp_name"]},
            "difficulty": slot["difficulty"],
            "seed": req.seed,
        }
        schema = {
            "stem_text": "题干，包含完整背景、约束和需要完成的子任务",
            "options": [],
            "answer": "参考答案，必须给出完整推导或结论",
            "explanation_text": "评分要点，说明关键概念、推导步骤和易错点",
            "primary_kp_id": kp["kp_id"],
            "primary_kp_name": kp["kp_name"],
            "subject": kp.get("subject") or req.subject or "408 计算机学科专业基础",
            "question_type": "short_answer",
            "knowledge_points": [{"kp_id": kp["kp_id"], "kp_name": kp["kp_name"]}],
            "difficulty_level": slot["difficulty"],
            "bloom_level": "analyze",
        }
        return (
            "请根据以下约束生成 1 道 408 综合应用题（short_answer），"
            "只返回一个严格合法的 JSON 对象，不要 Markdown 代码块，不要额外字段。\n"
            f"约束：\n- 知识点：{kp['kp_name']} ({kp['kp_id']})\n"
            f"- 学科：{kp.get('subject') or ''}\n- 难度：{slot['difficulty']}\n"
            f"- 请求摘要：{json.dumps(payload, ensure_ascii=False)}\n"
            "JSON 字段必须恰好为以下 11 个键（不得缺失，不得多余）："
            f"{json.dumps(schema, ensure_ascii=False)}\n"
            "硬性要求：options 必须是空数组；answer 必须是完整参考答案；"
            "explanation_text 必须给出可操作的评分要点；primary_kp_id 和 primary_kp_name "
            "必须与约束一致；difficulty_level 必须与约束一致；bloom_level 必须是 analyze。"
        )

    @staticmethod
    def _validate_comprehensive_raw(raw: Any, slot: dict[str, Any]) -> list[str]:
        if not isinstance(raw, dict):
            return ["LLM 返回不是 JSON 对象"]
        keys = set(raw)
        issues = [f"缺少字段 {key}" for key in sorted(RAW_FIELDS - keys)]
        issues.extend(f"多余字段 {key}" for key in sorted(keys - RAW_FIELDS))
        for key in (
            "stem_text",
            "answer",
            "explanation_text",
            "primary_kp_id",
            "primary_kp_name",
            "subject",
        ):
            if key in keys and not _nonempty(raw.get(key)):
                issues.append(f"{key} 为空")
        if raw.get("question_type") != "short_answer":
            issues.append("question_type 必须为 short_answer")
        if raw.get("difficulty_level") != slot["difficulty"]:
            issues.append(f"difficulty_level 应为 {slot['difficulty']}")
        if raw.get("bloom_level") != "analyze":
            issues.append("bloom_level 必须为 analyze")
        kp = slot["kp"]
        if raw.get("primary_kp_id") != kp["kp_id"]:
            issues.append("primary_kp_id 与约束不一致")
        if raw.get("primary_kp_name") != kp["kp_name"]:
            issues.append("primary_kp_name 与约束不一致")
        if raw.get("options") != []:
            issues.append("综合应用题 options 必须为空数组")
        if len(str(raw.get("stem_text") or "")) < 30:
            issues.append("综合应用题题干过短")
        if len(str(raw.get("answer") or "")) < 30:
            issues.append("综合应用题参考答案过短")
        kps = raw.get("knowledge_points")
        if not isinstance(kps, list) or not any(
            isinstance(item, dict) and item.get("kp_id") == kp["kp_id"]
            for item in kps
        ):
            issues.append("knowledge_points 未包含主知识点")
        return issues

    def _llm_comprehensive_one(
        self,
        slot: dict[str, Any],
        req: GenerationConstraints,
        job_id: str,
    ) -> tuple[Optional[QuestionDetail], dict[str, Any], Optional[dict[str, Any]]]:
        index = int(slot["index"])
        kp = slot["kp"]
        question_id = f"GEN-{uuid.uuid4().hex[:12].upper()}"
        prompt = self._comprehensive_prompt(kp, slot, req)
        started = time.perf_counter()
        try:
            client = self._llm_client or llm_client
            response = client.call(
                prompt,
                system_prompt=SYSTEM_PROMPT,
                temperature=0.35,
                json_mode=True,
            )
        except Exception as exc:
            response = {
                "success": False,
                "content": "",
                "input_tokens": 0,
                "output_tokens": 0,
                "msg": str(exc),
            }
        elapsed = round(time.perf_counter() - started, 3)
        raw: Any = None
        if response.get("success"):
            try:
                raw = json.loads(str(response.get("content") or ""))
            except json.JSONDecodeError:
                raw = None
        if not response.get("success"):
            issues = [str(response.get("msg") or "LLM 调用失败")]
        else:
            issues = self._validate_comprehensive_raw(raw, slot)
        is_valid = bool(raw) and not issues
        trace = {
            "trace_id": f"p5-trace-{uuid.uuid4().hex}",
            "question_index": index,
            "request_id": job_id,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": "llm",
            "knowledge_point": kp["kp_name"],
            "primary_kp_id": kp["kp_id"],
            "difficulty": slot["difficulty"],
            "prompt": {"system": SYSTEM_PROMPT, "user": prompt},
            "prompt_version": "mvp_p5_comprehensive_agent_v1",
            "raw_response": str(response.get("content") or ""),
            "tokens": {
                "input": response.get("input_tokens", 0),
                "output": response.get("output_tokens", 0),
            },
            "elapsed_seconds": elapsed,
            "success": is_valid,
            "validation": {"is_valid": is_valid, "fail_reasons": issues},
            "error": None,
            "final_question_id": None,
            "cache_source": "live",
            "used_for_response": False,
        }
        if not is_valid:
            trace["error"] = "；".join(issues) or str(
                response.get("msg") or "LLM 未返回有效综合题"
            )
            return None, trace, self._failure_record(trace, req, question_id)
        assert isinstance(raw, dict)
        row = self._raw_to_record(raw, slot, question_id)
        row["question_id"] = question_id
        row["id"] = question_id
        trace["final_question_id"] = question_id
        detail = self._record_to_detail(row, source="llm", trace=trace)
        return detail, trace, None

    def _get_question_agent(self) -> QuestionAgent:
        """取得复用当前 LLM 客户端的真实出题 Agent。"""
        if self._question_agent is None:
            self._question_agent = QuestionAgent(
                llm_client=self._llm_client,
                workers=1,
            )
        elif self._llm_client is not None and getattr(
            self._question_agent, "_llm_client", None
        ) is None:
            self._question_agent._llm_client = self._llm_client
        return self._question_agent

    @staticmethod
    def _mc_to_record(
        question: MCQuestion, slot: dict[str, Any], index: int
    ) -> dict[str, Any]:
        """把 QuestionAgent 输出的 MCQuestion 转为 P5 QuestionDetail 行结构。"""
        kp = slot["kp"]
        kp_id = str(kp.get("kp_id") or question.primary_kp_id or "")
        kp_name = str(kp.get("kp_name") or question.knowledge_point or "")
        options = [
            {"label": label, "text": str(text)}
            for label, text in sorted((question.options or {}).items())
        ]
        analysis = str(question.analysis or "")
        return {
            "question_id": question.question_id or "",
            "id": question.question_id or "",
            "year": 0,
            "question_number": index + 1,
            "subject": str(kp.get("subject") or question.subject or ""),
            "question_type": "single_choice",
            "stem_text": question.stem,
            "stem": question.stem,
            "options": options,
            "answer": str(question.answer or "").strip().upper(),
            "explanation_text": analysis,
            "analysis": analysis,
            "primary_kp_id": kp_id,
            "primary_kp_name": kp_name,
            "knowledge_points": [{"kp_id": kp_id, "kp_name": kp_name}],
            "knowledge_point_ids": [kp_id] if kp_id else [],
            "difficulty": None,
            "difficulty_level": str(slot["difficulty"]),
            "bloom_level": question.bloom_level.value,
            # P4 冻结口径：不新增 llm_generated；P5 来源由 source 字段与 trace 区分
            "source_type": "kg_rag_generated",
            "generation_status": "llm_cached",
            "validation_status": "passed",
            "is_placeholder": False,
            "misconception_tag_id": question.misconception_tag_id,
            "misconception_tag": question.misconception_tag,
        }

    def _llm_one(
        self, slot: dict[str, Any], req: GenerationConstraints, job_id: str
    ) -> tuple[Optional[QuestionDetail], dict[str, Any], Optional[dict[str, Any]]]:
        """第一级 LLM 实时生成：通过 QuestionAgent + ValidateAgent 生成并校验单题。"""
        index = int(slot["index"])
        question_id = f"GEN-408-LIVE-{uuid.uuid4().hex[:8].upper()}"
        kp = slot["kp"]
        agent = self._get_question_agent()
        answer_target = "ABCD"[index % 4]
        started = time.perf_counter()
        try:
            question, agent_trace = agent.generate_single(
                kp.get("kp_name") or kp.get("kp_id") or "",
                DifficultyLevel(str(slot["difficulty"])),
                answer_target=answer_target,
                request_id=job_id,
                question_index=index,
            )
        except Exception as exc:
            question, agent_trace = None, {
                "request_id": job_id,
                "question_index": index,
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "knowledge_point": kp.get("kp_name"),
                "primary_kp_id": kp.get("kp_id"),
                "difficulty": slot["difficulty"],
                "prompt": None,
                "raw_response": "",
                "tokens": {"input": 0, "output": 0},
                "elapsed_seconds": round(time.perf_counter() - started, 3),
                "success": False,
                "error": f"LLM 生成异常：{exc}",
                "validation": None,
            }
        elapsed = round(time.perf_counter() - started, 3)
        validation = agent_trace.get("validation")
        is_valid = bool(
            question is not None
            and question.validation_status == "valid"
            and not question.is_placeholder
            and (validation is None or validation.get("is_valid"))
        )
        trace: dict[str, Any] = {
            "trace_id": f"p5-trace-{uuid.uuid4().hex}",
            "question_index": index,
            "request_id": job_id,
            "timestamp": agent_trace.get("timestamp")
            or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": "llm",
            "knowledge_point": kp.get("kp_name"),
            "primary_kp_id": kp.get("kp_id"),
            "difficulty": slot["difficulty"],
            "prompt": agent_trace.get("prompt") or {},
            "prompt_version": "mvp_p5_question_agent_v1",
            "raw_response": str(agent_trace.get("raw_response") or ""),
            "tokens": agent_trace.get("tokens")
            or {"input": 0, "output": 0},
            "elapsed_seconds": elapsed,
            "success": is_valid,
            "validation": validation,
            "error": None,
            "final_question_id": None,
            "cache_source": "live",
            "used_for_response": False,
        }
        if not is_valid:
            reasons: list[str] = []
            if isinstance(validation, dict):
                reasons.extend(str(item) for item in validation.get("fail_reasons") or [])
            if not reasons and agent_trace.get("error"):
                reasons.append(str(agent_trace["error"]))
            if not reasons:
                reasons.append("LLM 未返回通过自动验证的题目")
            trace["error"] = "；".join(reasons)
            return None, trace, self._failure_record(trace, req, question_id)
        assert question is not None
        question_id = str(question.question_id or question_id)
        trace["final_question_id"] = question_id
        row = self._mc_to_record(question, slot, index)
        row["question_id"] = question_id
        row["id"] = question_id
        detail = self._record_to_detail(row, source="llm", trace=trace)
        return detail, trace, None

    def _failure_record(
        self, trace: dict[str, Any], req: GenerationConstraints, question_id: str
    ) -> dict[str, Any]:
        return {
            "stage": "P5_generation_llm",
            "timestamp": trace.get("timestamp"),
            "request_id": trace.get("request_id"),
            "question_id": question_id,
            "primary_kp_id": trace.get("primary_kp_id"),
            "knowledge_point": trace.get("knowledge_point"),
            "difficulty": trace.get("difficulty"),
            "error": trace.get("error"),
            "validation": trace.get("validation"),
            "elapsed_seconds": trace.get("elapsed_seconds"),
            "prompt": trace.get("prompt"),
            "raw_response": trace.get("raw_response"),
            "request": {
                "subject": req.subject,
                "knowledge_points": req.knowledge_points,
                "difficulty": req.difficulty,
                "count": req.count,
                "seed": req.seed,
            },
        }

    def _select_llm(
        self, req: GenerationConstraints, job_id: str
    ) -> tuple[list[QuestionDetail], str]:
        requested_types = {
            _question_type_cn(item) for item in (req.question_types or ["单选题"])
        }
        requested_type_order: list[str] = []
        for item in (req.question_types or ["单选题"]):
            normalized_type = _question_type_cn(item)
            if normalized_type not in requested_type_order:
                requested_type_order.append(normalized_type)
        if "综合应用题" not in requested_types and "单选题" not in requested_types:
            return [], "当前请求题型不包含单选题，跳过 LLM 实时单选题生成"
        if req.misconception_tag_ids and "综合应用题" not in requested_types:
            return [], "请求包含误解标签过滤，跳过 LLM 实时生成，交由缓存/冻结题库兜底"
        kp_entries = self._resolve_kp_entries(req)
        if not kp_entries:
            return [], "没有可用知识点配置"
        type_counts = req.question_type_counts or {}
        kp_by_type = req.knowledge_points_by_type or {}
        slots: list[dict[str, Any]] = []
        slot_index = 0
        for question_type in requested_type_order:
            if type_counts:
                type_count = int(type_counts.get(question_type, 0))
            elif len(requested_types) == 1:
                type_count = req.count
            else:
                base_count = req.count // len(requested_types)
                remainder = req.count % len(requested_types)
                preceding_types = requested_type_order[: requested_type_order.index(question_type)]
                type_count = base_count + (1 if len(preceding_types) < remainder else 0)
            if type_count <= 0:
                continue
            type_kp_values = list(kp_by_type.get(question_type) or [])
            type_kp_entries = (
                self._resolve_kp_entries(req, type_kp_values)
                if type_kp_values
                else kp_entries
            )
            if not type_kp_entries:
                continue
            for local_index in range(type_count):
                slots.append(
                    {
                        "index": slot_index,
                        "kp": type_kp_entries[local_index % len(type_kp_entries)],
                        "difficulty": req.difficulty or "medium",
                        "question_type": (
                            "short_answer"
                            if question_type == "综合应用题"
                            else "single_choice"
                        ),
                    }
                )
                slot_index += 1
        if not slots:
            return [], "没有可生成的题型槽位"

        def _dispatch_one(slot: dict[str, Any]) -> tuple[
            Optional[QuestionDetail],
            dict[str, Any],
            Optional[dict[str, Any]],
        ]:
            if slot.get("question_type") == "short_answer":
                return self._llm_comprehensive_one(slot, req, job_id)
            return self._llm_one(slot, req, job_id)

        results: list[
            tuple[Optional[QuestionDetail], dict[str, Any], Optional[dict[str, Any]]]
        ] = []
        if len(slots) == 1:
            results.append(_dispatch_one(slots[0]))
        else:
            with ThreadPoolExecutor(
                max_workers=min(self.max_workers, len(slots))
            ) as executor:
                future_map = {
                    executor.submit(_dispatch_one, slot): slot
                    for slot in slots
                }
                for future in as_completed(future_map):
                    slot = future_map[future]
                    try:
                        results.append(future.result())
                    except Exception as exc:
                        trace = {
                            "trace_id": f"p5-trace-{uuid.uuid4().hex}",
                            "question_index": slot["index"],
                            "request_id": job_id,
                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "source": "llm",
                            "knowledge_point": slot["kp"]["kp_name"],
                            "primary_kp_id": slot["kp"]["kp_id"],
                            "difficulty": slot["difficulty"],
                            "prompt": None,
                            "raw_response": "",
                            "tokens": {"input": 0, "output": 0},
                            "elapsed_seconds": 0.0,
                            "success": False,
                            "validation": None,
                            "error": f"LLM 生成异常：{exc}",
                            "final_question_id": None,
                            "cache_source": "live",
                            "used_for_response": False,
                        }
                        results.append(
                            (None, trace, self._failure_record(trace, req, ""))
                        )
        results.sort(key=lambda item: int(item[1].get("question_index") or 0))
        items: list[QuestionDetail] = []
        traces: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []
        for detail, trace, failure in results:
            traces.append(trace)
            if detail is not None and not detail.is_placeholder:
                items.append(detail)
            if failure:
                failures.append(failure)
        accepted = bool(items)
        for trace in traces:
            trace["used_for_response"] = bool(accepted and trace.get("success"))
        self._append_jsonl(self.trace_path, traces)
        self._append_jsonl(self.failure_path, failures)
        if not accepted:
            return [], "LLM 未生成有效题，降级到缓存题"
        if len(items) == req.count:
            return items, ""
        return items, f"LLM 部分成功：有效题 {len(items)}/{req.count}"

    def generate(
        self,
        req: GenerationConstraints,
        decisions: dict[str, str] | None = None,
        job_id: str | None = None,
    ) -> FallbackOutcome:
        decisions = decisions or {}
        job_id = job_id or f"generation-{uuid.uuid4().hex}"
        attempts: list[dict[str, Any]] = []
        try:
            llm_items, llm_reason = self._select_llm(req, job_id)
            attempts.append(
                {
                    "tier": "llm",
                    "source": "llm",
                    "count": len(llm_items),
                    "success": bool(llm_items),
                    "reason": llm_reason or "ok",
                }
            )
            if llm_items:
                live_items = llm_items[: req.count]
                if len(live_items) == req.count:
                    return FallbackOutcome(
                        items=live_items,
                        source="llm",
                        mode="llm_live_generation",
                        note="LLM 实时生成成功。",
                        attempts=attempts,
                    )

                remaining = req.count - len(live_items)
                fallback_items: list[QuestionDetail] = []
                fallback_sources: list[str] = []
                try:
                    cache_candidates = self._select_cache(
                        req, desired_count=remaining
                    )
                    attempts.append(
                        {
                            "tier": "cache",
                            "source": "cache",
                            "count": len(cache_candidates),
                            "success": bool(cache_candidates),
                            "reason": (
                                "ok"
                                if cache_candidates
                                else "缓存可用题不足或不可用"
                            ),
                        }
                    )
                    if cache_candidates:
                        fallback_items.extend(cache_candidates)
                        fallback_sources.append("缓存题")
                except Exception as exc:
                    logger.warning(f"[generation_fallback] 缓存补齐失败：{exc}")
                    attempts.append(
                        {
                            "tier": "cache",
                            "source": "cache",
                            "count": 0,
                            "success": False,
                            "reason": f"异常：{exc}",
                        }
                    )

                if len(fallback_items) < remaining:
                    try:
                        frozen_candidates = self._select_frozen(req, decisions)
                        attempts.append(
                            {
                                "tier": "frozen",
                                "source": "frozen",
                                "count": len(frozen_candidates),
                                "success": bool(frozen_candidates),
                                "reason": (
                                    "ok"
                                    if frozen_candidates
                                    else "冻结题库无满足约束题目"
                                ),
                            }
                        )
                        if frozen_candidates:
                            fallback_items.extend(frozen_candidates)
                            fallback_sources.append("冻结题库")
                    except Exception as exc:
                        logger.warning(
                            f"[generation_fallback] 冻结题库补齐失败：{exc}"
                        )
                        attempts.append(
                            {
                                "tier": "frozen",
                                "source": "frozen",
                                "count": 0,
                                "success": False,
                                "reason": f"异常：{exc}",
                            }
                        )

                seen_ids = {
                    str(item.question_id or item.id or "") for item in live_items
                }
                combined_items = list(live_items)
                for item in fallback_items:
                    if len(combined_items) >= req.count:
                        break
                    question_id = str(item.question_id or item.id or "")
                    if not question_id or question_id in seen_ids:
                        continue
                    combined_items.append(item)
                    seen_ids.add(question_id)

                filled = len(combined_items) - len(live_items)
                if filled:
                    note = (
                        f"LLM 部分成功：有效题 {len(live_items)}/{req.count}；"
                        f"已用 {'/'.join(fallback_sources)} 补齐 {filled} 道。"
                    )
                    return FallbackOutcome(
                        items=combined_items[: req.count],
                        source="llm",
                        mode="llm_partial_fallback",
                        note=note,
                        attempts=attempts,
                    )

                return FallbackOutcome(
                    items=live_items,
                    source="llm",
                    mode="llm_live_generation",
                    note=(
                        f"LLM 部分成功：有效题 {len(live_items)}/{req.count}；"
                        "缓存与冻结题库无可补齐题目。"
                    ),
                    attempts=attempts,
                )
        except Exception as exc:
            logger.warning(f"[generation_fallback] LLM 层异常：{exc}")
            attempts.append(
                {
                    "tier": "llm",
                    "source": "llm",
                    "count": 0,
                    "success": False,
                    "reason": f"异常：{exc}",
                }
            )
        try:
            cache_items = self._select_cache(req)
            attempts.append(
                {
                    "tier": "cache",
                    "source": "cache",
                    "count": len(cache_items),
                    "success": bool(cache_items),
                    "reason": "ok" if cache_items else "缓存可用题不足或不可用",
                }
            )
            if cache_items:
                return FallbackOutcome(
                    items=cache_items[: req.count],
                    source="cache",
                    mode="llm_cache_fallback",
                    note="LLM 实时生成不可用，已降级为预生成缓存题。",
                    attempts=attempts,
                )
        except Exception as exc:
            logger.warning(f"[generation_fallback] 缓存层异常：{exc}")
            attempts.append(
                {
                    "tier": "cache",
                    "source": "cache",
                    "count": 0,
                    "success": False,
                    "reason": f"异常：{exc}",
                }
            )
        try:
            frozen_items = self._select_frozen(req, decisions)
            attempts.append(
                {
                    "tier": "frozen",
                    "source": "frozen",
                    "count": len(frozen_items),
                    "success": bool(frozen_items),
                    "reason": "ok" if frozen_items else "冻结题库无满足约束题目",
                }
            )
            if frozen_items:
                return FallbackOutcome(
                    items=frozen_items[: req.count],
                    source="frozen",
                    mode="frozen_bank_retrieval_demo",
                    note="LLM 与缓存题均不可用，已降级为冻结题库检索结果。",
                    attempts=attempts,
                )
        except Exception as exc:
            logger.warning(f"[generation_fallback] 冻结题库层异常：{exc}")
            attempts.append(
                {
                    "tier": "frozen",
                    "source": "frozen",
                    "count": 0,
                    "success": False,
                    "reason": f"异常：{exc}",
                }
            )
        return FallbackOutcome(
            items=[],
            source=None,
            mode="generation_failed",
            note="生成失败：当前约束下没有可用题目，请放宽学科、知识点、难度或年份条件。",
            attempts=attempts,
        )


generation_fallback = GenerationFallback()
