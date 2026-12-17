import json

from agent.parse_agent import ParseAgent
from core.generation_fallback import GenerationFallback
from core.week2_models import GenerationConstraints


class FakeQuestionBank:
    kp_by_id = {
        "KP-001": {
            "kp_id": "KP-001",
            "kp_name": "时间复杂度分析",
            "subject": "数据结构",
        },
        "KP-002": {
            "kp_id": "KP-002",
            "kp_name": "队列的定义与操作",
            "subject": "数据结构",
        },
    }


class FakeLLMClient:
    def __init__(self, raw: dict):
        self.raw = raw

    def call(self, prompt, **kwargs):
        return {
            "success": True,
            "content": json.dumps(self.raw, ensure_ascii=False),
            "input_tokens": 10,
            "output_tokens": 20,
            "msg": "ok",
        }


class MixedLLMClient:
    def call(self, prompt, **kwargs):
        if "综合应用题" in prompt:
            raw = _comprehensive_raw()
            if "队列的定义与操作" in prompt:
                raw["primary_kp_id"] = "KP-002"
                raw["primary_kp_name"] = "队列的定义与操作"
                raw["knowledge_points"] = [
                    {"kp_id": "KP-002", "kp_name": "队列的定义与操作"}
                ]
        else:
            raw = {
                "stem_text": "下列关于时间复杂度的说法，正确的是（ ）。",
                "options": [
                    {"label": "A", "text": "O(1)"},
                    {"label": "B", "text": "O(n)"},
                    {"label": "C", "text": "O(n^2)"},
                    {"label": "D", "text": "O(log n)"},
                ],
                "answer": "D",
                "explanation_text": "对数复杂度对应分治或二分过程。",
                "primary_kp_id": "KP-001",
                "primary_kp_name": "时间复杂度分析",
                "subject": "数据结构",
                "question_type": "single_choice",
                "knowledge_points": [{"kp_id": "KP-001", "kp_name": "时间复杂度分析"}],
                "difficulty_level": "medium",
                "bloom_level": "understand",
            }
        return {
            "success": True,
            "content": json.dumps(raw, ensure_ascii=False),
            "input_tokens": 10,
            "output_tokens": 20,
            "msg": "ok",
        }


def _comprehensive_raw():
    return {
        "stem_text": "给定一个有序数组和一个目标值，请设计查找算法，说明核心思想并推导时间复杂度。",
        "options": [],
        "answer": "使用二分查找，每次比较中间元素并收缩区间，最多比较 log2(n)+1 次，时间复杂度为 O(log n)。",
        "explanation_text": "评分要点：1）给出二分查找；2）说明区间收缩；3）写出对数复杂度；4）说明边界条件。",
        "primary_kp_id": "KP-001",
        "primary_kp_name": "时间复杂度分析",
        "subject": "数据结构",
        "question_type": "short_answer",
        "knowledge_points": [{"kp_id": "KP-001", "kp_name": "时间复杂度分析"}],
        "difficulty_level": "medium",
        "bloom_level": "analyze",
    }


def test_comprehensive_question_llm_generation(tmp_path):
    fallback = GenerationFallback(
        question_bank=FakeQuestionBank(),
        llm_client=FakeLLMClient(_comprehensive_raw()),
        trace_path=tmp_path / "trace.jsonl",
        failure_path=tmp_path / "failures.jsonl",
    )
    req = GenerationConstraints(
        question_types=["综合应用题"],
        knowledge_points=["KP-001"],
        difficulty="medium",
        count=1,
        seed=2026,
    )
    items, reason = fallback._select_llm(req, "job-comprehensive")
    assert reason == ""
    assert len(items) == 1
    item = items[0]
    assert item.question_type == "综合应用题"
    assert item.options == []
    assert "O(log n)" in item.answer
    assert item.generation_trace["prompt_version"] == "mvp_p5_comprehensive_agent_v1"
    assert item.generation_trace["success"] is True


def test_comprehensive_question_rejects_options():
    raw = _comprehensive_raw()
    raw["options"] = [{"label": "A", "text": "错误选项"}]
    slot = {"kp": FakeQuestionBank.kp_by_id["KP-001"], "difficulty": "medium"}
    issues = GenerationFallback._validate_comprehensive_raw(raw, slot)
    assert "综合应用题 options 必须为空数组" in issues


def test_sample_analysis_detects_comprehensive_question():
    assert ParseAgent._detect_type("47. 综合应用题：请分析并设计算法。") == "short_answer"
    assert ParseAgent._detect_type("48. 简答：请说明调度过程。") == "short_answer"


def test_sample_analysis_splits_single_and_comprehensive_sections():
    exam_text = """
一、单项选择题
第01〜02小题，每小题2分。
01. 下列关于时间复杂度的说法，正确的是（ ）。
A. 常数时间为 O(1) B. 线性时间为 O(n) C. 平方时间为 O(n^2) D. 对数时间为 O(log n)
02. 下列关于操作系统基本概念的说法，错误的是（ ）。
A. 进程是资源分配单位 B. 线程是调度单位 C. 死锁可以完全避免 D. 信号量可用于同步

二、综合应用题
第03〜04小题，共20分。
03. （10分）请设计算法判断无向图是否存在欧拉路径，并分析时间复杂度。
04. （10分）请说明请求分页系统中缺页中断的处理过程。
"""
    result = ParseAgent().analyze_text(exam_text)
    assert result["question_count"] == 4
    assert result["question_type_distribution"] == {
        "single_choice": 2,
        "short_answer": 2,
    }
    assert set(result["knowledge_point_distribution_by_type"]) == {
        "single_choice",
        "short_answer",
    }


def test_sample_analysis_uses_uploaded_section_ranges_not_fixed_counts():
    exam_text = (
        "2018 年 计 算 机 408 统 考 真 题 单 项 选 择 题 "
        "（ 第 1 ～ 3 小 题 ， 每 小 题 2 分 ）\n"
        "1. 下列关于时间复杂度的说法，正确的是（ ）。"
        "A. O(1) B. O(n) C. O(n^2) D. O(log n)\n"
        "二 、 综 合 应 用 题 （ 第 4 ～ 5 小 题 ， 共 20 分 ）\n"
        "4. 请说明进程控制块的作用。"
    )
    result = ParseAgent().analyze_text(exam_text)
    assert result["question_count"] == 5
    assert result["question_type_distribution"] == {
        "single_choice": 3,
        "short_answer": 2,
    }
    assert result["parse_source"] == "uploaded_text_section_ranges"


def test_generation_supports_mixed_single_and_comprehensive(tmp_path):
    fallback = GenerationFallback(
        question_bank=FakeQuestionBank(),
        llm_client=MixedLLMClient(),
        trace_path=tmp_path / "trace.jsonl",
        failure_path=tmp_path / "failures.jsonl",
    )
    req = GenerationConstraints(
        question_types=["单选题", "综合应用题"],
        knowledge_points=["KP-001"],
        difficulty="medium",
        count=2,
        seed=2026,
    )
    items, reason = fallback._select_llm(req, "job-mixed")
    assert reason == ""
    assert [item.question_type for item in items] == ["single_choice", "综合应用题"]
    assert items[0].options
    assert items[1].options == []


def test_generation_honors_type_counts_and_knowledge_points_by_type(tmp_path):
    fallback = GenerationFallback(
        question_bank=FakeQuestionBank(),
        llm_client=MixedLLMClient(),
        trace_path=tmp_path / "trace.jsonl",
        failure_path=tmp_path / "failures.jsonl",
    )
    req = GenerationConstraints(
        question_types=["单选题", "综合应用题"],
        question_type_counts={"单选题": 2, "综合应用题": 1},
        knowledge_points=["KP-001"],
        knowledge_points_by_type={
            "单选题": ["KP-001"],
            "综合应用题": ["KP-002"],
        },
        difficulty="medium",
        count=3,
        seed=2026,
    )
    items, reason = fallback._select_llm(req, "job-typed")
    assert reason == ""
    assert [item.question_type for item in items] == [
        "single_choice",
        "single_choice",
        "综合应用题",
    ]
    assert [item.primary_kp_id for item in items] == ["KP-001", "KP-001", "KP-002"]
