"""第三周步骤6：对齐胡金燕「生成失败样例清单」与「典型编程题测试用例集」。

1. 失败样例回归：选项歧义（OPTION-001）、答案/解析一致性（ANS-001/EXPLAIN-001）。
2. 编程题测试用例回归：用典型编程题样例验证 CodeExecutor 正确性与通过率统计。
"""
from __future__ import annotations

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.validate_agent import ValidateAgent
from core.api_models import ValidateQuestionRequest
from core.code_executor import CodeExecutor
from core.schemas import MCQuestion
from core.validator import QuestionValidator


def make_mc(**kwargs) -> MCQuestion:
    defaults = dict(
        stem="以下哪种数据结构是先进先出？",
        options={"A": "栈", "B": "队列", "C": "链表", "D": "树"},
        answer="B",
        knowledge_point="队列的定义与操作",
        analysis="队列是先进先出 FIFO。",
    )
    defaults.update(kwargs)
    return MCQuestion(**defaults)


# ---------- 失败样例回归（生成失败样例清单） ----------
def test_option_ambiguity_detected():
    # OPTION-001：选项 A 文本与标签 A 同名，存在歧义
    q = make_mc(options={"A": "A", "B": "队列", "C": "链表", "D": "树"}, answer="B")
    issues = QuestionValidator.check_option_ambiguity(q)
    assert issues
    assert any("A" in issue for issue in issues)


def test_option_ambiguity_clean():
    q = make_mc()  # 正常选项不歧义
    assert QuestionValidator.check_option_ambiguity(q) == []


def test_answer_analysis_consistency_conflict():
    # ANS-001：答案 B，但解析明确写「答案为 A」
    q = make_mc(answer="B", analysis="队列先进先出，答案为 A。")
    reason = QuestionValidator.check_answer_analysis_consistency(q)
    assert reason and "不一致" in reason


def test_answer_analysis_consistency_ok():
    q = make_mc(answer="B", analysis="队列先进先出，答案为 B。")
    assert QuestionValidator.check_answer_analysis_consistency(q) == ""


def test_validate_agent_flags_option_ambiguity():
    q = make_mc(options={"A": "A", "B": "队列", "C": "链表", "D": "树"}, answer="B")
    report = ValidateAgent().run(ValidateQuestionRequest(question=q)).data
    assert report.is_valid is True  # 选项歧义为 warning，不判 invalid
    assert any("歧义" in w for w in report.warnings)


# ---------- 典型编程题测试用例回归（胡金燕测试用例集） ----------
def test_code_executor_valid_brackets():
    code = (
        "s = input().strip()\n"
        "st = []\n"
        "mp = {')': '(', ']': '[', '}': '{'}\n"
        "ok = True\n"
        "for ch in s:\n"
        "    if ch in '([{':\n"
        "        st.append(ch)\n"
        "    elif not st or st.pop() != mp[ch]:\n"
        "        ok = False\n"
        "        break\n"
        "print('true' if ok and not st else 'false')\n"
    )
    cases = [
        {"input": "()", "expected_output": "true"},
        {"input": "()[]{}", "expected_output": "true"},
        {"input": "(]", "expected_output": "false"},
        {"input": "([)]", "expected_output": "false"},
        {"input": "{[]}", "expected_output": "true"},
    ]
    result = CodeExecutor.run_test_cases(code, cases)
    assert result["passed"] is True
    assert result["pass_rate"] == 1.0
    assert result["passed_count"] == 5


def test_code_executor_binary_search():
    code = (
        "n, target = map(int, input().split())\n"
        "arr = list(map(int, input().split()))\n"
        "lo, hi, ans = 0, n - 1, -1\n"
        "while lo <= hi:\n"
        "    mid = (lo + hi) // 2\n"
        "    if arr[mid] == target:\n"
        "        ans = mid\n"
        "        break\n"
        "    elif arr[mid] < target:\n"
        "        lo = mid + 1\n"
        "    else:\n"
        "        hi = mid - 1\n"
        "print(ans)\n"
    )
    cases = [
        {"input": "4 5\n1 3 5 7", "expected_output": "2"},
        {"input": "4 4\n1 3 5 7", "expected_output": "-1"},
        {"input": "4 1\n1 3 5 7", "expected_output": "0"},
        {"input": "4 7\n1 3 5 7", "expected_output": "3"},
    ]
    result = CodeExecutor.run_test_cases(code, cases)
    assert result["passed"] is True


def test_code_executor_max_subarray():
    code = (
        "n = int(input())\n"
        "arr = list(map(int, input().split()))\n"
        "cur = best = arr[0]\n"
        "for x in arr[1:]:\n"
        "    cur = max(x, cur + x)\n"
        "    best = max(best, cur)\n"
        "print(best)\n"
    )
    cases = [
        {"input": "9\n-2 1 -3 4 -1 2 1 -5 4", "expected_output": "6"},
        {"input": "1\n1", "expected_output": "1"},
        {"input": "5\n5 4 -1 7 8", "expected_output": "23"},
        {"input": "1\n-1", "expected_output": "-1"},
    ]
    result = CodeExecutor.run_test_cases(code, cases)
    assert result["passed"] is True


def test_code_executor_bfs_shortest_distance():
    code = (
        "from collections import deque\n"
        "n, m, start = map(int, input().split())\n"
        "g = [[] for _ in range(n)]\n"
        "for _ in range(m):\n"
        "    u, v = map(int, input().split())\n"
        "    g[u].append(v)\n"
        "    g[v].append(u)\n"
        "dist = [-1] * n\n"
        "dist[start] = 0\n"
        "q = deque([start])\n"
        "while q:\n"
        "    u = q.popleft()\n"
        "    for v in g[u]:\n"
        "        if dist[v] == -1:\n"
        "            dist[v] = dist[u] + 1\n"
        "            q.append(v)\n"
        "print(' '.join(map(str, dist)))\n"
    )
    cases = [
        {"input": "5 4 0\n0 1\n0 2\n1 3\n3 4", "expected_output": "0 1 1 2 3"},
        {"input": "4 1 0\n2 3", "expected_output": "0 -1 -1 -1"},
        {"input": "3 2 1\n0 1\n1 2", "expected_output": "1 0 1"},
    ]
    result = CodeExecutor.run_test_cases(code, cases)
    assert result["passed"] is True


def test_code_executor_merge_sorted_lists():
    code = (
        "n, m = map(int, input().split())\n"
        "a = list(map(int, input().split()))\n"
        "b = list(map(int, input().split()))\n"
        "i = j = 0\n"
        "res = []\n"
        "while i < n and j < m:\n"
        "    if a[i] <= b[j]:\n"
        "        res.append(a[i]); i += 1\n"
        "    else:\n"
        "        res.append(b[j]); j += 1\n"
        "res.extend(a[i:])\n"
        "res.extend(b[j:])\n"
        "print(' '.join(map(str, res)))\n"
    )
    cases = [
        {"input": "3 3\n1 2 4\n1 3 4", "expected_output": "1 1 2 3 4 4"},
        {"input": "3 3\n1 3 5\n2 4 6", "expected_output": "1 2 3 4 5 6"},
        {"input": "2 2\n1 1\n1 1", "expected_output": "1 1 1 1"},
    ]
    result = CodeExecutor.run_test_cases(code, cases)
    assert result["passed"] is True


# ---------- 误解标签对齐回归（v2：14 条 reviewed + 96 条 draft） ----------
def test_misconception_tag_template_detected():
    # TAG-001：v3.3 中 MIS-NET-024 仍为 draft（通用模板）
    q = make_mc(misconception_tag="MIS-NET-024")
    reason = QuestionValidator.check_misconception_tag_informativeness(q)
    assert reason and "通用模板" in reason


def test_misconception_tag_reviewed_ok():
    # MIS-DS-001 已人工复核（reviewed，具体误区），不判模板化
    q = make_mc(misconception_tag="MIS-DS-001")
    assert QuestionValidator.check_misconception_tag_informativeness(q) == ""


def test_distractor_tag_relevance_detected():
    # OPTION-002：干扰项与已复核标签的具体误区无关
    q = make_mc(
        misconception_tag="MIS-DS-006",  # reviewed，wrong_pattern 关于栈 top/判满
        answer="A",
        options={"A": "栈顶指针指向栈顶元素", "B": "系统重启", "C": "链表", "D": "树"},
    )
    issues = QuestionValidator.check_distractor_tag_relevance(q)
    assert any("B" in issue for issue in issues)


def test_validate_agent_flags_templated_tag():
    q = make_mc(misconception_tag="MIS-NET-024")
    report = ValidateAgent().run(ValidateQuestionRequest(question=q)).data
    assert report.is_valid is True  # draft 标签为 warning，不判 invalid
    assert any("通用模板" in w for w in report.warnings)


def test_validate_agent_draft_tag_on_fallback_is_notice():
    # 回退模板题/占位题的 draft 标签属于已知基线问题，冻结审计下降级为 notice
    q = make_mc(
            misconception_tag="MIS-NET-024",
        source_type="kg_rag_deterministic_fallback",
        source="kg_rag_deterministic_fallback",
    )
    report = ValidateAgent().run(
        ValidateQuestionRequest(question=q, mode="frozen_bank_audit")
    ).data
    assert report.is_valid is True
    assert report.warnings == []
    assert any("通用模板" in n for n in report.notices)


def test_validate_agent_draft_tag_on_real_generation_still_warns():
    # 真实生成题即使 source_type 未标记占位，draft 标签仍为 warning
    q = make_mc(
            misconception_tag="MIS-NET-024",
        source_type="ai_generated",
        source="ai_generated",
    )
    report = ValidateAgent().run(
        ValidateQuestionRequest(question=q, mode="frozen_bank_audit")
    ).data
    assert report.is_valid is True
    assert any("通用模板" in w for w in report.warnings)
    assert report.notices == []


def test_validate_agent_explicit_placeholder_is_notice():
    # 显式 is_placeholder=true 的题目同样降级为 notice
    q = make_mc(
            misconception_tag="MIS-NET-024",
        source_type="ai_generated",
        is_placeholder=True,
    )
    report = ValidateAgent().run(
        ValidateQuestionRequest(question=q, mode="frozen_bank_audit")
    ).data
    assert report.warnings == []
    assert any("通用模板" in n for n in report.notices)


def test_draft_tag_hard_fail_switch(monkeypatch):
    # HJY 复核完成后可通过开关把 draft 标签升级为 hard fail
    monkeypatch.setattr(ValidateAgent, "DRAFT_TAG_AS_HARD_FAIL", True)
    q = make_mc(misconception_tag="MIS-NET-024")
    report = ValidateAgent().run(ValidateQuestionRequest(question=q)).data
    assert report.is_valid is False
    assert report.fail_categories.get("knowledge_mismatch", 0) >= 1
    assert any("通用模板" in reason for reason in report.fail_reasons)


# ---------- 题干可解性（STEM-001）与无图风险（MEDIA-001） ----------
def test_stem_solvability_detected():
    # STEM-001：while(i<n) i*=2 缺少变量 i 初始值
    q = make_mc(stem="执行以下代码后输出是什么：while(i<n) i*=2")
    reason = QuestionValidator.check_stem_solvability(q)
    assert reason and "初始化" in reason


def test_stem_solvability_ok():
    q = make_mc(stem="执行以下代码后输出是什么：int i=1; while(i<n) i*=2")
    assert QuestionValidator.check_stem_solvability(q) == ""


def test_missing_image_risk_detected():
    # MEDIA-001：解析引用图信息，但题干未提供图内容
    q = make_mc(stem="某网络中主机 A 与 B 通信", analysis="如图中所示，接口地址为 192.168.1.1")
    reason = QuestionValidator.check_missing_image_risk(q)
    assert reason and "无图" in reason


def test_missing_image_risk_ok():
    q = make_mc(stem="如图中拓扑所示，主机 A 与 B 通信", analysis="如图中所示，接口地址为 192.168.1.1")
    assert QuestionValidator.check_missing_image_risk(q) == ""
