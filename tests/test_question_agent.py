"""QuestionAgent 真实 LLM 出题逻辑单测（使用假 LLM 客户端，不发起网络请求）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from agent.question_agent import QuestionAgent
from core.api_models import GenerateQuestionRequest
from core.schemas import DifficultyLevel, QuestionType

VALID_JSON = json.dumps(
    {
        "stem": "设某算法的时间复杂度为 O(n log n)，当 n 增大时其增长量级为（ ）。",
        "options": [
            {"label": "A", "text": "O(n log n)"},
            {"label": "B", "text": "O(n)"},
            {"label": "C", "text": "O(log n)"},
            {"label": "D", "text": "O(n²)"},
        ],
        "answer": "A",
        "analysis": "A 项正确：最高阶项为 n log n；B 项错误：漏掉 log 因子；C 项错误：少乘 n；D 项错误：把算法误判为平方级。",
        "difficulty": 3,
        "misconception_tag_id": "MIS-DS-001",
        "misconception_tag": "时间复杂度分析复杂度误判",
    },
    ensure_ascii=False,
)


class FakeLLM:
    def __init__(self, content: str = VALID_JSON):
        self.content = content
        self.calls = 0

    def call(self, prompt, system_prompt="", model=None, temperature=None, json_mode=False):
        self.calls += 1
        return {
            "success": True,
            "content": self.content,
            "input_tokens": 100,
            "output_tokens": 200,
            "msg": "ok",
        }


def make_request(count: int = 2) -> GenerateQuestionRequest:
    return GenerateQuestionRequest(
        knowledge_points=["时间复杂度分析", "顺序表基本操作"],
        question_type=QuestionType.SINGLE_CHOICE,
        difficulty=DifficultyLevel.MEDIUM,
        count=count,
    )


def test_question_agent_generates_mcquestion_and_traces(tmp_path):
    trace_path = tmp_path / "trace.jsonl"
    agent = QuestionAgent(llm_client=FakeLLM(), trace_path=str(trace_path), workers=2)
    response = agent.run(make_request(2), request_id="unit-test-run")

    assert response.success is True
    questions = response.data
    assert len(questions) == 2
    assert len({q.question_id for q in questions}) == 2
    assert all(q.question_type == QuestionType.SINGLE_CHOICE for q in questions)
    assert {q.primary_kp_id for q in questions} == {"KP-001", "KP-002"}
    assert all(q.validation_status in {"valid", "invalid"} for q in questions)
    assert all(set(q.options) == {"A", "B", "C", "D"} for q in questions)

    agent.flush_traces()
    traces = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()]
    assert len(traces) == 2
    assert all(trace["request_id"] == "unit-test-run" for trace in traces)
    assert all(trace["prompt"]["system"] and trace["prompt"]["user"] for trace in traces)
    assert all(trace["raw_response"] == VALID_JSON for trace in traces)
    assert all(trace["tokens"] == {"input": 100, "output": 200} for trace in traces)
    assert all(trace["validation"] is not None for trace in traces)


def test_question_agent_bad_json_does_not_crash():
    agent = QuestionAgent(llm_client=FakeLLM(content="not-json"), workers=2)
    response = agent.run(make_request(2), request_id="unit-test-bad")
    assert response.success is True
    assert response.data == []
    assert len(agent.last_traces) == 2
    assert all(trace["success"] is False for trace in agent.last_traces)
    assert all("JSON" in trace["error"] for trace in agent.last_traces)


def test_question_agent_trace_append_across_runs(tmp_path):
    trace_path = tmp_path / "trace.jsonl"
    agent = QuestionAgent(llm_client=FakeLLM(), trace_path=str(trace_path), workers=1)
    agent.run(make_request(1), request_id="unit-run-1")
    agent.flush_traces()
    agent.run(make_request(1), request_id="unit-run-2")
    agent.flush_traces()
    lines = trace_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    assert {json.loads(line)["request_id"] for line in lines} == {"unit-run-1", "unit-run-2"}


def test_generate_single_passes_answer_target():
    agent = QuestionAgent(llm_client=FakeLLM(), workers=1)
    question, trace = agent.generate_single(
        "时间复杂度分析",
        DifficultyLevel.HARD,
        answer_target="C",
        request_id="unit-single",
    )
    assert question is not None
    assert question.primary_kp_id == "KP-001"
    assert question.difficulty == DifficultyLevel.HARD
    assert "本题正确答案位置=C" in trace["prompt"]["user"]
    assert trace["request_id"] == "unit-single"
