"""步骤 F 占位题生成脚本的离线单测（不访问网络）。"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

_spec = importlib.util.spec_from_file_location(
    "generate_placeholders", ROOT_DIR / "scripts" / "generate_placeholders.py"
)
placeholders = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(placeholders)

from core.schemas import DifficultyLevel, MCQuestion


def make_question(idx: int, stem: str, answer: str = "A") -> MCQuestion:
    return MCQuestion(
        question_id=f"Q{idx}",
        stem=stem,
        options={"A": "选项A", "B": "选项B", "C": "选项C", "D": "选项D"},
        answer=answer,
        knowledge_point="时间复杂度分析",
        analysis="测试解析",
        primary_kp_id="KP-001",
        misconception_tag_id="MIS-DS-001",
        is_placeholder=True,
    )


def test_difficulty_enum_mapping():
    assert placeholders.difficulty_enum({"difficulty_level": "easy"}) == DifficultyLevel.EASY
    assert placeholders.difficulty_enum({"difficulty_level": "hard"}) == DifficultyLevel.HARD
    assert placeholders.difficulty_enum({"difficulty": 2}) == DifficultyLevel.EASY
    assert placeholders.difficulty_enum({"difficulty": 4}) == DifficultyLevel.HARD
    assert placeholders.difficulty_enum({}) == DifficultyLevel.MEDIUM


def test_tag_binding_bound_and_missing():
    tag_by_id = {
        "MIS-DS-001": {
            "tag_id": "MIS-DS-001",
            "tag_name": "时间复杂度误判",
            "status": "reviewed",
            "wrong_pattern": "把两层循环一律判为 O(n²)",
        }
    }
    bound = placeholders.tag_binding(
        {"misconception_tag_id": "MIS-DS-001", "misconception_tag": "时间复杂度误判"},
        tag_by_id,
    )
    assert bound["bound"] is True
    assert bound["lib_status"] == "reviewed"
    missing = placeholders.tag_binding({"misconception_tag_id": "MIS-XX-999"}, tag_by_id)
    assert missing["bound"] is False
    assert missing["lib_status"] == "missing"


def test_dedup_audit_detects_identical_question():
    questions = [
        make_question(1, "以下哪种数据结构是先进先出？"),
        make_question(2, "以下哪种数据结构是先进先出？", answer="B"),
    ]
    pairs = placeholders._dedup_audit(questions, [], 0.8)
    assert pairs
    assert pairs[0][3] == "batch"
    assert pairs[0][0] >= 0.8


def test_dedup_audit_clean_questions():
    questions = [
        make_question(1, "以下哪种数据结构是先进先出？"),
        make_question(2, "在双向链表中删除指定结点需要修改几个指针？"),
    ]
    assert placeholders._dedup_audit(questions, [], 0.8) == []


def test_render_report_contains_auto_sections():
    questions = [make_question(i, f"第{i}道题：关于顺序表第{i}个位置的插入操作") for i in range(4)]
    for i, question in enumerate(questions):
        question.answer = "ABCD"[i]
    metrics = {
        "overall": {"total": 4, "passed": 4, "pass_rate": 1.0, "avg_confidence": 1.0},
        "fail_category_distribution": {},
        "knowledge_coverage": {"covered": 1, "total": 110, "coverage_rate": 0.0091},
        "difficulty_distribution": {"medium": 4},
        "failure_samples": [],
    }
    pipeline_results = [
        {"review_status": "valid", "difficulty_params": {"calibrate_method": "girth_2pl", "discrimination": 1.2}}
        for _ in questions
    ]
    tag_stats = {"bound": 4, "statuses": {"reviewed": 4}, "unbound_ids": []}
    text = placeholders.render_report(
        questions,
        pipeline_results,
        metrics,
        modes={"llm_generated": 4},
        tag_stats=tag_stats,
        dedup_pairs=[],
        usable_pool_size=184,
    )
    for keyword in ("答案位置分布", "批内语义查重", "误解标签绑定", "答案长度线索", "校准与审核状态"):
        assert keyword in text
    assert "| A | 1 | 25.00%" in text
    assert "is_placeholder=true：4 / 4" in text


def test_dry_run_llm_payload_is_valid_json():
    payload = json.loads(placeholders._DryRunLLM._PAYLOAD)
    assert set(payload) >= {"stem", "options", "answer", "analysis"}
    assert [option["label"] for option in payload["options"]] == ["A", "B", "C", "D"]


def test_final_question_id_uses_ph_prefix():
    assert (
        placeholders.final_question_id("GEN-408-PILOT-oldereasy0-001")
        == "GEN-408-PH-oldereasy0-001"
    )
    # 兼容早期缺连字符的 PH 题号
    assert (
        placeholders.final_question_id("GEN-408-PHoldereasy0-001")
        == "GEN-408-PH-oldereasy0-001"
    )
    assert (
        placeholders.final_question_id("GEN-408-PH-oldereasy0-001")
        == "GEN-408-PH-oldereasy0-001"
    )


def test_prompt_version_detection():
    assert placeholders.prompt_version_of({"prompt": None}) == "offline"
    assert (
        placeholders.prompt_version_of(
            {"prompt": {"system": "常规提示词，无强化约束"}}
        )
        == "v1"
    )
    assert (
        placeholders.prompt_version_of(
            {"prompt": {"system": "四个选项内容必须互不相同"}}
        )
        == "v1.1"
    )
    assert (
        placeholders.prompt_version_of(
            {"prompt": {"system": "四个选项内容必须互不相同；长度应尽量接近"}}
        )
        == "v1.2"
    )
    assert (
        placeholders.prompt_version_of(
            {"prompt": {"system": "长度应尽量接近；正确选项不得成为唯一最长的一项"}}
        )
        == "v1.3"
    )


def test_option_length_ratio():
    question = make_question(1, "关于该选项长度分布的测试题干")
    question.options = {"A": "短", "B": "中中", "C": "中中中", "D": "很长很长很长"}
    question.answer = "D"
    ratio = placeholders.option_length_ratio(question)
    assert ratio > 2.0
    question.answer = "A"
    assert placeholders.option_length_ratio(question) < 0.5


def test_strict_length_bias():
    question = make_question(1, "关于该选项长度分布的测试题干")
    question.options = {"A": "短", "B": "中中中中中", "C": "中中中中中", "D": "这是相当长的选项文本"}
    question.answer = "D"
    assert placeholders.strict_length_bias(question) is True
    # 正确项与其他选项等长时不算明显长度线索
    question.options = {"A": "短", "B": "中中中中中", "C": "中中中中中", "D": "中中中中中"}
    assert placeholders.strict_length_bias(question) is False
    # 仅领先 1~5 字且长度比 <1.3 时视为弱线索
    question.options = {"A": "中中中中中", "B": "中中中中中", "C": "中中中中中", "D": "中中中中中中"}
    assert placeholders.strict_length_bias(question) is False
