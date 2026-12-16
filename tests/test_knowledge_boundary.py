# -*- coding: utf-8 -*-
"""相邻知识点边界规则（KP-078 / KP-102）单元测试。

覆盖：
- 声明 KP-078 但题干/选项聚焦具体应用层协议 → 提示改挂 KP-102；
- 声明 KP-102 但只讨论体系结构/分层模型 → 提示改挂 KP-078；
- 只在选项中出现协议名也能命中；
- 非相关知识点或无越界信号时返回 None；
- ValidateAgent 仅在 new_generation 模式把边界漂移判为 hard fail，
  frozen_bank_audit 保持原口径。
"""
from __future__ import annotations

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.validate_agent import ValidateAgent
from core.api_models import ValidateQuestionRequest
from core.knowledge_boundary import check_knowledge_boundary
from core.schemas import MCQuestion


def make_question(
    stem: str,
    options: dict[str, str],
    answer: str = "A",
    knowledge_point: str = "计算机网络体系结构",
    primary_kp_id: str = "KP-078",
) -> MCQuestion:
    return MCQuestion(
        stem=stem,
        options=options,
        answer=answer,
        knowledge_point=knowledge_point,
        primary_kp_id=primary_kp_id,
        analysis="A 正确，B/C/D 错误。",
    )


# ---------- 1. 规则层 ----------
def test_kp078_stem_with_application_protocol_is_flagged():
    question = make_question(
        stem="下列哪个协议属于应用层协议？",
        options={"A": "HTTP", "B": "IP", "C": "TCP", "D": "ARP"},
    )
    boundary = check_knowledge_boundary(question)
    assert boundary is not None
    assert boundary["declared_kp_id"] == "KP-078"
    assert boundary["suggested_kp_id"] == "KP-102"
    assert "应用层协议" in boundary["matched_terms"]


def test_kp078_protocol_only_in_options_is_flagged():
    question = make_question(
        stem="关于分层模型，下列说法正确的是？",
        options={"A": "DNS 属于应用层", "B": "IP 属于传输层", "C": "TCP 属于网络层", "D": "ARP 属于会话层"},
    )
    boundary = check_knowledge_boundary(question)
    assert boundary is not None
    assert boundary["suggested_kp_id"] == "KP-102"


def test_kp078_architecture_only_is_clean():
    question = make_question(
        stem="OSI 参考模型共有几层？",
        options={"A": "5 层", "B": "6 层", "C": "7 层", "D": "8 层"},
        answer="C",
    )
    assert check_knowledge_boundary(question) is None


def test_kp102_architecture_only_is_flagged():
    question = make_question(
        stem="OSI 分层模型中，层间接口的作用是什么？",
        options={"A": "定义相邻层交互", "B": "定义路由", "C": "定义端口", "D": "定义帧"},
        knowledge_point="应用层协议",
        primary_kp_id="KP-102",
    )
    boundary = check_knowledge_boundary(question)
    assert boundary is not None
    assert boundary["suggested_kp_id"] == "KP-078"


def test_kp102_with_concrete_protocol_is_clean():
    question = make_question(
        stem="HTTP 协议默认使用的传输层协议是？",
        options={"A": "UDP", "B": "TCP", "C": "IP", "D": "ICMP"},
        answer="B",
        knowledge_point="应用层协议",
        primary_kp_id="KP-102",
    )
    assert check_knowledge_boundary(question) is None


def test_unrelated_kp_is_never_flagged():
    question = make_question(
        stem="HTTP 请求报文的方法有哪些？",
        options={"A": "GET", "B": "SELECT", "C": "PUSH", "D": "POP"},
        knowledge_point="队列的定义与操作",
        primary_kp_id="KP-006",
    )
    assert check_knowledge_boundary(question) is None


# ---------- 2. ValidateAgent 模式差异 ----------
def test_agent_new_generation_hard_fails_boundary_drift():
    question = make_question(
        stem="下列哪个协议属于应用层协议？",
        options={"A": "HTTP", "B": "IP", "C": "TCP", "D": "ARP"},
    )
    report = ValidateAgent().run(
        ValidateQuestionRequest(question=question, mode="new_generation")
    ).data
    assert report.is_valid is False
    assert report.validation_status == "invalid"
    assert report.knowledge_match is False
    assert report.knowledge_match_score == 0.0
    assert report.fail_categories["knowledge_mismatch"] >= 1
    assert any(
        (detail.get("matched_pattern") == "knowledge_boundary")
        for detail in (report.fail_details or [])
    )


def test_agent_frozen_bank_audit_skips_boundary_rule():
    question = make_question(
        stem="下列哪个协议属于应用层协议？",
        options={"A": "HTTP", "B": "IP", "C": "TCP", "D": "ARP"},
    )
    report = ValidateAgent().run(
        ValidateQuestionRequest(question=question, mode="frozen_bank_audit")
    ).data
    assert report.is_valid is True
    assert report.knowledge_match is True
    assert not any(
        (detail.get("matched_pattern") == "knowledge_boundary")
        for detail in (report.fail_details or [])
    )
