"""试卷展示层排序工具。

排序只影响试卷展示和导出顺序，不改变组卷候选集合与约束计算结果。
"""
from __future__ import annotations

from typing import Any


SAMPLE_SUBJECT_ORDER = (
    "数据结构",
    "计算机组成原理",
    "操作系统",
    "计算机网络",
)

SAMPLE_TYPE_ORDER = {
    "single_choice": 0,
    "multiple_choice": 0,
    "单选题": 0,
    "short_answer": 1,
    "综合应用题": 1,
    "programming": 1,
    "程序设计题": 1,
}


def _item_value(item: Any, key: str) -> Any:
    if isinstance(item, dict):
        return item.get(key)
    return getattr(item, key, None)


def _question_id(item: Any) -> str:
    return str(_item_value(item, "question_id") or "")


def _source_number(item: Any) -> tuple[int, int]:
    """返回 (真实样卷题号优先级，题号或生成序号)。

    AI 生成题没有样卷原始题号时，question_number 已由生成批次按顺序分配，
    因此仍能保持批次内的稳定顺序。
    """
    question_number = _item_value(item, "question_number")
    try:
        number = int(question_number or 0)
    except (TypeError, ValueError):
        number = 0
    year = _item_value(item, "year")
    try:
        year_value = int(year or 0)
    except (TypeError, ValueError):
        year_value = 0
    return (0 if number > 0 else 1, number, 0 if year_value > 0 else 1, year_value)


def sample_structure_sort_key(item: Any) -> tuple[Any, ...]:
    question_type = str(_item_value(item, "question_type") or "")
    subject = str(_item_value(item, "subject") or "")
    subject_rank = (
        SAMPLE_SUBJECT_ORDER.index(subject)
        if subject in SAMPLE_SUBJECT_ORDER
        else len(SAMPLE_SUBJECT_ORDER)
    )
    return (
        SAMPLE_TYPE_ORDER.get(question_type, len(SAMPLE_TYPE_ORDER)),
        subject_rank,
        subject,
        *_source_number(item),
        _question_id(item),
    )


def order_items_by_sample_structure(items: list[Any]) -> list[Any]:
    return sorted(items, key=sample_structure_sort_key)


def order_items_by_ids(items: list[Any], question_order: list[str]) -> list[Any]:
    order_by_id = {str(question_id): index for index, question_id in enumerate(question_order)}
    if len(order_by_id) != len(question_order):
        raise ValueError("question_order 存在重复题目 ID")
    item_ids = [_question_id(item) for item in items]
    if len(item_ids) != len(set(item_ids)):
        raise ValueError("试卷题目 ID 存在重复")
    if set(item_ids) != set(order_by_id):
        raise ValueError("question_order 必须与试卷题目集合完全一致")
    return sorted(items, key=lambda item: order_by_id[_question_id(item)])


def reorder_paper_result(
    result: dict[str, Any],
    *,
    order_mode: str,
    question_order: list[str] | None = None,
) -> dict[str, Any]:
    selected_items = result.get("selected_items") or []
    export_items = result.get("export_items") or []
    if order_mode == "sample_structure":
        ordered_selected = order_items_by_sample_structure(list(selected_items))
        ordered_export = order_items_by_sample_structure(list(export_items))
    elif order_mode == "custom":
        if not question_order:
            raise ValueError("自定义排序必须提供 question_order")
        ordered_selected = order_items_by_ids(list(selected_items), question_order)
        export_order = [
            question_id
            for question_id in question_order
            if any(_question_id(item) == question_id for item in export_items)
        ]
        ordered_export = order_items_by_ids(list(export_items), export_order)
    else:
        raise ValueError("order_mode 仅支持 sample_structure 或 custom")

    ordered_result = dict(result)
    ordered_result["selected_items"] = ordered_selected
    ordered_result["export_items"] = ordered_export
    return ordered_result
