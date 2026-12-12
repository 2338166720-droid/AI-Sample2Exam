"""编程题最小测试用例执行器（本地进程版，无安全沙箱）。

将候选代码写入临时文件，用子进程逐组喂入标准输入并对比标准输出，
覆盖语法错误 / 运行异常 / 超时 / 输出不匹配四类失败场景。
仅做本地进程执行，不做沙箱隔离，供内部测试验证使用；安全沙箱后续迭代接入。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional


class CodeExecutor:
    """编程题代码执行器（类方法形式，无需实例化）。"""

    DEFAULT_TIMEOUT = 3
    DEFAULT_TOTAL_TIMEOUT = 30

    @classmethod
    def run_test_cases(
        cls,
        code: str,
        test_cases: List[Dict[str, str]],
        timeout: int = DEFAULT_TIMEOUT,
        total_timeout: int = DEFAULT_TOTAL_TIMEOUT,
    ) -> Dict[str, Any]:
        """运行代码并逐组执行测试用例。

        :param code: 待验证 Python 代码（约定从 stdin 读入、向 stdout 输出）
        :param test_cases: 测试用例列表，每项含 input / expected_output
        :param timeout: 单组用例超时时间（秒），防止死循环卡死主进程
        :param total_timeout: 全部用例总超时（秒），防止用例过多导致整体卡死
        :return: 执行结果 dict，含 passed / pass_rate / passed_count / total_count /
                 elapsed_time / error_type / error_message / failures
        """
        timeout = timeout if isinstance(timeout, int) and timeout > 0 else cls.DEFAULT_TIMEOUT
        total_timeout = (
            total_timeout
            if isinstance(total_timeout, int) and total_timeout > 0
            else cls.DEFAULT_TOTAL_TIMEOUT
        )
        start = time.perf_counter()

        # 0. 极端输入兜底：非字符串代码 / 非列表用例直接返回标准化错误
        if not isinstance(code, str) or not code.strip():
            return cls._result(
                passed=False, pass_rate=0.0, passed_count=0,
                total_count=len(test_cases) if isinstance(test_cases, list) else 0,
                elapsed_time=round(time.perf_counter() - start, 4),
                error_type="invalid_input", error_message="代码为空或不是字符串",
                failures=[],
            )
        if not isinstance(test_cases, list):
            return cls._result(
                passed=False, pass_rate=0.0, passed_count=0, total_count=0,
                elapsed_time=round(time.perf_counter() - start, 4),
                error_type="invalid_input", error_message="测试用例必须是列表",
                failures=[],
            )

        # 1. 语法检查（编译期，不执行任何代码，提前拦截语法错误）
        try:
            compile(code, "<submission>", "exec")
        except SyntaxError as exc:
            return cls._result(
                passed=False,
                pass_rate=0.0,
                passed_count=0,
                total_count=len(test_cases),
                elapsed_time=round(time.perf_counter() - start, 4),
                error_type="syntax_error",
                error_message=f"语法错误: {exc}",
                failures=[],
            )

        passed_count = 0
        failures: List[Dict[str, Any]] = []
        temp_path: Optional[str] = None

        try:
            # 2. 写入临时文件
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False, encoding="utf-8"
            ) as fh:
                fh.write(code)
                temp_path = fh.name

            # 3. 逐组执行并对比输出
            deadline = start + total_timeout
            for idx, case in enumerate(test_cases):
                if not isinstance(case, dict):
                    failures.append(
                        cls._failure(idx, "", "", None, "invalid_input", "用例格式非法（需为字典）")
                    )
                    continue

                remaining_total = deadline - time.perf_counter()
                if remaining_total <= 0:
                    for rest_idx in range(idx, len(test_cases)):
                        failures.append(
                            cls._failure(
                                rest_idx, "", "", None, "timeout",
                                f"总执行超时（>{total_timeout}s），剩余用例未执行",
                            )
                        )
                    break
                case_timeout = max(0.1, min(float(timeout), remaining_total))

                stdin_text = str(case.get("input", ""))
                expected = str(case.get("expected_output", "")).strip()
                try:
                    proc = subprocess.run(
                        [sys.executable, temp_path],
                        input=stdin_text,
                        capture_output=True,
                        text=True,
                        timeout=case_timeout,
                    )
                except subprocess.TimeoutExpired:
                    failures.append(
                        cls._failure(
                            idx, stdin_text, expected, None, "timeout",
                            f"执行超时（>{round(case_timeout, 2)}s）",
                        )
                    )
                    continue

                if proc.returncode != 0:
                    stderr = (proc.stderr or "").strip()
                    last_line = stderr.splitlines()[-1] if stderr else "运行时异常（无 stderr）"
                    failures.append(
                        cls._failure(idx, stdin_text, expected, None, "runtime_error", last_line)
                    )
                    continue

                actual = (proc.stdout or "").strip()
                if actual == expected:
                    passed_count += 1
                else:
                    failures.append(
                        cls._failure(
                            idx, stdin_text, expected, actual, "output_mismatch",
                            f"输出不匹配：期望「{expected}」，实际「{actual}」",
                        )
                    )
        except Exception as exc:  # 执行器自身异常也返回标准化结果，不向调用方抛出
            return cls._result(
                passed=False,
                pass_rate=0.0,
                passed_count=passed_count,
                total_count=len(test_cases),
                elapsed_time=round(time.perf_counter() - start, 4),
                error_type="executor_error",
                error_message=f"代码执行器异常：{exc}",
                failures=failures,
            )
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

        total = len(test_cases)
        pass_rate = round(passed_count / total, 4) if total else 0.0
        return cls._result(
            passed=total > 0 and passed_count == total,
            pass_rate=pass_rate,
            passed_count=passed_count,
            total_count=total,
            elapsed_time=round(time.perf_counter() - start, 4),
            error_type=None,
            error_message=None,
            failures=failures,
        )

    @staticmethod
    def _failure(
        index: int,
        stdin_text: str,
        expected: str,
        actual: Optional[str],
        failure_type: str,
        error: str,
    ) -> Dict[str, Any]:
        """构造单个失败用例的详情。"""
        return {
            "index": index,
            "input": stdin_text,
            "expected_output": expected,
            "actual_output": actual,
            "failure_type": failure_type,
            "error": error,
        }

    @staticmethod
    def _result(
        passed: bool,
        pass_rate: float,
        passed_count: int,
        total_count: int,
        elapsed_time: float,
        error_type: Optional[str],
        error_message: Optional[str],
        failures: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """构造统一执行结果 dict。"""
        return {
            "passed": passed,
            "pass_rate": pass_rate,
            "passed_count": passed_count,
            "total_count": total_count,
            "elapsed_time": elapsed_time,
            "error_type": error_type,
            "error_message": error_message,
            "failures": failures,
        }
