"""第四周步骤 4：全链路稳定性增强测试（超时 / 异常兜底 / 请求 ID / 缓存）。"""
from __future__ import annotations

import os
import sys
import time
import uuid

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.base import BaseAgent
from agent.calibrate_agent import CalibrateAgent
from agent.validate_agent import ValidateAgent
from core.api_models import CalibrateDifficultyRequest, ValidateQuestionRequest
from core.code_executor import CodeExecutor
from core.schemas import MCQuestion
from utils.cache import result_cache
from utils.logger import get_request_id, request_context


class _SleepAgent(BaseAgent):
    agent_name = "sleep_agent"
    DEFAULT_TIMEOUT = 0.1

    def _validate_request(self, request_data):
        return request_data

    def _execute(self, req):
        time.sleep(req)
        return "done"


class _BoomAgent(BaseAgent):
    agent_name = "boom_agent"

    def _validate_request(self, request_data):
        return request_data

    def _execute(self, req):
        raise ValueError("boom")


class _ContextAgent(BaseAgent):
    agent_name = "context_agent"

    def _validate_request(self, request_data):
        return request_data

    def _execute(self, req):
        return get_request_id()


def _make_question(stem: str | None = None) -> MCQuestion:
    return MCQuestion(
        question_id=f"Q-{uuid.uuid4().hex[:8]}",
        stem=stem or f"栈与队列的测试题 {uuid.uuid4().hex[:8]}",
        options={"A": "栈", "B": "队列", "C": "链表", "D": "树"},
        answer="B",
        knowledge_point="队列的定义与操作",
        analysis="队列是先进先出 FIFO。",
    )


# ---------- 超时与异常兜底 ----------
def test_agent_timeout_returns_standard_response():
    started = time.perf_counter()
    resp = _SleepAgent().run(0.5)
    elapsed = time.perf_counter() - started
    assert resp.success is False
    assert "超时" in resp.msg
    assert elapsed < 0.45  # 不会被 0.5s 的耗时操作拖住


def test_agent_exception_returns_standard_response():
    resp = _BoomAgent().run("x")
    assert resp.success is False
    assert "boom" in resp.msg
    assert "request_id=" in resp.msg


def test_agent_inherits_outer_request_id():
    with request_context("req-OUTER-001"):
        resp = _ContextAgent().run("x")
    assert resp.success is True
    assert resp.data == "req-OUTER-001"


def test_request_context_isolated_after_exit():
    before = get_request_id()
    with request_context("req-INNER"):
        assert get_request_id() == "req-INNER"
    assert get_request_id() == before


# ---------- 缓存命中 ----------
def test_validate_cache_hit_second_call():
    agent = ValidateAgent()
    question = _make_question()
    request = ValidateQuestionRequest(question=question, question_pool=[])

    first = agent.run(request)
    hits_before = result_cache.stats()["hits"]
    second = agent.run(request)
    hits_after = result_cache.stats()["hits"]

    assert first.success and second.success
    assert first.data.model_dump() == second.data.model_dump()
    assert hits_after == hits_before + 1


def test_cache_can_be_disabled_per_request():
    agent = ValidateAgent()
    question = _make_question()
    request = ValidateQuestionRequest(question=question, question_pool=[], use_cache=False)

    agent.run(request)
    hits_before = result_cache.stats()["hits"]
    agent.run(request)
    assert result_cache.stats()["hits"] == hits_before


def test_calibrate_cache_hit_second_call(monkeypatch):
    monkeypatch.setattr(CalibrateAgent, "SAMPLE_PER_QUESTION", 50)
    agent = CalibrateAgent()
    questions = [_make_question(), _make_question(), _make_question()]
    request = CalibrateDifficultyRequest(questions=questions, seed=7)

    first = agent.run(request)
    hits_before = result_cache.stats()["hits"]
    second = agent.run(request)
    hits_after = result_cache.stats()["hits"]

    assert first.success and second.success
    assert [p.model_dump() for p in first.data] == [p.model_dump() for p in second.data]
    assert hits_after == hits_before + 1


# ---------- 极端输入标准化 ----------
def test_code_executor_invalid_input():
    empty = CodeExecutor.run_test_cases("", [{"input": "", "expected_output": "1"}])
    assert empty["passed"] is False and empty["error_type"] == "invalid_input"

    not_list = CodeExecutor.run_test_cases("print(1)", "not-a-list")
    assert not_list["passed"] is False and not_list["error_type"] == "invalid_input"


def test_code_executor_total_timeout():
    code = "while True:\n    pass\n"
    cases = [
        {"input": "", "expected_output": "1"},
        {"input": "", "expected_output": "1"},
        {"input": "", "expected_output": "1"},
    ]
    started = time.perf_counter()
    result = CodeExecutor.run_test_cases(code, cases, timeout=1, total_timeout=1)
    elapsed = time.perf_counter() - started
    assert result["passed"] is False
    assert elapsed < 3  # 两个用例最多各 1s，第三个因总超时跳过
    assert any(f["failure_type"] == "timeout" for f in result["failures"])


# ---------- HTTP 请求 ID 链路 ----------
def test_api_request_id_middleware():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID")

    custom = "req-CUSTOM-123"
    response = client.get("/health", headers={"X-Request-ID": custom})
    assert response.headers.get("X-Request-ID") == custom
