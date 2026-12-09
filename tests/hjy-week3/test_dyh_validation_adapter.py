import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
WEEK3_DIR = REPO_ROOT / "utils" / "hjy-week3"
sys.path.insert(0, str(WEEK3_DIR))

from dyh_validation_adapter import (  # noqa: E402
    convert_question_bank,
    load_jsonl,
    to_mc_question,
    to_validate_question_request,
)


def test_generated_question_becomes_mc_question_contract():
    record = {
        "question_id": "GEN-408-V3-000001",
        "question_type": "single_choice",
        "stem": "下列程序段的时间复杂度是：",
        "options": [
            {"label": "A", "text": "O(n)"},
            {"label": "B", "text": "O(nlogn)"},
            {"label": "C", "text": "O(n^2)"},
            {"label": "D", "text": "O(2^n)"},
        ],
        "answer": "C",
        "analysis": "内层循环累计 n(n+1)/2 次。",
        "primary_kp_id": "KP-001",
        "primary_kp_name": "时间复杂度分析",
        "bloom_level": "analyze",
        "difficulty_level": "medium",
        "misconception_tag": "时间复杂度分析复杂度误判",
        "source_type": "kg_rag_generated",
    }

    converted = to_mc_question(record)

    assert converted["question_type"] == "multiple_choice"
    assert converted["options"] == {
        "A": "O(n)",
        "B": "O(nlogn)",
        "C": "O(n^2)",
        "D": "O(2^n)",
    }
    assert converted["knowledge_point"] == "时间复杂度分析"
    assert converted["source"] == "kg_rag_generated"


def test_seed_question_uses_compatible_fallback_fields():
    record = {
        "id": "408-2024-010",
        "question_type": "单选题",
        "stem_text": "初始有三个升序序列，若进行二路归并排序，则关键字之间的总比较次数是（）。",
        "options": [
            {"label": "A", "text": "3"},
            {"label": "B", "text": "4"},
            {"label": "C", "text": "5"},
            {"label": "D", "text": "6"},
        ],
        "answer": "C",
        "primary_kp_name": "外部排序",
        "difficulty": 3,
    }

    converted = to_mc_question(record)

    assert converted["question_id"] == "408-2024-010"
    assert converted["question_type"] == "multiple_choice"
    assert converted["difficulty"] == "medium"
    assert converted["bloom_level"] == "understand"
    assert converted["source"] == "sample2exam_seed"


def test_validation_request_is_contract_shaped():
    record = {
        "question_id": "GEN-408-V3-000002",
        "question_type": "single_choice",
        "stem": "下列排序算法中，不稳定的是：",
        "options": [
            {"label": "A", "text": "直接插入排序"},
            {"label": "B", "text": "快速排序"},
        ],
        "answer": "B",
        "primary_kp_name": "排序算法性质",
    }
    pool = [dict(record, question_id="408-2024-011")]

    request = to_validate_question_request(record, pool)

    assert list(request) == ["question", "question_pool"]
    assert request["question"]["question_id"] == "GEN-408-V3-000002"
    assert request["question_pool"][0]["question_id"] == "408-2024-011"


def test_all_frozen_questions_convert_to_mc_contract():
    bank_path = (
        REPO_ROOT
        / "data"
        / "frozen"
        / "408"
        / "question_bank_v3"
        / "408_question_bank_v3.jsonl"
    )
    if not bank_path.exists():
        return

    converted = convert_question_bank(load_jsonl(bank_path))

    assert len(converted) == 300
    assert len({item["question_id"] for item in converted}) == 300
    assert all(item["question_type"] == "multiple_choice" for item in converted)
    assert all(set(item["options"]) == {"A", "B", "C", "D"} for item in converted)
    assert all(item["answer"] in item["options"] for item in converted)
