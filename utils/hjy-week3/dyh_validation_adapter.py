import argparse
import html
import json
import re
from pathlib import Path
from typing import Any


QUESTION_TYPE_MAP = {
    "single_choice": "multiple_choice",
    "单选题": "multiple_choice",
    "multiple_choice": "multiple_choice",
    "多选题": "multiple_choice",
    "true_false": "true_false",
    "判断题": "true_false",
    "short_answer": "short_answer",
    "简答题": "short_answer",
    "programming": "programming",
    "编程题": "programming",
}

DIFFICULTY_MAP = {
    1: "easy",
    2: "easy",
    3: "medium",
    4: "hard",
    5: "hard",
}

BLOOM_LEVELS = {
    "remember",
    "understand",
    "apply",
    "analyze",
    "evaluate",
    "create",
}


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _plain_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    if "<" not in text:
        return re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _question_id(record: dict[str, Any]) -> str:
    question_id = record.get("question_id") or record.get("id")
    if not question_id:
        raise ValueError("question_id/id 不能为空")
    return str(question_id)


def _question_type(value: Any) -> str:
    raw_type = str(value or "").strip().lower()
    mapped_type = QUESTION_TYPE_MAP.get(raw_type)
    if not mapped_type:
        raise ValueError(f"不支持的题型: {value}")
    return mapped_type


def _options(record: dict[str, Any]) -> dict[str, str]:
    raw_options = record.get("options")
    if isinstance(raw_options, dict):
        return {str(label): _plain_text(text) for label, text in raw_options.items()}
    if isinstance(raw_options, list) and raw_options:
        if all(isinstance(item, dict) for item in raw_options):
            return {
                str(item["label"]): _plain_text(item.get("text", ""))
                for item in raw_options
                if item.get("label")
            }
        if all(isinstance(item, str) for item in raw_options):
            return {
                chr(ord("A") + index): _plain_text(text)
                for index, text in enumerate(raw_options)
            }
    raise ValueError("options 必须是 label/text 列表或选项字典")


def _answer(record: dict[str, Any], options: dict[str, str]) -> str:
    raw_answer = record.get("answer")
    if isinstance(raw_answer, (list, tuple)):
        answer = ",".join(str(item).strip() for item in raw_answer if str(item).strip())
    else:
        answer = str(raw_answer or "").strip()
    if answer not in options:
        raise ValueError(f"answer {answer} 不在选项 {list(options)} 中")
    return answer


def _difficulty(value: Any) -> str:
    if value is None:
        return "medium"
    if isinstance(value, int) and value in DIFFICULTY_MAP:
        return DIFFICULTY_MAP[value]
    normalized = str(value).strip().lower()
    if normalized in {"easy", "medium", "hard"}:
        return normalized
    raise ValueError(f"不支持的难度: {value}")


def _bloom_level(value: Any) -> str:
    if value is None:
        return "understand"
    normalized = str(value).strip().lower()
    if normalized not in BLOOM_LEVELS:
        raise ValueError(f"不支持的 Bloom 层级: {value}")
    return normalized


def to_mc_question(record: dict[str, Any]) -> dict[str, Any]:
    """Convert an internal 408 question to dyh's MCQuestion-compatible dict."""
    options = _options(record)
    stem = _plain_text(record.get("stem") or record.get("stem_text"))
    knowledge_point = _plain_text(
        record.get("primary_kp_name")
        or record.get("knowledge_point")
        or record.get("kp_name")
    )
    if not stem:
        raise ValueError(f"{_question_id(record)} 缺少题干")
    if not knowledge_point:
        raise ValueError(f"{_question_id(record)} 缺少知识点名称")

    source = (
        record.get("source")
        or record.get("source_type")
        or ("sample2exam_seed" if record.get("id") else "ai_generated")
    )
    analysis = _plain_text(
        record.get("analysis")
        or record.get("explanation_text")
        or record.get("explanation_html")
    )
    misconception_tag = _plain_text(
        record.get("misconception_tag") or record.get("misconception_tag_id")
    )

    return {
        "question_id": _question_id(record),
        "question_type": _question_type(record.get("question_type")),
        "stem": stem,
        "options": options,
        "answer": _answer(record, options),
        "knowledge_point": knowledge_point,
        "difficulty": _difficulty(
            record.get("difficulty_level") or record.get("difficulty")
        ),
        "bloom_level": _bloom_level(record.get("bloom_level")),
        "misconception_tag": misconception_tag or None,
        "analysis": analysis or None,
        "source": str(source),
    }


def to_validate_question_request(
    record: dict[str, Any],
    question_pool: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the payload expected by ValidateQuestionRequest."""
    request: dict[str, Any] = {"question": to_mc_question(record)}
    if question_pool is not None:
        request["question_pool"] = [to_mc_question(item) for item in question_pool]
    return request


def to_quality_report_request(
    record: dict[str, Any],
    question_pool: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the payload expected by QualityReportRequest."""
    return to_validate_question_request(record, question_pool)


def convert_question_bank(
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [to_mc_question(record) for record in records]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="内部题库 JSONL")
    parser.add_argument("--output", required=True, help="转换结果 JSON 文件")
    parser.add_argument("--pool", help="可选：语义查重题库 JSONL")
    parser.add_argument(
        "--mode",
        choices=["bank", "request"],
        default="bank",
        help="bank 输出 MCQuestion 数组；request 输出验证请求体",
    )
    args = parser.parse_args()

    records = load_jsonl(args.input)
    if args.mode == "request":
        pool = load_jsonl(args.pool) if args.pool else None
        output: Any = to_validate_question_request(records[0], pool)
    else:
        output = convert_question_bank(records)

    Path(args.output).write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if args.mode == "bank":
        print(f"converted {len(output)} questions")
    else:
        print("converted 1 validation request")


if __name__ == "__main__":
    main()
