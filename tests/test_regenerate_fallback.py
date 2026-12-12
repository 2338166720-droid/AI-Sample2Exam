"""回退题重生成脚本的离线单测（不调用真实 LLM）。

覆盖：
1. Prompt v2 模板字段与 JSON 结构约束；
2. LLM 返回结果的规范化与结构校验（不合格回退离线模板）；
3. 离线确定性生成路径的答案均衡与批内查重。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

_spec = importlib.util.spec_from_file_location(
    "regenerate_fallback_questions",
    ROOT_DIR / "scripts" / "regenerate_fallback_questions.py",
)
regen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(regen)


SOURCE = {
    "question_id": "GEN-408-V3F-001-KP-001",
    "subject": "数据结构",
    "primary_kp_id": "KP-001",
    "primary_kp_name": "时间复杂度分析",
    "bloom_level": "analyze",
    "difficulty": 2,
    "difficulty_level": "easy",
    "misconception_tag_id": "MIS-DS-001",
    "misconception_tag": "时间复杂度分析复杂度误判",
    "source_type": "kg_rag_deterministic_fallback",
    "is_placeholder": True,
}


def _valid_item() -> dict:
    return {
        "stem": "设 n≥2，下列程序段的时间复杂度是？",
        "options": [
            {"label": "A", "text": "O(log n)"},
            {"label": "B", "text": "O(n)"},
            {"label": "C", "text": "O(n log n)"},
            {"label": "D", "text": "O(n²)"},
        ],
        "answer": "C",
        "analysis": "A 项错误：……；B 项错误：……；C 项正确：……；D 项错误：……。",
        "difficulty": 2,
        "misconception_tag_id": "MIS-DS-001",
        "misconception_tag": "时间复杂度分析复杂度误判",
    }


def test_llm_prompt_contains_schema_and_target():
    prompt = regen.build_llm_prompt(SOURCE, ["已生成的题干"], answer_target="C")
    assert prompt["system"] == regen.SYSTEM_PROMPT
    user = prompt["user"]
    assert "时间复杂度分析" in user
    assert "KP-001" in user
    assert "MIS-DS-001" in user
    assert "本题正确答案位置=C" in user
    assert '"analysis"' in user
    assert "批内相似度阈值=0.8" in user
    assert "已生成的题干" in user


def test_normalize_llm_question_accepts_valid_item():
    record = regen.normalize_llm_question(_valid_item(), SOURCE, 2)
    assert record is not None
    assert record["source_type"] == "llm_generated"
    assert record["answer"] == "C"
    assert [opt["label"] for opt in record["options"]] == ["A", "B", "C", "D"]
    assert record["primary_kp_id"] == "KP-001"
    assert record["generation_trace"]["generation_mode"] == "llm_generated"


def test_normalize_llm_question_rejects_missing_analysis():
    item = _valid_item()
    item["analysis"] = ""
    assert regen.normalize_llm_question(item, SOURCE, 0) is None


def test_normalize_llm_question_rejects_duplicate_options():
    item = _valid_item()
    item["options"][1]["text"] = item["options"][0]["text"]
    assert regen.normalize_llm_question(item, SOURCE, 0) is None


def test_normalize_llm_question_rejects_bad_labels():
    item = _valid_item()
    item["options"] = item["options"][:3]
    assert regen.normalize_llm_question(item, SOURCE, 0) is None


def test_offline_regeneration_balances_answers_and_dedups():
    fallback = [
        {**SOURCE, "question_id": f"F-{i}", "primary_kp_id": f"KP-{i:03d}"}
        for i in range(8)
    ]
    usable = [{"question_id": "S-1", "source_type": "seed", "stem": "种子题题干"}]
    generated, summary = regen.regenerate(fallback, usable, use_llm=False)
    assert len(generated) == 8
    assert summary["modes"] == {"offline_deterministic_v2": 8}
    assert set(summary["answer_distribution"]) == {"A", "B", "C", "D"}
    assert summary["max_dedup_score"] < regen.DEDUP_THRESHOLD
    assert all(row["is_placeholder"] for row in generated)
