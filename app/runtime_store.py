from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT_DIR / "data" / "runtime" / "week2.sqlite3"


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class RuntimeStore:
    def __init__(self, path: str | Path | None = None) -> None:
        configured = path or os.getenv("A2E_RUNTIME_DB") or DEFAULT_DB
        self.path = str(configured)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=20)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS uploads (
                    upload_id TEXT PRIMARY KEY,
                    original_name TEXT NOT NULL,
                    stored_name TEXT NOT NULL,
                    content_type TEXT,
                    size_bytes INTEGER NOT NULL,
                    subject TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS exam_analyses (
                    analysis_id TEXT PRIMARY KEY,
                    upload_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_exam_analyses_upload
                    ON exam_analyses(upload_id, created_at);

                CREATE TABLE IF NOT EXISTS generation_review_records (
                    review_id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    question_id TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reason_code TEXT,
                    comment TEXT,
                    reviewer TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_generation_review_job
                    ON generation_review_records(job_id, question_id, created_at);

                CREATE TABLE IF NOT EXISTS review_records (
                    review_id TEXT PRIMARY KEY,
                    question_id TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reason_code TEXT,
                    comment TEXT,
                    reviewer TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_review_question
                    ON review_records(question_id, created_at);

                CREATE TABLE IF NOT EXISTS generation_jobs (
                    job_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS export_reservations (
                    export_id TEXT PRIMARY KEY,
                    paper_id TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS export_artifacts (
                    export_id TEXT PRIMARY KEY,
                    paper_id TEXT NOT NULL,
                    format TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS blind_reviews (
                    review_id TEXT PRIMARY KEY,
                    paper_id TEXT NOT NULL,
                    reviewer_alias TEXT NOT NULL,
                    familiarity TEXT NOT NULL,
                    structure_similarity INTEGER NOT NULL,
                    clarity INTEGER NOT NULL,
                    difficulty_fit INTEGER NOT NULL,
                    item_quality INTEGER NOT NULL,
                    overall_acceptance INTEGER NOT NULL,
                    recommendation TEXT NOT NULL,
                    comment TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS validation_runs (
                    validation_id TEXT PRIMARY KEY,
                    question_id TEXT NOT NULL,
                    is_valid INTEGER NOT NULL,
                    schema_valid INTEGER NOT NULL,
                    answer_unique INTEGER NOT NULL,
                    semantic_duplicate INTEGER NOT NULL,
                    knowledge_match INTEGER NOT NULL,
                    fail_reasons_json TEXT NOT NULL,
                    confidence_score REAL NOT NULL,
                    validator_name TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS composed_papers (
                    paper_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    parameters_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS quality_reports (
                    report_id TEXT PRIMARY KEY,
                    question_id TEXT NOT NULL,
                    review_status TEXT NOT NULL,
                    combined_confidence REAL NOT NULL,
                    validation_json TEXT,
                    difficulty_json TEXT,
                    fail_reasons_json TEXT NOT NULL,
                    warnings_json TEXT NOT NULL DEFAULT '[]',
                    notices_json TEXT NOT NULL DEFAULT '[]',
                    pipeline_steps_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(quality_reports)"
                ).fetchall()
            }
            if "warnings_json" not in columns:
                connection.execute(
                    "ALTER TABLE quality_reports "
                    "ADD COLUMN warnings_json TEXT NOT NULL DEFAULT '[]'"
                )
            if "notices_json" not in columns:
                connection.execute(
                    "ALTER TABLE quality_reports "
                    "ADD COLUMN notices_json TEXT NOT NULL DEFAULT '[]'"
                )

    def record_upload(
        self,
        *,
        original_name: str,
        stored_name: str,
        content_type: str,
        size_bytes: int,
        subject: str,
        status: str,
    ) -> str:
        upload_id = f"upload-{uuid.uuid4().hex}"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO uploads(
                    upload_id, original_name, stored_name, content_type,
                    size_bytes, subject, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    upload_id,
                    original_name,
                    stored_name,
                    content_type,
                    size_bytes,
                    subject,
                    status,
                    now_iso(),
                ),
            )
        return upload_id

    def get_upload(self, upload_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM uploads WHERE upload_id = ?",
                (upload_id,),
            ).fetchone()
        return dict(row) if row else None

    def update_upload_status(self, upload_id: str, status: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE uploads SET status = ? WHERE upload_id = ?",
                (status, upload_id),
            )

    def save_exam_analysis(
        self,
        *,
        analysis_id: str,
        upload_id: str,
        status: str,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        created_at = now_iso()
        payload = {**result, "created_at": created_at}
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO exam_analyses(
                    analysis_id, upload_id, status, result_json, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    analysis_id,
                    upload_id,
                    status,
                    json.dumps(payload, ensure_ascii=False),
                    created_at,
                ),
            )
        return payload

    def get_latest_exam_analysis(self, upload_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT result_json
                FROM exam_analyses
                WHERE upload_id = ?
                ORDER BY created_at DESC, rowid DESC
                LIMIT 1
                """,
                (upload_id,),
            ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["result_json"])
        except (TypeError, ValueError):
            return None

    def get_exam_analysis(self, analysis_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT result_json FROM exam_analyses WHERE analysis_id = ?",
                (analysis_id,),
            ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["result_json"])
        except (TypeError, ValueError):
            return None

    def add_review(
        self,
        *,
        question_id: str,
        decision: str,
        reason_code: str | None,
        comment: str | None,
        reviewer: str,
    ) -> dict[str, Any]:
        record = {
            "review_id": f"review-{uuid.uuid4().hex}",
            "question_id": question_id,
            "decision": decision,
            "reason_code": reason_code,
            "comment": comment,
            "reviewer": reviewer,
            "created_at": now_iso(),
        }
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO review_records(
                    review_id, question_id, decision, reason_code,
                    comment, reviewer, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["review_id"],
                    record["question_id"],
                    record["decision"],
                    record["reason_code"],
                    record["comment"],
                    record["reviewer"],
                    record["created_at"],
                ),
            )
        return record

    def latest_decisions(self) -> dict[str, str]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT question_id, decision
                FROM review_records AS reviews
                WHERE review_id = (
                    SELECT latest.review_id
                    FROM review_records AS latest
                    WHERE latest.question_id = reviews.question_id
                    ORDER BY latest.created_at DESC
                    LIMIT 1
                )
                """
            ).fetchall()
        return {row["question_id"]: row["decision"] for row in rows}

    def approved_question_ids(self) -> set[str]:
        return {
            question_id
            for question_id, decision in self.latest_decisions().items()
            if decision == "approve"
        }

    def review_summary(self) -> dict[str, Any]:
        decisions = list(self.latest_decisions().values())
        decided = [decision for decision in decisions if decision in {"approve", "reject"}]
        return {
            "reviewed_total": len(decisions),
            "approved_total": decisions.count("approve"),
            "rejected_total": decisions.count("reject"),
            "returned_total": decisions.count("return"),
            "approval_rate": (
                decisions.count("approve") / len(decided)
                if decided
                else None
            ),
        }

    def review_history(self, question_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT review_id, question_id, decision, reason_code,
                       comment, reviewer, created_at
                FROM review_records
                WHERE question_id = ?
                ORDER BY created_at DESC
                """,
                (question_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def save_generation_job(
        self,
        *,
        job_id: str,
        status: str,
        mode: str,
        request: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO generation_jobs(
                    job_id, status, mode, request_json, result_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    status,
                    mode,
                    json.dumps(request, ensure_ascii=False),
                    json.dumps(result, ensure_ascii=False),
                    now_iso(),
                ),
            )

    def get_generation_job(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM generation_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "job_id": row["job_id"],
            "status": row["status"],
            "mode": row["mode"],
            "request": json.loads(row["request_json"]),
            "result": json.loads(row["result_json"]),
            "created_at": row["created_at"],
        }

    def latest_generation_job(self) -> dict[str, Any] | None:
        """返回最近一次生成任务（按创建时间、写入顺序倒序）。"""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM generation_jobs ORDER BY created_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
        if not row:
            return None
        return {
            "job_id": row["job_id"],
            "status": row["status"],
            "mode": row["mode"],
            "request": json.loads(row["request_json"]),
            "result": json.loads(row["result_json"]),
            "created_at": row["created_at"],
        }

    def find_generation_item(self, question_id: str) -> dict[str, Any] | None:
        """按 question_id 定位所属生成任务及批次内题目（最新任务优先）。"""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM generation_jobs ORDER BY created_at DESC, rowid DESC"
            ).fetchall()
        for row in rows:
            try:
                result = json.loads(row["result_json"])
            except (TypeError, ValueError):
                continue
            for index, item in enumerate(result.get("items") or [], start=1):
                if not isinstance(item, dict):
                    continue
                if str(item.get("question_id") or "") != question_id:
                    continue
                return {
                    "job_id": row["job_id"],
                    "job": {
                        "job_id": row["job_id"],
                        "status": row["status"],
                        "mode": row["mode"],
                        "request": json.loads(row["request_json"]),
                        "result": result,
                        "created_at": row["created_at"],
                    },
                    "item": item,
                    "index": index,
                }
        return None

    def add_generation_review(
        self,
        *,
        job_id: str,
        question_id: str,
        decision: str,
        reason_code: str | None,
        comment: str | None,
        reviewer: str,
    ) -> dict[str, Any]:
        record = {
            "review_id": f"review-{uuid.uuid4().hex}",
            "job_id": job_id,
            "question_id": question_id,
            "decision": decision,
            "reason_code": reason_code,
            "comment": comment,
            "reviewer": reviewer,
            "created_at": now_iso(),
        }
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO generation_review_records(
                    review_id, job_id, question_id, decision, reason_code,
                    comment, reviewer, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["review_id"],
                    record["job_id"],
                    record["question_id"],
                    record["decision"],
                    record["reason_code"],
                    record["comment"],
                    record["reviewer"],
                    record["created_at"],
                ),
            )
        return record

    def latest_generation_reviews(self, job_id: str) -> dict[str, dict[str, Any]]:
        """返回当前批次每题最新一次审核记录。"""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT review_id, job_id, question_id, decision, reason_code,
                       comment, reviewer, created_at
                FROM generation_review_records
                WHERE job_id = ?
                ORDER BY created_at DESC, rowid DESC
                """,
                (job_id,),
            ).fetchall()
        latest: dict[str, dict[str, Any]] = {}
        for row in rows:
            question_id = row["question_id"]
            if question_id not in latest:
                latest[question_id] = dict(row)
        return latest

    def generation_review_history(
        self, job_id: str, question_id: str | None = None
    ) -> list[dict[str, Any]]:
        query = """
            SELECT review_id, job_id, question_id, decision, reason_code,
                   comment, reviewer, created_at
            FROM generation_review_records
            WHERE job_id = ?
        """
        params: list[Any] = [job_id]
        if question_id:
            query += " AND question_id = ?"
            params.append(question_id)
        query += " ORDER BY created_at DESC, rowid DESC"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def generation_review_summary(
        self, job_id: str, question_ids: list[str]
    ) -> dict[str, Any]:
        latest = self.latest_generation_reviews(job_id)
        approved = 0
        rejected = 0
        pending = 0
        for question_id in question_ids:
            record = latest.get(question_id)
            if not record:
                pending += 1
            elif record["decision"] == "approve":
                approved += 1
            elif record["decision"] == "reject":
                rejected += 1
            else:
                pending += 1
        return {
            "job_id": job_id,
            "total": len(question_ids),
            "approved": approved,
            "rejected": rejected,
            "pending": pending,
            "approved_count": approved,
            "rejected_count": rejected,
            "pending_count": pending,
        }

    def reserve_export(
        self,
        *,
        export_id: str,
        paper_id: str,
        request: dict[str, Any],
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO export_reservations(
                    export_id, paper_id, request_json, status, created_at
                ) VALUES (?, ?, ?, 'reserved', ?)
                """,
                (
                    export_id,
                    paper_id,
                    json.dumps(request, ensure_ascii=False),
                    now_iso(),
                ),
            )

    def record_export(
        self,
        *,
        export_id: str,
        paper_id: str,
        format: str,
        filename: str,
        media_type: str,
        size_bytes: int,
    ) -> dict[str, Any]:
        record = {
            "export_id": export_id,
            "paper_id": paper_id,
            "format": format,
            "filename": filename,
            "media_type": media_type,
            "size_bytes": size_bytes,
            "created_at": now_iso(),
        }
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO export_artifacts(
                    export_id, paper_id, format, filename, media_type,
                    size_bytes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["export_id"],
                    record["paper_id"],
                    record["format"],
                    record["filename"],
                    record["media_type"],
                    record["size_bytes"],
                    record["created_at"],
                ),
            )
        return record

    def count_exports(self) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total FROM export_artifacts"
            ).fetchone()
        return int(row["total"])

    def add_blind_review(self, review: dict[str, Any]) -> dict[str, Any]:
        record = {
            **review,
            "review_id": f"blind-{uuid.uuid4().hex}",
            "created_at": now_iso(),
        }
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO blind_reviews(
                    review_id, paper_id, reviewer_alias, familiarity,
                    structure_similarity, clarity, difficulty_fit,
                    item_quality, overall_acceptance, recommendation,
                    comment, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["review_id"],
                    record["paper_id"],
                    record["reviewer_alias"],
                    record["familiarity"],
                    record["structure_similarity"],
                    record["clarity"],
                    record["difficulty_fit"],
                    record["item_quality"],
                    record["overall_acceptance"],
                    record["recommendation"],
                    record.get("comment"),
                    record["created_at"],
                ),
            )
        return record

    def list_blind_reviews(
        self,
        limit: int = 50,
        paper_id: str | None = None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT review_id, paper_id, reviewer_alias, familiarity,
                   structure_similarity, clarity, difficulty_fit,
                   item_quality, overall_acceptance, recommendation,
                   comment, created_at
            FROM blind_reviews
        """
        params: list[Any] = []
        if paper_id:
            query += " WHERE paper_id = ?"
            params.append(paper_id)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def blind_review_summary(self, paper_id: str | None = None) -> dict[str, Any]:
        rows = self.list_blind_reviews(limit=100_000, paper_id=paper_id)
        recommendation_distribution: dict[str, int] = {}
        for row in rows:
            recommendation = row["recommendation"]
            recommendation_distribution[recommendation] = (
                recommendation_distribution.get(recommendation, 0) + 1
            )

        def mean(field: str) -> float | None:
            if not rows:
                return None
            return round(
                sum(int(row[field]) for row in rows) / len(rows),
                4,
            )

        return {
            "total": len(rows),
            "recommendation_distribution": recommendation_distribution,
            "mean_structure_similarity": mean("structure_similarity"),
            "mean_clarity": mean("clarity"),
            "mean_difficulty_fit": mean("difficulty_fit"),
            "mean_item_quality": mean("item_quality"),
            "mean_overall_acceptance": mean("overall_acceptance"),
        }

    def record_validation(self, question_id: str, report: dict[str, Any]) -> str:
        validation_id = f"validation-{uuid.uuid4().hex}"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO validation_runs(
                    validation_id, question_id, is_valid, schema_valid,
                    answer_unique, semantic_duplicate, knowledge_match,
                    fail_reasons_json, confidence_score, validator_name, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    validation_id,
                    question_id,
                    int(report["is_valid"]),
                    int(report["schema_valid"]),
                    int(report["answer_unique"]),
                    int(report["semantic_duplicate"]),
                    int(report["knowledge_match"]),
                    json.dumps(report.get("fail_reasons", []), ensure_ascii=False),
                    report["confidence_score"],
                    "ValidateAgent",
                    now_iso(),
                ),
            )
        return validation_id

    def validation_summary(self) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(is_valid), 0) AS passed
                FROM validation_runs
                """
            ).fetchone()
        total = int(row["total"])
        passed = int(row["passed"])
        return {
            "validation_run_total": total,
            "validation_pass_rate": passed / total if total else None,
        }

    def save_paper(self, paper_id: str, title: str, parameters: dict[str, Any], result: dict[str, Any]) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO composed_papers(
                    paper_id, title, parameters_json, result_json, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    paper_id,
                    title,
                    json.dumps(parameters, ensure_ascii=False),
                    json.dumps(result, ensure_ascii=False),
                    now_iso(),
                ),
            )

    def get_paper(self, paper_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM composed_papers WHERE paper_id = ?", (paper_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "paper_id": row["paper_id"],
            "title": row["title"],
            "parameters": json.loads(row["parameters_json"]),
            "result": json.loads(row["result_json"]),
            "created_at": row["created_at"],
        }

    def list_papers(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT paper_id, title, result_json, created_at
                FROM composed_papers
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "paper_id": row["paper_id"],
                "title": row["title"],
                "result": json.loads(row["result_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def count_generation_jobs(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS total FROM generation_jobs").fetchone()
        return int(row["total"])

    def count_papers(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS total FROM composed_papers").fetchone()
        return int(row["total"])

    def record_quality_report(self, report: dict[str, Any]) -> str:
        report_id = f"quality-{uuid.uuid4().hex}"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO quality_reports(
                    report_id, question_id, review_status, combined_confidence,
                    validation_json, difficulty_json, fail_reasons_json,
                    warnings_json, notices_json, pipeline_steps_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    report["question_id"],
                    report["review_status"],
                    report["combined_confidence"],
                    json.dumps(report.get("validation_report"), ensure_ascii=False),
                    json.dumps(report.get("difficulty_params"), ensure_ascii=False),
                    json.dumps(report.get("fail_reasons", []), ensure_ascii=False),
                    json.dumps(report.get("warnings", []), ensure_ascii=False),
                    json.dumps(report.get("notices", []), ensure_ascii=False),
                    json.dumps(report.get("pipeline_steps", []), ensure_ascii=False),
                    now_iso(),
                ),
            )
        return report_id

    def quality_summary(self) -> dict[str, Any]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT review_status, combined_confidence, validation_json,
                       warnings_json, notices_json
                FROM quality_reports
                """
            ).fetchall()
        status_counts: dict[str, int] = {}
        fail_categories: dict[str, int] = {}
        confidences: list[float] = []
        validation_total = 0
        validation_passed = 0
        warning_total = 0
        notice_total = 0
        for row in rows:
            status_counts[row["review_status"]] = status_counts.get(row["review_status"], 0) + 1
            confidences.append(float(row["combined_confidence"]))
            validation = json.loads(row["validation_json"] or "null")
            if validation:
                validation_total += 1
                validation_passed += int(bool(validation.get("is_valid")))
            for category, count in ((validation or {}).get("fail_categories") or {}).items():
                fail_categories[category] = fail_categories.get(category, 0) + int(count)
            warning_total += len(json.loads(row["warnings_json"] or "[]"))
            notice_total += len(json.loads(row["notices_json"] or "[]"))
        return {
            "quality_report_total": len(rows),
            "quality_status_distribution": status_counts,
            "mean_combined_confidence": (
                round(sum(confidences) / len(confidences), 4) if confidences else None
            ),
            "fail_category_distribution": fail_categories,
            "warning_count": warning_total,
            "notice_count": notice_total,
            "quality_validation_total": validation_total,
            "quality_validation_pass_rate": (
                validation_passed / validation_total if validation_total else None
            ),
        }
