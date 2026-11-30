from __future__ import annotations

from pathlib import Path
from typing import Any

from app.question_bank import FROZEN_DIR, read_jsonl


INDEX_FILE = FROZEN_DIR / "rag" / "rag_tfidf_index_v1.joblib"
CORPUS_FILE = FROZEN_DIR / "rag" / "rag_corpus_v1.jsonl"


class RagSearchService:
    def __init__(self, index_file: Path = INDEX_FILE, corpus_file: Path = CORPUS_FILE) -> None:
        self.index_file = index_file
        self.corpus = read_jsonl(corpus_file)
        self._bundle: dict[str, Any] | None = None
        self.load_error: str | None = None

    def _load_bundle(self) -> dict[str, Any] | None:
        if self._bundle is not None or self.load_error:
            return self._bundle
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer

            vectorizer = TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(2, 4),
                lowercase=True,
                min_df=1,
                max_df=1.0,
                sublinear_tf=True,
                norm="l2",
            )
            matrix = vectorizer.fit_transform(
                [row.get("text") or "" for row in self.corpus]
            )
            self._bundle = {
                "vectorizer": vectorizer,
                "matrix": matrix,
                "records": self.corpus,
            }
        except Exception as exc:  # pragma: no cover - environment fallback
            self.load_error = str(exc)
            self._bundle = None
        return self._bundle

    def _matches(
        self,
        row: dict[str, Any],
        *,
        subject: str | None,
        kp_ids: set[str],
        difficulty: str | None,
        misconception_tag_ids: set[str],
    ) -> bool:
        if subject and row.get("subject") != subject:
            return False
        if kp_ids and row.get("primary_kp_id") not in kp_ids:
            return False
        if difficulty and row.get("difficulty_level") != difficulty:
            return False
        if misconception_tag_ids and row.get("misconception_tag_id") not in misconception_tag_ids:
            return False
        return True

    def search(
        self,
        query: str,
        *,
        top: int = 20,
        subject: str | None = None,
        kp_ids: set[str] | None = None,
        difficulty: str | None = None,
        misconception_tag_ids: set[str] | None = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        kp_ids = kp_ids or set()
        misconception_tag_ids = misconception_tag_ids or set()
        candidate_limit = max(top * 5, 50)
        bundle = self._load_bundle()

        if bundle and query.strip():
            vectorizer = bundle["vectorizer"]
            matrix = bundle["matrix"]
            records = bundle["records"]
            vector = vectorizer.transform([query])
            scores = (matrix @ vector.T).toarray().ravel()
            ranked = sorted(
                range(len(records)),
                key=lambda index: float(scores[index]),
                reverse=True,
            )
            mode = "tfidf_seed_rag"
        else:
            records = self.corpus
            scores = None
            ranked = range(len(records))
            mode = "text_fallback" if query.strip() else "seed_metadata"

        results: list[dict[str, Any]] = []
        query_chars = set(query.lower()) - set(" \t\r\n，。、；：（）()[]【】")
        for index in ranked:
            row = records[index]
            if not self._matches(
                row,
                subject=subject,
                kp_ids=kp_ids,
                difficulty=difficulty,
                misconception_tag_ids=misconception_tag_ids,
            ):
                continue
            if scores is not None:
                score = float(scores[index])
            else:
                text = (row.get("text") or "").lower()
                overlap = len(query_chars & set(text)) if query_chars else 0
                score = overlap / max(len(query_chars), 1)
            results.append(
                {
                    "score": round(score, 6),
                    "question_id": row["question_id"],
                    "subject": row["subject"],
                    "primary_kp_id": row.get("primary_kp_id", ""),
                    "primary_kp_name": row.get("primary_kp_name", ""),
                    "difficulty_level": row.get("difficulty_level", ""),
                    "bloom_level": row.get("bloom_level", ""),
                    "misconception_tag_id": row.get("misconception_tag_id", ""),
                    "misconception_tag": row.get("misconception_tag", ""),
                    "stem_text": row.get("stem_text", ""),
                }
            )
            if len(results) >= candidate_limit:
                break
        return mode, results[:top]


rag_search = RagSearchService()
