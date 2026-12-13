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

                CREATE TABLE IF NOT EXISTS quality_reports (
                    report_id TEXT PRIMARY KEY,
                    question_id TEXT NOT NULL,
                    review_status TEXT NOT NULL,
                    validation_status TEXT,
                    combined_confidence REAL,
                    fail_categories_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_quality_report_created
                    ON quality_reports(created_at);

                CREATE TABLE IF NOT EXISTS composed_papers (
                    paper_id TEXT PRIMARY KEY,
                    paper_title TEXT NOT NULL,
                    total_questions INTEGER NOT NULL,
                    total_score INTEGER NOT NULL,
                    coverage_rate REAL,
                    created_at TEXT NOT NULL
                );
                """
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

    # ---------- 质量报告 / 组卷指标（第四周步骤 6） ----------
    def save_quality_reports(self, results: list[dict[str, Any]]) -> int:
        """持久化质量流水线结果，供指标面板统计。"""
        if not results:
            return 0
        created_at = now_iso()
        rows = []
        for result in results:
            validation = result.get("validation_report") or {}
            rows.append(
                (
                    f"qr-{uuid.uuid4().hex}",
                    str(result.get("question_id") or validation.get("question_id") or ""),
                    str(result.get("review_status") or ""),
                    validation.get("validation_status"),
                    _as_float(result.get("combined_confidence")),
                    json.dumps(
                        validation.get("fail_categories") or {}, ensure_ascii=False
                    ),
                    created_at,
                )
            )
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO quality_reports(
                    report_id, question_id, review_status, validation_status,
                    combined_confidence, fail_categories_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def quality_report_stats(self) -> dict[str, Any]:
        with self._connect() as connection:
            total = connection.execute(
                "SELECT COUNT(*) AS n FROM quality_reports"
            ).fetchone()["n"]
            mean_row = connection.execute(
                "SELECT AVG(combined_confidence) AS mean FROM quality_reports"
            ).fetchone()
            status_rows = connection.execute(
                """
                SELECT review_status, COUNT(*) AS n
                FROM quality_reports
                GROUP BY review_status
                """
            ).fetchall()
            fail_rows = connection.execute(
                "SELECT fail_categories_json FROM quality_reports"
            ).fetchall()
        fail_categories: dict[str, int] = {}
        for row in fail_rows:
            try:
                payload = json.loads(row["fail_categories_json"] or "{}")
            except (TypeError, ValueError):
                continue
            for key, value in payload.items():
                fail_categories[key] = fail_categories.get(key, 0) + int(value or 0)
        return {
            "total": int(total or 0),
            "mean_confidence": (
                round(float(mean_row["mean"]), 4)
                if mean_row and mean_row["mean"] is not None
                else None
            ),
            "status_distribution": {
                row["review_status"]: int(row["n"]) for row in status_rows
            },
            "fail_categories": fail_categories,
        }

    def save_composed_paper(self, paper: dict[str, Any]) -> None:
        paper_id = str(paper.get("paper_id") or "")
        if not paper_id:
            return
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO composed_papers(
                    paper_id, paper_title, total_questions, total_score,
                    coverage_rate, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    paper_id,
                    str(paper.get("paper_title") or ""),
                    int(paper.get("total_questions") or 0),
                    int(paper.get("total_score") or 0),
                    _as_float(paper.get("coverage_rate")),
                    now_iso(),
                ),
            )

    def composed_paper_stats(self) -> dict[str, Any]:
        with self._connect() as connection:
            total = connection.execute(
                "SELECT COUNT(*) AS n FROM composed_papers"
            ).fetchone()["n"]
            latest = connection.execute(
                """
                SELECT paper_id, paper_title, total_questions, total_score,
                       coverage_rate, created_at
                FROM composed_papers
                ORDER BY created_at DESC
                LIMIT 1
                """
            ).fetchone()
        return {
            "total": int(total or 0),
            "latest": dict(latest) if latest else None,
        }

    def count_rows(self, table: str) -> int:
        """通用计数（仅接受白名单表名，避免 SQL 注入）。"""
        allowed = {"generation_jobs", "export_reservations", "review_records"}
        if table not in allowed:
            raise ValueError(f"不允许统计的表：{table}")
        with self._connect() as connection:
            row = connection.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()
        return int(row["n"] or 0)


def _as_float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None
