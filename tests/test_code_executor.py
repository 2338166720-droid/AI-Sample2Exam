"""第三周步骤2：编程题最小测试用例验证 单元测试。

覆盖 CodeExecutor 的四类失败场景（语法错误 / 运行异常 / 超时 / 输出不匹配）
以及 ValidateAgent 编程题验证分支的集成。
"""
from __future__ import annotations

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.validate_agent import ValidateAgent
from core.api_models import ValidateCodeRequest
from core.code_executor import CodeExecutor


CODE_SUM = "a = int(input())\nb = int(input())\nprint(a + b)\n"
CODE_ADD_ONE = "print(int(input()) + 1)\n"
CODE_SYNTAX_ERROR = "def broken(:\n    pass\n"
CODE_DIV_ZERO = "x = int(input())\nprint(10 // x)\n"
CODE_INF_LOOP = "while True:\n    pass\n"


def test_all_test_cases_pass():
    result = CodeExecutor.run_test_cases(
        CODE_SUM,
        [
            {"input": "1\n2\n", "expected_output": "3"},
            {"input": "10\n20\n", "expected_output": "30"},
        ],
    )
    assert result["passed"] is True
    assert result["passed_count"] == 2
    assert result["total_count"] == 2
    assert result["pass_rate"] == 1.0
    assert result["failures"] == []
    assert result["error_type"] is None


def test_syntax_error_detected():
    result = CodeExecutor.run_test_cases(
        CODE_SYNTAX_ERROR, [{"input": "", "expected_output": ""}]
    )
    assert result["passed"] is False
    assert result["error_type"] == "syntax_error"
    assert "语法错误" in result["error_message"]


def test_runtime_error_detected():
    result = CodeExecutor.run_test_cases(
        CODE_DIV_ZERO, [{"input": "0\n", "expected_output": "5"}]
    )
    assert result["passed"] is False
    assert result["pass_rate"] == 0.0
    assert result["failures"][0]["failure_type"] == "runtime_error"
    assert result["failures"][0]["error"]


def test_output_mismatch_detected():
    result = CodeExecutor.run_test_cases(
        CODE_ADD_ONE, [{"input": "1\n", "expected_output": "999"}]
    )
    assert result["passed"] is False
    assert result["failures"][0]["failure_type"] == "output_mismatch"
    assert result["failures"][0]["actual_output"] == "2"


def test_timeout_detected():
    result = CodeExecutor.run_test_cases(
        CODE_INF_LOOP, [{"input": "", "expected_output": ""}], timeout=1
    )
    assert result["passed"] is False
    assert result["failures"][0]["failure_type"] == "timeout"


def test_partial_pass_rate():
    result = CodeExecutor.run_test_cases(
        CODE_ADD_ONE,
        [
            {"input": "1\n", "expected_output": "2"},  # 通过
            {"input": "2\n", "expected_output": "2"},  # 实际输出 3，不通过
        ],
    )
    assert result["passed"] is False
    assert result["passed_count"] == 1
    assert result["total_count"] == 2
    assert result["pass_rate"] == 0.5


def test_validate_agent_code_branch():
    resp = ValidateAgent().run(
        ValidateCodeRequest(
            code=CODE_SUM,
            test_cases=[{"input": "1\n2\n", "expected_output": "3"}],
        )
    )
    assert resp.success is True
    assert resp.data["passed"] is True
    assert resp.data["pass_rate"] == 1.0
