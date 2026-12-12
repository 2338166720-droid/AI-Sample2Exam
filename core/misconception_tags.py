"""胡金燕误解标签库 v2/v3.3，运行时读取冻结 JSONL。"""
from __future__ import annotations

import json
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
TAG_FILE = (
    ROOT_DIR
    / "data"
    / "frozen"
    / "408"
    / "misconception_tags"
    / "misconception_tags_v2.jsonl"
)


def _load_tags() -> dict[str, dict]:
    with TAG_FILE.open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    return {row["tag_id"]: row for row in rows}


TAG_DETAIL = _load_tags()
TAG_BY_ID = {tag_id: row["tag_name"] for tag_id, row in TAG_DETAIL.items()}
TAG_BY_NAME = {tag_name: tag_id for tag_id, tag_name in TAG_BY_ID.items()}
TAG_STATUS = {
    tag_id: row.get("status", "draft")
    for tag_id, row in TAG_DETAIL.items()
}

__all__ = ["TAG_BY_ID", "TAG_BY_NAME", "TAG_DETAIL", "TAG_STATUS"]
