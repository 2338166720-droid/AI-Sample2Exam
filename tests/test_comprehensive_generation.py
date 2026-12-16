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
        }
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
