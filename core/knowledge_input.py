from __future__ import annotations

import re
from difflib import SequenceMatcher
from dataclasses import dataclass

from core.knowledge_points import KP_BY_ID, KP_BY_NAME, TAG_TO_NAME


@dataclass(frozen=True)
class ResolvedKnowledgePoint:
    kp_id: str
    kp_name: str


_EXTRA_ALIASES = {
    "B+树": "B树与B+树",
    "B+ Tree": "B树与B+树",
    "B+Tree": "B树与B+树",
    "b+树": "B树与B+树",
    "排序": "排序算法比较",
    "信息量机制": "信号量机制",
}

_SUBJECT_TOPIC_RULES = {
    "数据结构": (
        ("编码", "哈夫曼树与编码"),
    ),
    "计算机组成原理": (
        ("编码", "指令格式"),
        ("流水线", "指令流水线"),
        ("中断", "中断机制"),
        ("cache", "Cache映射方式"),
        ("高速缓存", "Cache映射方式"),
    ),
}


def _build_aliases() -> dict[str, str]:
    aliases: dict[str, str] = {}
    for name in KP_BY_NAME:
        aliases[name.casefold()] = name
    for alias, name in TAG_TO_NAME.items():
        if name in KP_BY_NAME:
            aliases.setdefault(alias.casefold(), name)
    for alias, name in _EXTRA_ALIASES.items():
        if name in KP_BY_NAME:
            aliases.setdefault(alias.casefold(), name)
    return aliases


_ALIASES = _build_aliases()
_SEGMENT_RE = re.compile(r"[,，。；;\n]|和")
_FILLER_RE = re.compile(r"我想要考察|我想要|我想|需要考察|需要|考察|考查|知识点")


def _clean_kp_text(value: str) -> str:
    text = _FILLER_RE.sub("", str(value or ""))
    text = re.sub(r"[\s，。；;、]+", "", text)
    return text.casefold()


def _alias_matches(text: str) -> list[ResolvedKnowledgePoint]:
    folded = text.casefold()
    candidates: list[tuple[str, str, int]] = []
    for alias, name in _ALIASES.items():
        start = 0
        while True:
            position = folded.find(alias, start)
            if position < 0:
                break
            candidates.append((alias, name, position))
            start = position + 1
    candidates.sort(key=lambda item: (-len(item[0]), item[2]))
    selected: list[tuple[int, int, ResolvedKnowledgePoint]] = []
    used_ranges: list[tuple[int, int]] = []
    for alias, name, position in candidates:
        end = position + len(alias)
        if any(position < old_end and end > old_start for old_start, old_end in used_ranges):
            continue
        used_ranges.append((position, end))
        selected.append((position, -len(alias), ResolvedKnowledgePoint(KP_BY_NAME[name], name)))
    selected.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in selected]


def _subject_topic_match(text: str) -> ResolvedKnowledgePoint | None:
    for subject, rules in _SUBJECT_TOPIC_RULES.items():
        if subject not in text:
            continue
        for keyword, kp_name in rules:
            if keyword.casefold() in text.casefold():
                return ResolvedKnowledgePoint(KP_BY_NAME[kp_name], kp_name)
    return None


def _fuzzy_alias_match(segment: str) -> ResolvedKnowledgePoint | None:
    cleaned = _clean_kp_text(segment)
    if len(cleaned) < 2:
        return None
    best: tuple[float, str, str] | None = None
    for alias, name in _ALIASES.items():
        ratio = SequenceMatcher(None, cleaned, alias).ratio()
        if ratio < 0.8:
            continue
        if best is None or ratio > best[0] or (ratio == best[0] and len(alias) > len(best[1])):
            best = (ratio, alias, name)
    if best is None:
        return None
    return ResolvedKnowledgePoint(KP_BY_NAME[best[2]], best[2])


def resolve_kp_value(value: str) -> list[ResolvedKnowledgePoint]:
    raw = str(value or "").strip()
    if not raw:
        return []
    if raw in KP_BY_ID:
        return [ResolvedKnowledgePoint(raw, KP_BY_ID[raw])]
    if raw in KP_BY_NAME:
        return [ResolvedKnowledgePoint(KP_BY_NAME[raw], raw)]

    folded_raw = raw.casefold()
    if folded_raw in _ALIASES:
        kp_name = _ALIASES[folded_raw]
        return [ResolvedKnowledgePoint(KP_BY_NAME[kp_name], kp_name)]

    resolved: list[ResolvedKnowledgePoint] = []
    seen: set[str] = set()
    segments = [item.strip() for item in _SEGMENT_RE.split(raw) if item.strip()]
    for segment in segments or [raw]:
        matches = _alias_matches(segment)
        if not matches:
            subject_match = _subject_topic_match(segment)
            matches = [subject_match] if subject_match else []
        if not matches:
            fuzzy_match = _fuzzy_alias_match(segment)
            matches = [fuzzy_match] if fuzzy_match else []
        for match in matches:
            if match.kp_id not in seen:
                resolved.append(match)
                seen.add(match.kp_id)
    return resolved


def resolve_kp_values(values: list[str] | None) -> list[ResolvedKnowledgePoint]:
    resolved: list[ResolvedKnowledgePoint] = []
    seen: set[str] = set()
    for value in values or []:
        for match in resolve_kp_value(value):
            if match.kp_id not in seen:
                resolved.append(match)
                seen.add(match.kp_id)
    return resolved
