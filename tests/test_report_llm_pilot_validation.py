"""步骤 C 试点验证报告的离线单测。"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

_spec = importlib.util.spec_from_file_location(
    "report_llm_pilot_validation",
    ROOT_DIR / "scripts" / "report_llm_pilot_validation.py",
)
report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(report)

from core.schemas import MCQuestion


def make_question() -> MCQuestion:
    return MCQuestion(
        question_id="GEN-408-PILOT-test-001",
        stem="关于顺序表基本操作的测试题干",
        options={"A": "甲", "B": "乙", "C": "丙", "D": "丁"},
        answer="A",
        knowledge_point="顺序表基本操作",
        analysis="A 对；B 错；C 错；D 错。",
        primary_kp_id="KP-002",
        misconception_tag_id="MIS-DS-002",
        subject="数据结构",
        validation_status="valid",
        source_type="llm_generated",
    )


def test_load_review_parses_actual_review_file():
    review = report.load_review(ROOT_DIR / "reports" / "llm_pilot_review_v1.md")
    assert len(review) == 30
    assert sum(1 for row in review.values() if row["verdict"] == "不通过") == 3


def test_structural_issues_detects_duplicate_options():
    question = make_question()
    question.options = {"A": "甲", "B": "甲", "C": "丙", "D": "丁"}
    issues = report.structural_issues(question)
    assert any("重复" in issue for issue in issues)


def test_length_ratio_and_strict_bias():
    question = make_question()
    question.options = {"A": "这是正确选项", "B": "乙", "C": "丙", "D": "丁"}
    assert report.length_ratio(question) > 2.0
    assert report.strict_length_bias(question) is True
