# -*- coding: utf-8 -*-
"""知识点边界规则：识别相邻知识点之间的明显串题。

当前只处理第四周试点暴露的 KP-078（计算机网络体系结构）与
KP-102（应用层协议）边界：
- 声明 KP-078，但题干出现 DNS/HTTP/FTP/SMTP 等具体应用层协议 → 实际属于 KP-102；
- 声明 KP-102，但题干只讨论 OSI/分层/协议栈/体系结构 → 实际属于 KP-078。

规则只在 `new_generation` 模式作为 hard fail 使用；冻结题库审计保持
原口径，避免把历史基线问题重复判为新增失败。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from core.schemas import MCQuestion

APPLICATION_LAYER_TERMS = (
    "DNS",
    "HTTP",
    "HTTPS",
    "FTP",
    "SMTP",
    "POP3",
    "IMAP",
    "DHCP",
    "SNMP",
    "TFTP",
    "Telnet",
    "URL",
    "万维网",
    "域名",
    "邮件",
    "应用层协议",
)

ARCHITECTURE_TERMS = (
    "OSI",
    "TCP/IP",
    "体系结构",
    "分层",
    "协议栈",
    "参考模型",
    "层间接口",
    "封装",
    "解封装",
)

BOUNDARY_RULES: Dict[str, Dict[str, Any]] = {
    "KP-078": {
        "suggested_kp_id": "KP-102",
        "suggested_kp_name": "应用层协议",
        "terms": APPLICATION_LAYER_TERMS,
        "reason": "声明为计算机网络体系结构，但题干聚焦具体应用层协议",
    },
    "KP-102": {
        "suggested_kp_id": "KP-078",
        "suggested_kp_name": "计算机网络体系结构",
        "terms": ARCHITECTURE_TERMS,
        "reason": "声明为应用层协议，但题干只讨论体系结构/分层模型",
        # 只把具体协议名当作“确实是应用层题”的豁免信号；
        # 通用词“应用层协议”本身不豁免，否则该规则永远不会触发。
        "block_terms": tuple(
            term for term in APPLICATION_LAYER_TERMS if term != "应用层协议"
        ),
    },
}


def check_knowledge_boundary(question: MCQuestion) -> Optional[Dict[str, Any]]:
    """返回边界冲突信息；无冲突时返回 None。"""
    kp_id = str(question.primary_kp_id or "")
    rule = BOUNDARY_RULES.get(kp_id)
    if not rule:
        return None
    text = " ".join(
        [question.stem or "", question.knowledge_point or ""]
        + [str(value) for value in (question.options or {}).values()]
    )
    if rule.get("block_terms") and any(term in text for term in rule["block_terms"]):
        return None
    matched = [term for term in rule["terms"] if term in text]
    if not matched:
        return None
    return {
        "declared_kp_id": kp_id,
        "suggested_kp_id": rule["suggested_kp_id"],
        "suggested_kp_name": rule["suggested_kp_name"],
        "matched_terms": matched,
        "reason": rule["reason"],
    }
