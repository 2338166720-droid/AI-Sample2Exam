"""P5 三级兜底调度器测试（离线，不调用真实 LLM）。"""

from __future__ import annotations

import json
from pathlib import Path

from core.generation_fallback import (
    DEFAULT_CACHE_PATH,
    GenerationFallback,
)
from core.week2_models import GenerationConstraints


class FailingLLM:
    def call(self, prompt: str, system_prompt: str = "", json_mode: bool = False):
        return {
            "success": False,
            "content": "",
            "input_tokens": 0,
            "output_tokens": 0,
            "msg": "timeout",
        }


class ValidLLM:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def call(self, prompt: str, system_prompt: str = "", json_mode: bool = False):
        self.calls.append({"prompt": prompt, "system_prompt": system_prompt})
        raw = {
            "stem_text": "关于时间复杂度分析的测试题干（ ）。",
            "options": [
                {"label": "A", "text": "O(n)"},
                {"label": "B", "text": "O(n^2)"},
                {"label": "C", "text": "O(log n)"},
                {"label": "D", "text": "O(1)"},
            ],
            "answer": "B",
            "explanation_text": "最高阶项为 n^2，忽略常数系数后为 O(n^2)，故选 B。",
            "primary_kp_id": "KP-001",
            "primary_kp_name": "时间复杂度分析",
            "subject": "数据结构",
            "question_type": "single_choice",
            "knowledge_points": [
                {"kp_id": "KP-001", "kp_name": "时间复杂度分析"}
            ],
            "difficulty_level": "medium",
            "bloom_level": "apply",
        }
        return {
            "success": True,
            "content": json.dumps(raw, ensure_ascii=False),
            "input_tokens": 100,
            "output_tokens": 80,
            "msg": "ok",
        }


class PartialLLM:
    def __init__(self) -> None:
        self.calls = 0

    def call(self, prompt: str, system_prompt: str = "", json_mode: bool = False):
        self.calls += 1
        if self.calls == 1:
            raw = {
                "stem": "关于时间复杂度分析的测试题干（ ）。",
                "options": [
                    {"label": "A", "text": "O(n)"},
                    {"label": "B", "text": "O(n^2)"},
                    {"label": "C", "text": "O(log n)"},
                    {"label": "D", "text": "O(1)"},
                ],
                "answer": "B",
                "analysis": "最高阶项为 n^2，忽略常数系数后为 O(n^2)，故选 B。",
                "difficulty": 3,
                "misconception_tag_id": "MIS-DS-001",
                "misconception_tag": "时间复杂度分析复杂度误判",
            }
            return {
                "success": True,
                "content": json.dumps(raw, ensure_ascii=False),
                "input_tokens": 100,
                "output_tokens": 80,
                "msg": "ok",
            }
        return {
            "success": False,
            "content": "",
            "input_tokens": 0,
            "output_tokens": 0,
            "msg": "timeout",
        }


def _fallback(tmp_path: Path, llm) -> GenerationFallback:
    return GenerationFallback(
        llm_client=llm,
        trace_path=tmp_path / "trace.jsonl",
        failure_path=tmp_path / "failures.jsonl",
        max_workers=2,
    )


def test_llm_tier_returns_contract_and_writes_trace(tmp_path):
    llm = ValidLLM()
    fb = _fallback(tmp_path, llm)
    req = GenerationConstraints(
        knowledge_points=["KP-001"],
        difficulty="medium",
        count=1,
        seed=42,
    )
    outcome = fb.generate(req, {})
    assert outcome.success is True
    assert outcome.source == "llm"
    assert len(outcome.items) == 1
    item = outcome.items[0]
    assert item.source == "llm"
    assert item.is_placeholder is False
    assert item.validation_status == "passed"
    assert item.source_type == "kg_rag_generated"
    assert item.generation_status == "llm_cached"
    assert item.options[0].label == "A"
    assert item.answer == "B"
    assert len(llm.calls) == 1
    trace_lines = [
        json.loads(line)
        for line in (tmp_path / "trace.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(trace_lines) == 1
    trace = trace_lines[0]
    assert trace["prompt"]["user"]
    assert trace["raw_response"]
    assert trace["cache_source"] == "live"
    assert trace["used_for_response"] is True
    assert trace["final_question_id"] == item.question_id


def test_llm_failure_falls_back_to_cache_and_persists_failure(tmp_path):
    fb = _fallback(tmp_path, FailingLLM())
    req = GenerationConstraints(
        question_types=["单选题"], count=5, seed=42
    )
    outcome = fb.generate(req, {})
    assert outcome.success is True
    assert outcome.source == "cache"
    assert len(outcome.items) == 5
    assert all(item.source == "cache" for item in outcome.items)
    assert all(not item.is_placeholder for item in outcome.items)
    assert all(item.validation_status == "passed" for item in outcome.items)
    failures = [
        json.loads(line)
        for line in (tmp_path / "failures.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(failures) == 5
    assert all(row["stage"] == "P5_generation_llm" for row in failures)


def test_llm_partial_success_keeps_live_and_fills_remaining(tmp_path):
    llm = PartialLLM()
    fb = GenerationFallback(
        llm_client=llm,
        trace_path=tmp_path / "trace.jsonl",
        failure_path=tmp_path / "failures.jsonl",
        max_workers=1,
    )
    req = GenerationConstraints(
        knowledge_points=["KP-001"],
        difficulty="medium",
        count=2,
        seed=42,
    )
    outcome = fb.generate(req, {})
    assert outcome.success is True
    assert outcome.source == "llm"
    assert outcome.mode == "llm_partial_fallback"
    assert len(outcome.items) == 2
    assert "部分成功" in outcome.note
    assert outcome.items[0].source == "llm"
    assert outcome.items[0].validation_status == "passed"
    assert outcome.items[1].source in {"cache", "frozen"}


def test_cache_insufficient_falls_back_to_frozen_without_placeholders(tmp_path):
    fb = _fallback(tmp_path, FailingLLM())
    req = GenerationConstraints(
        knowledge_points=["KP-001"],
        difficulty="medium",
        count=5,
        seed=42,
    )
    outcome = fb.generate(req, {})
    assert outcome.success is True
    assert outcome.source == "frozen"
    assert len(outcome.items) == 5
    assert all(item.source == "frozen" for item in outcome.items)
    assert all(not item.is_placeholder for item in outcome.items)
    assert all(item.validation_status == "passed" for item in outcome.items)


def test_cache_placeholder_rows_are_filtered(tmp_path):
    real_rows = [
        json.loads(line)
        for line in DEFAULT_CACHE_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    valid = dict(real_rows[0])
    invalid = dict(real_rows[1])
    invalid["question_id"] = "GEN-408-PLACEHOLDER-TEST"
    invalid["id"] = invalid["question_id"]
    invalid["is_placeholder"] = True
    cache_path = tmp_path / "cache.jsonl"
    cache_path.write_text(
        "\n".join(
            json.dumps(row, ensure_ascii=False) for row in (invalid, valid)
        )
        + "\n",
        encoding="utf-8",
    )
    fb = GenerationFallback(
        cache_path=cache_path,
        cache_trace_path=tmp_path / "cache_trace.jsonl",
        llm_client=FailingLLM(),
        trace_path=tmp_path / "trace.jsonl",
        failure_path=tmp_path / "failures.jsonl",
    )
    req = GenerationConstraints(question_types=["单选题"], count=1, seed=42)
    outcome = fb.generate(req, {})
    assert outcome.source == "cache"
    assert len(outcome.items) == 1
    assert outcome.items[0].question_id == valid["question_id"]
    assert outcome.items[0].is_placeholder is False


def test_no_available_question_returns_standard_failure(tmp_path):
    fb = _fallback(tmp_path, FailingLLM())
    req = GenerationConstraints(subject="不存在学科", count=1)
    outcome = fb.generate(req, {})
    assert outcome.success is False
    assert outcome.source is None
    assert outcome.items == []
    assert outcome.mode == "generation_failed"
    assert "生成失败" in outcome.note
