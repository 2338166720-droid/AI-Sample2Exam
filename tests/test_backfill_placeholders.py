"""回填转换工具离线单测（不修改冻结基线）。"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

_spec = importlib.util.spec_from_file_location(
    "backfill_placeholders", ROOT_DIR / "scripts" / "backfill_placeholders.py"
)
backfill = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(backfill)


def replacement() -> dict:
    return {
        "question_id": "GEN-408-PH-test-001",
        "subject": "数据结构",
        "question_type": "single_choice",
        "stem": "关于顺序表的测试题干",
        "options": {"A": "甲", "B": "乙", "C": "丙", "D": "丁"},
        "answer": "B",
        "analysis": "A 错；B 对；C 错；D 错。",
        "knowledge_point": "顺序表基本操作",
        "primary_kp_id": "KP-002",
        "bloom_level": "understand",
        "difficulty": "medium",
        "misconception_tag_id": "MIS-DS-002",
        "misconception_tag": "顺序表操作误判",
        "generation_trace": {"request_id": "REQ-1"},
    }


def test_bank_record_uses_hjy_internal_format():
    record = backfill.bank_record(replacement())
    assert record["options"] == [
        {"label": "A", "text": "甲"},
        {"label": "B", "text": "乙"},
        {"label": "C", "text": "丙"},
        {"label": "D", "text": "丁"},
    ]
    assert record["validation_status"] == "passed"
    assert record["generation_status"] == "passed"
    assert record["difficulty"] == 3
    assert record["difficulty_level"] == "medium"
    assert record["is_placeholder"] is True
    assert record["source_type"] == "llm_generated"


def test_compatible_record_keeps_mc_options_dict():
    record = backfill.compatible_record(replacement())
    assert record["options"] == {"A": "甲", "B": "乙", "C": "丙", "D": "丁"}
    assert record["source_type"] == "llm_generated"
    assert record["is_placeholder"] is True


def test_csv_row_serializes_options():
    row = backfill.csv_row(replacement())
    options = json.loads(row["options"])
    assert [item["label"] for item in options] == ["A", "B", "C", "D"]
    assert row["validation_status"] == "passed"
    assert row["is_placeholder"] == "true"
