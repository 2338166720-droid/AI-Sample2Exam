from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.question_bank import FROZEN_DIR, question_bank
from core.week2_models import BlueprintListItem, ComposeParameters


BLUEPRINT_FILE = FROZEN_DIR / "blueprints" / "408_paper_blueprints_v1.json"


class BlueprintService:
    def __init__(self) -> None:
        payload = json.loads(BLUEPRINT_FILE.read_text(encoding="utf-8"))
        self.blueprints = payload["blueprints"]
        self.by_id = {row["blueprint_id"]: row for row in self.blueprints}

    def list(self) -> list[BlueprintListItem]:
        return [
            BlueprintListItem(
                blueprint_id=row["blueprint_id"],
                scope=row["scope"],
                subject=row.get("subject"),
                year=row.get("year"),
                question_count=row["question_count"],
                question_type_counts=row["question_type_counts"],
                exam_blueprint=row["exam_blueprint"],
            )
            for row in self.blueprints
        ]

    def get(self, blueprint_id: str) -> BlueprintListItem | None:
        row = self.by_id.get(blueprint_id)
        if not row:
            return None
        return BlueprintListItem(
            blueprint_id=row["blueprint_id"],
            scope=row["scope"],
            subject=row.get("subject"),
            year=row.get("year"),
            question_count=row["question_count"],
            question_type_counts=row["question_type_counts"],
            exam_blueprint=row["exam_blueprint"],
        )

    def apply_to_parameters(self, params: ComposeParameters) -> ComposeParameters:
        if not params.blueprint_id:
            return params
        blueprint = self.by_id.get(params.blueprint_id)
        if not blueprint:
            raise ValueError("试卷蓝图不存在")

        updated = params.model_copy(deep=True)
        exam = blueprint["exam_blueprint"]
        updated.question_count = blueprint["question_count"]
        updated.question_type_ratios = {
            "单选题" if key == "multiple_choice" else "综合应用题": value
            for key, value in exam.get("question_type_ratio", {}).items()
        }
        if exam.get("difficulty_distribution"):
            updated.difficulty_distribution = exam["difficulty_distribution"]

        subject = blueprint.get("subject")
        year = blueprint.get("year")
        if subject:
            updated.subject_ratios = {subject: 1.0}
        elif year:
            counts = Counter(
                row["subject"] for row in question_bank.records if row.get("year") == year
            )
            total = sum(counts.values())
            updated.subject_ratios = {
                key: value / total for key, value in counts.items()
            } if total else updated.subject_ratios

        if year:
            updated.year_from = year
            updated.year_to = year

        scoped_kps = [
            item["kp_id"]
            for item in blueprint.get("knowledge_counts", [])
            if item.get("belongs_to_subject", True)
        ]
        if scoped_kps:
            updated.knowledge_point_ids = scoped_kps
        return updated


blueprint_service = BlueprintService()
