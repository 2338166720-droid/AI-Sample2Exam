from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

from core.week2_models import (
    ComposeParameters,
    ComposeResult,
    ConstraintCheck,
    KnowledgePointView,
    QuestionDetail,
    QuestionFacets,
    QuestionListItem,
)
from core.misconception_tags import TAG_BY_ID, TAG_DETAIL, TAG_STATUS


ROOT_DIR = Path(__file__).resolve().parents[1]
FROZEN_DIR = ROOT_DIR / "data" / "frozen" / "408"
QUESTION_FILE = FROZEN_DIR / "question_bank_v3" / "408_question_bank_v3.jsonl"
KNOWLEDGE_FILE = FROZEN_DIR / "408_knowledge_points_final_v1_locked.jsonl"
GOLD_FILE = FROZEN_DIR / "evaluation" / "408_gold_samples_v2_frozen_v1.jsonl"
GENERATION_TRACE_FILE = (
    FROZEN_DIR / "question_bank_v3" / "kg_rag_generation_trace_v3.jsonl"
)
PLACEHOLDER_FILE = (
    FROZEN_DIR / "question_bank_v3" / "placeholder_question_ids_v1.csv"
)
# MVP 冻结题集（60 道，HJY P1 契约）
MVP_SUBSET_FILE = (
    ROOT_DIR
    / "docs"
    / "integration"
    / "hjy-week4"
    / "mvp"
    / "mvp_question_subset_v1.jsonl"
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _difficulty_from_gold(value: Any) -> str | None:
    if not isinstance(value, (int, float)):
        return None
    if value <= 2:
        return "easy"
    if value <= 3:
        return "medium"
    return "hard"


def _bloom_value(value: Any) -> str | None:
    mapping = {
        "记忆": "remember",
        "理解": "understand",
        "应用": "apply",
        "分析": "analyze",
        "评价": "evaluate",
        "创造": "create",
    }
    return mapping.get(value) if isinstance(value, str) else None


class FrozenQuestionBank:
    def __init__(self) -> None:
        self.records = read_jsonl(QUESTION_FILE)
        with PLACEHOLDER_FILE.open(encoding="utf-8-sig", newline="") as handle:
            self.placeholder_ids = {
                row["question_id"]
                for row in csv.DictReader(handle)
                if row.get("is_placeholder", "").lower() == "true"
            }
        for index, row in enumerate(self.records, start=1):
            row["id"] = row.get("id") or row.get("question_id")
            row["stem_text"] = row.get("stem_text") or row.get("stem") or ""
            row["explanation_text"] = (
                row.get("explanation_text")
                or row.get("analysis")
                or ""
            )
            row["year"] = int(row.get("year") or 0)
            row["question_number"] = int(
                row.get("question_number")
                or row.get("source_number")
                or index
            )
            knowledge_points = row.get("knowledge_points")
            if not knowledge_points and row.get("primary_kp_id"):
                knowledge_points = [
                    {
                        "kp_id": row["primary_kp_id"],
                        "kp_name": row.get("primary_kp_name") or "",
                    }
                ]
            row["knowledge_points"] = knowledge_points or []
            row["knowledge_point_ids"] = row.get("knowledge_point_ids") or [
                item["kp_id"]
                for item in row["knowledge_points"]
                if item.get("kp_id")
            ]
            row["tags"] = row.get("tags") or []
            row["images"] = row.get("images") or []
            row["answer_available"] = row.get("answer_available", True)
            row["is_placeholder"] = bool(
                row.get("is_placeholder")
                or row.get("source_type") == "kg_rag_deterministic_fallback"
                or row["id"] in self.placeholder_ids
            )
        self.knowledge_points = read_jsonl(KNOWLEDGE_FILE)
        self.gold = {row["id"]: row for row in read_jsonl(GOLD_FILE)}
        self.seed_by_id = {
            row["id"]: row
            for row in self.records
            if row.get("source_type") == "seed"
        }
        self.generation_trace_by_id = (
            {
                row["question_id"]: row
                for row in read_jsonl(GENERATION_TRACE_FILE)
            }
            if GENERATION_TRACE_FILE.exists()
            else {}
        )
        self.misconception_by_id = {
            tag_id: {
                **TAG_DETAIL[tag_id],
                "tag_id": tag_id,
                "tag_name": tag_name,
                "status": TAG_STATUS.get(tag_id, "draft"),
            }
            for tag_id, tag_name in TAG_BY_ID.items()
        }
        self.by_id = {row["id"]: row for row in self.records}
        self.kp_by_id = {row["kp_id"]: row for row in self.knowledge_points}
        # MVP 冻结题集：文件缺失时 mvp_ids 为空，mvp_only 查询返回空列表
        self.mvp_ids = (
            {row["question_id"] for row in read_jsonl(MVP_SUBSET_FILE)}
            if MVP_SUBSET_FILE.exists()
            else set()
        )

    def _question_type(self, record: dict[str, Any]) -> str:
        value = record.get("question_type", "")
        if value in {"单选题", "single_choice", "multiple_choice"}:
            return "单选题"
        if value in {"综合应用题", "short_answer", "programming"}:
            return "综合应用题"
        return value

    def _review_decision_text(self, decisions: dict[str, str], question_id: str) -> str | None:
        return decisions.get(question_id)

    def _images(self, record: dict[str, Any]) -> list[str]:
        return [str(image) for image in (record.get("images") or []) if image]

    def images_for(self, record: dict[str, Any]) -> list[str]:
        return self._images(record)

    def resolve_image_path(self, image: str) -> Path | None:
        path = (FROZEN_DIR / image).resolve()
        images_root = (FROZEN_DIR / "images").resolve()
        if images_root not in path.parents:
            return None
        if path.suffix.lower() == ".svg":
            preview = path.with_suffix(".png")
            return preview if preview.exists() else None
        return path if path.exists() else None

    def _images_available(self, record: dict[str, Any]) -> bool:
        images = self._images(record)
        if not images:
            return True
        return all(self.resolve_image_path(image) is not None for image in images)

    @staticmethod
    def image_usage(image: str) -> str:
        name = Path(image).name.lower()
        if "_explanation_" in name:
            return "explanation"
        if "_stem_" in name or "_raw." in name:
            return "stem"
        if any(f"_{letter.lower()}." in name for letter in "abcd"):
            return "option"
        return "other"

    def _kp_views(self, record: dict[str, Any]) -> list[KnowledgePointView]:
        result: list[KnowledgePointView] = []
        for knowledge_point in record.get("knowledge_points") or []:
            kp_id = knowledge_point.get("kp_id") or ""
            if not kp_id:
                continue
            result.append(
                KnowledgePointView(
                    kp_id=kp_id,
                    kp_name=knowledge_point.get("kp_name")
                    or self.kp_by_id.get(kp_id, {}).get("name", kp_id),
                )
            )
        return result

    def _difficulty(self, record: dict[str, Any]) -> str | None:
        direct = record.get("difficulty_level") or record.get("difficulty")
        if direct in {"easy", "medium", "hard"}:
            return direct
        seed = self.seed_by_id.get(record["id"])
        if seed and seed.get("difficulty_level"):
            return seed["difficulty_level"]
        gold = self.gold.get(record["id"], {})
        return _difficulty_from_gold(gold.get("difficulty"))

    def _bloom(self, record: dict[str, Any]) -> str | None:
        direct = record.get("bloom_level")
        if direct in {
            "remember",
            "understand",
            "apply",
            "analyze",
            "evaluate",
            "create",
        }:
            return direct
        seed = self.seed_by_id.get(record["id"])
        if seed and seed.get("bloom_level"):
            return seed["bloom_level"]
        gold = self.gold.get(record["id"], {})
        return _bloom_value(gold.get("bloom_level"))

    def _misconception_views(self, record: dict[str, Any]):
        from core.week2_models import MisconceptionTagView

        direct_id = record.get("misconception_tag_id")
        if direct_id:
            return [
                MisconceptionTagView(
                    tag_id=direct_id,
                    tag_name=(
                        record.get("misconception_tag")
                        or self.misconception_by_id.get(direct_id, {}).get(
                            "tag_name",
                            direct_id,
                        )
                    ),
                )
            ]
        seed = self.seed_by_id.get(record["id"])
        if not seed or not seed.get("misconception_tag_id"):
            return []
        tag = self.misconception_by_id.get(seed["misconception_tag_id"], {})
        return [
            MisconceptionTagView(
                tag_id=seed["misconception_tag_id"],
                tag_name=seed.get("misconception_tag")
                or tag.get("tag_name", seed["misconception_tag_id"]),
            )
        ]

    def to_list_item(self, record: dict[str, Any], decisions: dict[str, str]) -> QuestionListItem:
        images = self._images(record)
        stem = record.get("stem_text") or ""
        return QuestionListItem(
            question_id=record["id"],
            year=record["year"],
            question_number=record["question_number"],
            question_type=self._question_type(record),
            subject=record["subject"],
            stem_preview=stem if len(stem) <= 160 else f"{stem[:157]}...",
            options=record.get("options") or [],
            knowledge_points=self._kp_views(record),
            tags=record.get("tags") or [],
            difficulty=self._difficulty(record),
            bloom_level=self._bloom(record),
            difficulty_source=(
                "question_bank_v3"
                if record.get("difficulty_level") or record.get("difficulty")
                else (self.seed_by_id.get(record["id"]) or {}).get("difficulty_source")
            ),
            bloom_level_source=(
                "question_bank_v3"
                if record.get("bloom_level")
                else (self.seed_by_id.get(record["id"]) or {}).get("bloom_level_source")
            ),
            primary_kp_id=record.get("primary_kp_id"),
            primary_kp_name=record.get("primary_kp_name"),
            source_type=record.get("source_type"),
            generation_status=record.get("generation_status"),
            validation_status=record.get("validation_status"),
            is_placeholder=bool(record.get("is_placeholder")),
            misconception_tags=self._misconception_views(record),
            seed_priority=(self.seed_by_id.get(record["id"]) or {}).get("seed_priority"),
            review_status=record.get("review_status") or "unknown",
            review_decision=self._review_decision_text(decisions, record["id"]),
            has_images=bool(images),
            image_count=len(images),
            images_available=self._images_available(record),
            blind_test=record.get("year") == 2026,
            answer_available=bool(record.get("answer_available")),
        )

    def to_detail(self, record: dict[str, Any], decisions: dict[str, str]) -> QuestionDetail:
        from core.week2_models import QuestionImageView

        item = self.to_list_item(record, decisions)
        images = self._images(record)
        return QuestionDetail(
            **item.model_dump(),
            stem_text=record.get("stem_text") or "",
            answer=str(record.get("answer") or ""),
            explanation_text=record.get("explanation_text") or "",
            images=images,
            image_resources=[
                QuestionImageView(
                    path=image,
                    url=f"/api/questions/{record['id']}/images/{index}",
                    usage=self.image_usage(image),
                    media_type=(
                        "image/png"
                        if image.lower().endswith(".svg")
                        else "image/jpeg"
                        if image.lower().endswith((".jpg", ".jpeg"))
                        else "image/png"
                    ),
                    available=self.resolve_image_path(image) is not None,
                )
                for index, image in enumerate(images)
            ],
            shared_context_id=record.get("shared_context_id") or "",
            generation_trace=self.generation_trace_by_id.get(record["id"]),
        )

    def get(self, question_id: str) -> dict[str, Any] | None:
        return self.by_id.get(question_id)

    def _normalize_type_filter(self, value: str | None) -> str | None:
        if not value:
            return None
        return {
            "multiple_choice": "单选题",
            "single_choice": "单选题",
            "short_answer": "综合应用题",
            "programming": "综合应用题",
        }.get(value, value)

    def _matches(
        self,
        record: dict[str, Any],
        *,
        subject: str | None = None,
        question_type: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        knowledge_point: str | None = None,
        search: str | None = None,
        review_status: str | None = None,
        validation_status: str | None = None,
        has_images: bool | None = None,
        difficulty: str | None = None,
        bloom_level: str | None = None,
        mvp_only: bool = False,
        include_blind_test: bool = True,
        include_fallback: bool = False,
        source_type: str | None = None,
        is_placeholder: bool | None = None,
    ) -> bool:
        if mvp_only and record.get("id") not in self.mvp_ids:
            return False
        if not include_blind_test and record.get("year") == 2026:
            return False
        if subject and record.get("subject") != subject:
            return False
        normalized_type = self._normalize_type_filter(question_type)
        if normalized_type and self._question_type(record) != normalized_type:
            return False
        record_year = int(record.get("year") or 0)
        if year_from is not None and record_year and record_year < year_from:
            return False
        if year_to is not None and record_year and record_year > year_to:
            return False
        if source_type and record.get("source_type") != source_type:
            return False
        placeholder = bool(record.get("is_placeholder"))
        if is_placeholder is None:
            if placeholder and not (include_fallback or source_type):
                return False
        elif placeholder is not is_placeholder:
            return False
        if (
            not include_fallback
            and not source_type
            and is_placeholder is not True
            and record.get("source_type") == "kg_rag_deterministic_fallback"
        ):
            return False
        if review_status and record.get("review_status") != review_status:
            return False
        if validation_status and record.get("validation_status") != validation_status:
            return False
        if has_images is not None and bool(self._images(record)) is not has_images:
            return False
        if difficulty and self._difficulty(record) != difficulty:
            return False
        if bloom_level and self._bloom(record) != bloom_level:
            return False
        if knowledge_point:
            kp_ids = set(record.get("knowledge_point_ids") or [])
            kp_names = {item.get("kp_name") for item in record.get("knowledge_points") or []}
            if knowledge_point not in kp_ids and knowledge_point not in kp_names:
                return False
        if search:
            haystack = " ".join(
                [
                    record.get("id") or "",
                    record.get("stem_text") or "",
                    record.get("subject") or "",
                    " ".join(record.get("tags") or []),
                    " ".join(
                        item.get("kp_name") or ""
                        for item in record.get("knowledge_points") or []
                    ),
                ]
            ).lower()
            if search.lower() not in haystack:
                return False
        return True

    def list_questions(
        self,
        *,
        page: int,
        page_size: int,
        subject: str | None = None,
        question_type: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        knowledge_point: str | None = None,
        search: str | None = None,
        review_status: str | None = None,
        validation_status: str | None = None,
        has_images: bool | None = None,
        difficulty: str | None = None,
        bloom_level: str | None = None,
        mvp_only: bool = False,
        include_fallback: bool = False,
        source_type: str | None = None,
        is_placeholder: bool | None = None,
        sort: str = "year_desc",
        decisions: dict[str, str] | None = None,
    ) -> tuple[list[QuestionListItem], int, dict[str, Any]]:
        decisions = decisions or {}
        rows = [
            record
            for record in self.records
            if self._matches(
                record,
                subject=subject,
                question_type=question_type,
                year_from=year_from,
                year_to=year_to,
                knowledge_point=knowledge_point,
                search=search,
                review_status=review_status,
                validation_status=validation_status,
                has_images=has_images,
                difficulty=difficulty,
                bloom_level=bloom_level,
                mvp_only=mvp_only,
                include_fallback=include_fallback,
                source_type=source_type,
                is_placeholder=is_placeholder,
            )
        ]
        reverse = sort.endswith("_desc")
        if sort.startswith("year"):
            rows.sort(key=lambda row: (row["year"], row["question_number"]), reverse=reverse)
        elif sort.startswith("subject"):
            rows.sort(key=lambda row: (row["subject"], row["year"], row["question_number"]), reverse=reverse)
        elif sort.startswith("review"):
            rows.sort(key=lambda row: (decisions.get(row["id"], row["review_status"]),), reverse=reverse)
        else:
            rows.sort(key=lambda row: (row["year"], row["question_number"]), reverse=True)

        total = len(rows)
        start = (page - 1) * page_size
        items = [self.to_list_item(row, decisions) for row in rows[start : start + page_size]]
        stats = {
            "filtered_total": total,
            "dataset_total": len(self.records),
            "blind_test_total": sum(row["year"] == 2026 for row in self.records),
            "image_gap_total": sum(
                bool(self._images(row)) and not self._images_available(row)
                for row in self.records
            ),
            "difficulty_metadata_total": sum(self._difficulty(row) is not None for row in self.records),
        }
        return items, total, stats

    def facets(
        self,
        decisions: dict[str, str] | None = None,
        mvp_only: bool = False,
    ) -> QuestionFacets:
        rows = [
            row
            for row in self.records
            if not mvp_only or row.get("id") in self.mvp_ids
        ]
        return QuestionFacets(
            subjects=dict(Counter(row["subject"] for row in rows)),
            question_types=dict(Counter(self._question_type(row) for row in rows)),
            years={str(year): count for year, count in sorted(Counter(row["year"] for row in rows).items())},
            review_statuses=dict(Counter(row.get("review_status", "unknown") for row in rows)),
            validation_statuses=dict(
                Counter(row.get("validation_status", "unknown") for row in rows)
            ),
            difficulty_levels=dict(
                Counter(
                    self._difficulty(row)
                    for row in rows
                    if self._difficulty(row)
                )
            ),
            bloom_levels=dict(
                Counter(
                    self._bloom(row)
                    for row in rows
                    if self._bloom(row)
                )
            ),
            knowledge_points=[
                KnowledgePointView(kp_id=row["kp_id"], kp_name=row["name"])
                for row in sorted(self.knowledge_points, key=lambda item: item["kp_id"])
            ],
            misconception_tags=[
                {
                    "tag_id": row["tag_id"],
                    "tag_name": row["tag_name"],
                }
                for row in sorted(
                    self.misconception_by_id.values(),
                    key=lambda item: item["tag_id"],
                )
            ],
        )

    def select_for_generation(
        self,
        constraints: "GenerationConstraints",
        decisions: dict[str, str],
    ) -> list[QuestionDetail]:
        from core.week2_models import GenerationConstraints
        from app.rag_service import rag_search

        requested_types = {
            self._normalize_type_filter(item) or str(item)
            for item in (constraints.question_types or ["单选题"])
        }
        rows = [
            record
            for record in self.records
            if self._matches(
                record,
                subject=constraints.subject,
                question_type=",".join(constraints.question_types) if len(constraints.question_types) == 1 else None,
                year_from=constraints.year_from,
                year_to=constraints.year_to,
                knowledge_point=constraints.knowledge_points[0] if len(constraints.knowledge_points) == 1 else None,
                difficulty=constraints.difficulty,
                include_blind_test=constraints.include_blind_test,
                include_fallback=constraints.include_fallback,
            )
            and not record.get("is_placeholder")
            and self._question_type(record) in requested_types
            and (
                not constraints.knowledge_points
                or bool(set(record.get("knowledge_point_ids") or []) & set(constraints.knowledge_points))
                or any(
                    item.get("kp_name") in constraints.knowledge_points
                    for item in record.get("knowledge_points") or []
                )
            )
            and (
                not constraints.misconception_tag_ids
                or (
                    record.get("misconception_tag_id")
                    in constraints.misconception_tag_ids
                )
            )
        ]
        kp_names = [
            self.kp_by_id[kp_id]["name"]
            for kp_id in constraints.knowledge_points
            if kp_id in self.kp_by_id
        ]
        tag_names = [
            self.misconception_by_id[tag_id]["tag_name"]
            for tag_id in constraints.misconception_tag_ids
            if tag_id in self.misconception_by_id
        ]
        query = " ".join(kp_names + tag_names)
        _, retrieved = rag_search.search(
            query,
            top=max(constraints.count, len(rows)),
            subject=constraints.subject,
            kp_ids=set(constraints.knowledge_points),
            difficulty=constraints.difficulty,
            misconception_tag_ids=set(constraints.misconception_tag_ids),
        )
        score_by_id = {item["question_id"]: item["score"] for item in retrieved}
        rows.sort(
            key=lambda record: (
                score_by_id.get(record["id"], -1),
                self.seed_by_id.get(record["id"], {}).get("seed_priority", "P9"),
                record["year"],
            ),
            reverse=True,
        )
        rows = rows[: constraints.count]
        return [self.to_detail(row, decisions) for row in rows]

    @staticmethod
    def allocate_counts(total: int, ratios: dict[str, float], allowed: Iterable[str]) -> dict[str, int]:
        if total <= 0:
            return {}
        allowed_set = set(allowed)
        positive = {
            key: float(value)
            for key, value in (ratios or {}).items()
            if key in allowed_set and value is not None and float(value) > 0
        }
        if not positive:
            return {}
        weight_sum = sum(positive.values())
        raw = {key: total * value / weight_sum for key, value in positive.items()}
        result = {key: math.floor(value) for key, value in raw.items()}
        remaining = total - sum(result.values())
        for key in sorted(
            positive,
            key=lambda item: (-(raw[item] - result[item]), str(item)),
        )[:remaining]:
            result[key] += 1
        return {key: value for key, value in result.items() if value > 0}

    def compose(
        self,
        params: ComposeParameters,
        decisions: dict[str, str],
        *,
        candidate_records: list[dict[str, Any]] | None = None,
    ) -> ComposeResult:
        approved_ids = {
            question_id
            for question_id, decision in decisions.items()
            if decision == "approve"
        }
        explicit_pool_ids = set(params.question_pool_ids)
        if candidate_records is not None:
            # v5 当前生成批次：仅使用调用方传入的批次候选题，过滤占位题与未通过题。
            candidates = [
                row
                for row in candidate_records
                if not row.get("is_placeholder")
                and (
                    not params.only_approved
                    or row["id"] in approved_ids
                )
                and (not explicit_pool_ids or row["id"] in explicit_pool_ids)
            ]
        else:
            candidates = [
                row
                for row in self.records
                if params.year_from <= row["year"] <= params.year_to
                and (params.include_blind_test or row["year"] != 2026)
                and (
                    params.include_fallback
                    or row.get("source_type") != "kg_rag_deterministic_fallback"
                )
                and not row.get("is_placeholder")
                and (not params.only_approved or row["id"] in approved_ids)
                and (not explicit_pool_ids or row["id"] in explicit_pool_ids)
            ]
        candidate_types = {row["id"]: self._question_type(row) for row in candidates}
        subject_counts = self.allocate_counts(
            params.question_count,
            params.subject_ratios,
            sorted({row["subject"] for row in candidates}),
        )
        type_counts = self.allocate_counts(
            params.question_count,
            params.question_type_ratios,
            sorted(set(candidate_types.values())),
        )
        rng = random.Random(params.seed)
        selected: list[dict[str, Any]] = []
        selected_ids: set[str] = set()

        subject_remaining = dict(subject_counts)
        type_remaining = dict(type_counts)
        requested_kps = set(params.knowledge_point_ids)
        covered_kps: set[str] = set()
        while len(selected) < params.question_count:
            viable_pairs: list[tuple[int, str, str, int]] = []
            for subject, remaining_subject in subject_remaining.items():
                if remaining_subject <= 0:
                    continue
                for question_type, remaining_type in type_remaining.items():
                    if remaining_type <= 0:
                        continue
                    available = sum(
                        1
                        for row in candidates
                        if row["subject"] == subject
                        and candidate_types[row["id"]] == question_type
                        and row["id"] not in selected_ids
                    )
                    if available:
                        coverage_gain = len(
                            requested_kps & {
                                kp_id
                                for row in candidates
                                if row["subject"] == subject
                                and candidate_types[row["id"]] == question_type
                                and row["id"] not in selected_ids
                                for kp_id in row.get("knowledge_point_ids") or []
                            }
                            - covered_kps
                        )
                        viable_pairs.append(
                            (
                                min(remaining_subject, remaining_type) * 100
                                + available
                                + coverage_gain * 1_000_000,
                                subject,
                                question_type,
                                coverage_gain,
                            )
                        )
            if not viable_pairs:
                break
            _, subject, question_type, coverage_gain = max(viable_pairs)
            pool = [
                row
                for row in candidates
                if row["subject"] == subject
                and candidate_types[row["id"]] == question_type
                and row["id"] not in selected_ids
            ]
            if coverage_gain:
                coverage_pool = [
                    row
                    for row in pool
                    if set(row.get("knowledge_point_ids") or []) & (requested_kps - covered_kps)
                ]
                if coverage_pool:
                    pool = coverage_pool
            weights = [
                1.0
                + sum(
                    params.personalization_weights.get(kp_id, 0.0)
                    for kp_id in row.get("knowledge_point_ids") or []
                )
                * 10.0
                for row in pool
            ]
            record = rng.choices(pool, weights=weights, k=1)[0]
            selected.append(record)
            selected_ids.add(record["id"])
            covered_kps.update(record.get("knowledge_point_ids") or [])
            subject_remaining[subject] -= 1
            type_remaining[question_type] -= 1

        for record in candidates:
            if len(selected) >= params.question_count:
                break
            if record["id"] in selected_ids:
                continue
            selected.append(record)
            selected_ids.add(record["id"])

        selected_items = [self.to_list_item(row, decisions) for row in selected]
        actual_subjects = dict(Counter(row["subject"] for row in selected))
        actual_types = dict(
            Counter(candidate_types.get(row["id"], self._question_type(row)) for row in selected)
        )
        covered = {
            kp_id
            for row in selected
            for kp_id in row.get("knowledge_point_ids") or []
        }
        requested_covered = covered & requested_kps
        coverage_rate = (
            len(requested_covered) / len(requested_kps)
            if requested_kps
            else (1.0 if selected else 0.0)
        )
        score_per_type = params.score_per_type

        def _score_for(row: dict[str, Any]) -> float:
            qtype = candidate_types.get(row["id"], self._question_type(row))
            raw_type = row.get("question_type")
            for key in (qtype, raw_type):
                if key in score_per_type:
                    return float(score_per_type[key])
            return float(score_per_type.get("单选题", 2))

        actual_score = sum(_score_for(row) for row in selected)
        calibrated = [self._difficulty(row) for row in selected if self._difficulty(row)]
        calibration_rate = len(calibrated) / len(selected) if selected else 0.0
        calibrated_distribution = dict(Counter(calibrated))

        checks = [
            ConstraintCheck(
                name="题量",
                expected=params.question_count,
                actual=len(selected),
                passed=len(selected) == params.question_count,
                message="题量满足要求" if len(selected) == params.question_count else "候选题目不足",
            ),
            ConstraintCheck(
                name="总分",
                expected=params.total_score,
                actual=actual_score,
                passed=abs(actual_score - params.total_score) < 0.01,
                message=(
                    "按当前题型分值计算与目标一致"
                    if abs(actual_score - params.total_score) < 0.01
                    else "按当前题型分值计算与目标不一致，需调整题量或分值"
                ),
            ),
            ConstraintCheck(
                name="四科分布",
                expected=subject_counts,
                actual=actual_subjects,
                passed=all(actual_subjects.get(key, 0) >= value for key, value in subject_counts.items()),
                message="按目标比例抽题",
            ),
            ConstraintCheck(
                name="题型分布",
                expected=type_counts,
                actual=actual_types,
                passed=all(actual_types.get(key, 0) >= value for key, value in type_counts.items()),
                message="按目标比例抽题",
            ),
            ConstraintCheck(
                name="知识点覆盖",
                expected=sorted(requested_kps),
                actual=sorted(requested_covered),
                passed=coverage_rate >= 0.9 if requested_kps else True,
                message="覆盖率达到目标" if coverage_rate >= 0.9 or not requested_kps else "存在未覆盖知识点",
            ),
            ConstraintCheck(
                name="难度分布",
                expected=params.difficulty_distribution,
                actual={
                    "calibrated_distribution": calibrated_distribution,
                    "calibrated_count": len(calibrated),
                    "calibrated_rate": round(calibration_rate, 4),
                },
                passed=calibration_rate >= 0.9,
                message=(
                    "已校准题目足以检查难度分布"
                    if calibration_rate >= 0.9
                    else "大部分题没有逐题难度元数据，暂不能验证目标难度分布"
                ),
            ),
        ]

        return ComposeResult(
            paper_id=f"paper-{datetime.now(UTC).strftime('%Y%m%d%H%M%S%f')}",
            paper_title=params.paper_title,
            total_score_requested=params.total_score,
            total_score_actual=float(actual_score),
            question_count_requested=params.question_count,
            question_count_actual=len(selected),
            selected_items=selected_items,
            actual_subject_distribution=actual_subjects,
            actual_type_distribution=actual_types,
            knowledge_coverage=sorted(covered),
            coverage_rate=round(coverage_rate, 4),
            personalization_weights=params.personalization_weights,
            pool_restriction=(
                "generation_job_approved"
                if candidate_records is not None
                else (
                    "approved_only"
                    if params.only_approved
                    else ("explicit_question_pool" if params.question_pool_ids else None)
                )
            ),
            constraint_report=checks,
            notes=[
                f"比例口径：{params.ratio_basis}",
                "题目分值为各题型默认值，冻结题库未提供逐题分值。",
                "难度筛选仅对 Gold v2 的 50 道题有可靠元数据；其余题目标记为未校准。",
                "图片资源目录当前未随冻结数据提供，含图题在页面显示缺图告警。",
                (
                    f"已应用个性化权重：{params.personalization_weights}"
                    if params.personalization_weights
                    else "未设置个性化知识点权重。"
                ),
                *(
                    ["仅使用当前生成批次 approved 题目组卷，已过滤 rejected 与占位题。"]
                    if candidate_records is not None
                    else []
                ),
            ],
            created_at=utc_now(),
        )


question_bank = FrozenQuestionBank()
