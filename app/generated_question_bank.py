from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
GENERATED_BANK_FILE = (
    ROOT_DIR
    / "data"
    / "frozen"
    / "408"
    / "question_bank_v3"
    / "408_question_bank_v3.csv"
)
PLACEHOLDER_FILE = GENERATED_BANK_FILE.parent / "placeholder_question_ids_v1.csv"


class GeneratedQuestionBank:
    def __init__(self, path: Path = GENERATED_BANK_FILE) -> None:
        self.path = path
        with path.open(encoding="utf-8-sig", newline="") as handle:
            self.records = list(csv.DictReader(handle))
        with PLACEHOLDER_FILE.open(encoding="utf-8-sig", newline="") as handle:
            self.placeholder_ids = {
                row["question_id"]
                for row in csv.DictReader(handle)
                if row.get("is_placeholder", "").lower() == "true"
            }
        for row in self.records:
            row["is_placeholder"] = (
                row.get("is_placeholder", "").lower() == "true"
                or row.get("source_type") == "kg_rag_deterministic_fallback"
                or row["question_id"] in self.placeholder_ids
            )
        self.by_id = {row["question_id"]: row for row in self.records}

    @staticmethod
    def _preview(stem: str, limit: int = 180) -> str:
        return stem if len(stem) <= limit else f"{stem[: limit - 3]}..."

    def _list_item(self, row: dict[str, str]) -> dict[str, Any]:
        return {
            "question_id": row["question_id"],
            "subject": row["subject"],
            "question_type": row["question_type"],
            "question_type_label": (
                "单选题" if row["question_type"] in {"单选题", "single_choice"} else row["question_type"]
            ),
            "stem_preview": self._preview(row["stem"]),
            "primary_kp_id": row["primary_kp_id"],
            "primary_kp_name": row["primary_kp_name"],
            "bloom_level": row["bloom_level"] or None,
            "difficulty": row["difficulty"] or row["difficulty_level"] or None,
            "misconception_tag_id": row["misconception_tag_id"] or None,
            "misconception_tag": row["misconception_tag"] or None,
            "generation_status": row["generation_status"],
            "validation_status": row["validation_status"],
            "source_type": row["source_type"],
            "is_placeholder": bool(row.get("is_placeholder")),
        }

    def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        subject: str | None = None,
        question_type: str | None = None,
        validation_status: str | None = None,
        source_type: str | None = None,
        search: str | None = None,
        include_fallback: bool = False,
        is_placeholder: bool | None = None,
    ) -> dict[str, Any]:
        rows = self.records
        if is_placeholder is None:
            if not include_fallback and not source_type:
                rows = [row for row in rows if not row.get("is_placeholder")]
        else:
            rows = [
                row
                for row in rows
                if bool(row.get("is_placeholder")) is is_placeholder
            ]
        if not include_fallback and not source_type and is_placeholder is not True:
            rows = [
                row
                for row in rows
                if row["source_type"] != "kg_rag_deterministic_fallback"
            ]
        if subject:
            rows = [row for row in rows if row["subject"] == subject]
        if question_type:
            if question_type == "单选题":
                question_type = "single_choice"
            rows = [
                row
                for row in rows
                if row["question_type"] == question_type
                or (question_type == "single_choice" and row["question_type"] == "单选题")
            ]
        if validation_status:
            rows = [
                row
                for row in rows
                if row["validation_status"] == validation_status
            ]
        if source_type:
            rows = [row for row in rows if row["source_type"] == source_type]
        if search:
            needle = search.casefold()
            rows = [
                row
                for row in rows
                if needle in row["stem"].casefold()
                or needle in row["primary_kp_name"].casefold()
                or needle in row["misconception_tag"].casefold()
            ]
        total = len(rows)
        start = (page - 1) * page_size
        return {
            "items": [
                self._list_item(row)
                for row in rows[start : start + page_size]
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": (total + page_size - 1) // page_size,
            "stats": {
                "source_distribution": dict(
                    Counter(row["source_type"] for row in rows)
                ),
                "validation_distribution": dict(
                    Counter(row["validation_status"] for row in rows)
                ),
            },
        }

    def facets(self) -> dict[str, Any]:
        return {
            "subjects": dict(Counter(row["subject"] for row in self.records)),
            "question_types": {"单选题": len(self.records)},
            "validation_statuses": dict(
                Counter(row["validation_status"] for row in self.records)
            ),
            "source_types": dict(
                Counter(row["source_type"] for row in self.records)
            ),
        }

    def get(self, question_id: str) -> dict[str, Any] | None:
        row = self.by_id.get(question_id)
        if not row:
            return None
        item = self._list_item(row)
        try:
            options = json.loads(row["options"]) if row["options"] else []
        except json.JSONDecodeError:
            options = []
        return {
            **item,
            "stem_text": row["stem"],
            "options": options,
            "answer": row["answer"],
            "analysis": row["analysis"],
        }


generated_question_bank = GeneratedQuestionBank()
