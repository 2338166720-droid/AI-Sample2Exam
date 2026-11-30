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
