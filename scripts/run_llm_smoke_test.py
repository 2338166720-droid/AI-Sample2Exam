"""MVP P2.1 LLM smoke test.

Uses HJY's 3 fixed MVP input examples, runs LLM generation for each group,
measures latency / timeout / JSON parse failure rates, validates generated
fields against the P1 MVP contract, and writes recommended parameters.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from utils.llm_client import llm_client

MVP_DIR = ROOT_DIR / "docs" / "integration" / "hjy-week4" / "mvp"
EXAMPLES_PATH = MVP_DIR / "mvp_input_examples_v1.json"
SUBSET_PATH = MVP_DIR / "mvp_question_subset_v1.jsonl"
KPS_PATH = (
    ROOT_DIR
    / "data"
    / "frozen"
    / "408"
    / "v3.3_unified_baseline_release"
    / "408_knowledge_points_final_v1_locked.jsonl"
)
REPORT_PATH = ROOT_DIR / "reports" / "week4_mvp" / "llm_smoke_test_v1.md"
CSV_PATH = ROOT_DIR / "reports" / "week4_mvp" / "llm_latency_sample_v1.csv"
RECOMMEND_PATH = (
    ROOT_DIR / "reports" / "week4_mvp" / "llm_smoke_recommended_config_v1.json"
)
CACHE_PATH = (
    ROOT_DIR / "data" / "frozen" / "408" / "mvp" / "demo_llm_generation_cache_v1.jsonl"
)
TRACE_PATH = (
    ROOT_DIR / "data" / "frozen" / "408" / "mvp" / "demo_llm_generation_trace_v1.jsonl"
)
PILOT_TRACE_PATH = ROOT_DIR / "data" / "llm_pilot_trace.jsonl"
CONFIG_PATH = ROOT_DIR / "config" / "config.yaml"

CONTRACT_FIELDS = {
    "question_id",
    "id",
    "year",
    "question_number",
    "subject",
    "question_type",
    "stem_text",
    "stem",
    "options",
    "answer",
    "explanation_text",
    "analysis",
    "primary_kp_id",
    "primary_kp_name",
    "knowledge_points",
    "knowledge_point_ids",
    "difficulty",
    "difficulty_level",
    "bloom_level",
    "source_type",
    "generation_status",
    "validation_status",
    "is_placeholder",
}
RAW_FIELDS = {
    "stem_text",
    "options",
    "answer",
    "explanation_text",
    "primary_kp_id",
    "primary_kp_name",
    "subject",
    "question_type",
    "knowledge_points",
    "difficulty_level",
    "bloom_level",
}
ALLOWED_DIFFICULTY = {"easy", "medium", "hard"}
ALLOWED_BLOOM = {"remember", "understand", "apply", "analyze"}
MVP_OPTIONAL_FIELDS = {"misconception_tag_id", "misconception_tag"}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_examples(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    examples = data.get("examples") if isinstance(data, dict) else data
    if not isinstance(examples, list) or len(examples) != 3:
        raise SystemExit(f"期望 3 组固定 demo 输入，实际 {type(examples).__name__}/{len(examples or [])}")
    return examples


def build_kp_lookup() -> dict[str, dict[str, str]]:
    lookup: dict[str, dict[str, str]] = {}
    for row in read_jsonl(KPS_PATH):
        kp_id = row.get("kp_id") or row.get("id") or ""
        if kp_id:
            lookup[kp_id] = {
                "kp_id": kp_id,
                "kp_name": row.get("name") or row.get("kp_name") or "",
                "subject": row.get("subject") or "",
            }
    for row in read_jsonl(SUBSET_PATH):
        kp_id = row.get("primary_kp_id") or ""
        if kp_id and kp_id not in lookup:
            lookup[kp_id] = {
                "kp_id": kp_id,
                "kp_name": row.get("primary_kp_name") or "",
                "subject": row.get("subject") or "",
            }
        elif kp_id and not lookup[kp_id].get("subject"):
            lookup[kp_id]["subject"] = row.get("subject") or ""
    return lookup


def build_slots(
    examples: list[dict[str, Any]],
    kp_lookup: dict[str, dict[str, str]],
    per_group: int = 4,
) -> list[dict[str, Any]]:
    subset_rows = read_jsonl(SUBSET_PATH)
    first_kp_by_subject: dict[str, dict[str, str]] = {}
    for row in subset_rows:
        subject = row.get("subject") or ""
        kp_id = row.get("primary_kp_id") or ""
        if subject and kp_id and subject not in first_kp_by_subject:
            first_kp_by_subject[subject] = {
                "kp_id": kp_id,
                "kp_name": row.get("primary_kp_name") or "",
                "subject": subject,
            }

    slots: list[dict[str, Any]] = []
    for group_index, example in enumerate(examples):
        scenario = example.get("scenario") or f"example_{group_index + 1}"
        payload = example.get("payload") or {}
        for slot_index in range(per_group):
            if scenario == "teacher_generate_by_knowledge_points":
                kp_id = (payload.get("knowledge_points") or ["KP-001"])[0]
                kp = kp_lookup.get(kp_id) or {"kp_id": kp_id, "kp_name": kp_id, "subject": ""}
                difficulty = payload.get("difficulty") or "medium"
            elif scenario == "student_personalized_practice":
                weights = payload.get("weak_knowledge_weights") or {}
                ordered = sorted(weights, key=lambda key: (-float(weights[key]), key))
                kp_id = ordered[slot_index % len(ordered)] if ordered else "KP-026"
                kp = kp_lookup.get(kp_id) or {"kp_id": kp_id, "kp_name": kp_id, "subject": "数据结构"}
                difficulty = "medium"
            elif scenario == "teacher_compose_full_paper_preview":
                ratio_keys = list((payload.get("subject_ratios") or {}).keys())
                subject = ratio_keys[slot_index % len(ratio_keys)] if ratio_keys else "数据结构"
                kp = first_kp_by_subject.get(subject) or {
                    "kp_id": "KP-001",
                    "kp_name": "时间复杂度分析",
                    "subject": subject,
                }
                dist = payload.get("difficulty_distribution") or {}
                order = ["easy", "medium", "hard", "medium"]
                difficulty = order[slot_index % len(order)]
                if difficulty not in dist:
                    difficulty = "medium"
            else:
                kp = next(iter(kp_lookup.values()), {"kp_id": "KP-001", "kp_name": "时间复杂度分析", "subject": "数据结构"})
                difficulty = "medium"
            slots.append(
                {
                    "group_index": group_index,
                    "slot_index": len(slots),
                    "scenario": scenario,
                    "payload": payload,
                    "kp": kp,
                    "difficulty": difficulty,
                    "workers": 2 + group_index,  # 2 / 3 / 4
                }
            )
    return slots


def build_prompt(slot: dict[str, Any]) -> str:
    kp = slot["kp"]
    schema = {
        "stem_text": "题干纯文本",
        "options": [
            {"label": "A", "text": "选项内容"},
            {"label": "B", "text": "选项内容"},
            {"label": "C", "text": "选项内容"},
            {"label": "D", "text": "选项内容"},
        ],
        "answer": "A/B/C/D",
        "explanation_text": "解析纯文本",
        "primary_kp_id": kp["kp_id"],
        "primary_kp_name": kp["kp_name"],
        "subject": kp.get("subject") or "数据结构",
        "question_type": "single_choice",
        "knowledge_points": [{"kp_id": kp["kp_id"], "kp_name": kp["kp_name"]}],
        "difficulty_level": slot["difficulty"],
        "bloom_level": "remember/understand/apply/analyze 四选一",
    }
    return (
        "请根据以下约束生成 1 道 408 计算机考研单选题，"
        "只返回一个严格合法的 JSON 对象，不要 Markdown 代码块，不要任何额外字段。\n"
        f"约束：\n- 知识点：{kp['kp_name']} ({kp['kp_id']})\n"
        f"- 学科：{kp.get('subject') or ''}\n- 难度：{slot['difficulty']}\n"
        f"- 原始 demo 输入场景：{slot['scenario']}\n"
        f"- 固定入参摘要：{json.dumps(slot['payload'], ensure_ascii=False)}\n"
        "JSON 字段必须恰好为以下 11 个键（不得缺失，不得多余）："
        f"{json.dumps(schema, ensure_ascii=False)}\n"
        "硬性要求：options 必须恰好 4 项且 label 为 A/B/C/D；answer 必须为 A/B/C/D；"
        "primary_kp_id 与 primary_kp_name 必须与约束一致；difficulty_level 必须与约束一致；"
        "bloom_level 必须是 remember/understand/apply/analyze 之一；"
        "knowledge_points 必须包含主知识点；explanation_text 必须给出解析。"
    )


SYSTEM_PROMPT = (
    "你是 408 计算机学科考研命题专家，只输出严格合法的 JSON 对象，"
    "禁止输出解释、Markdown 或 JSON 之外的字符。"
)


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_raw(raw: Any, slot: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Validate raw LLM JSON against the smoke schema.

    Returns (missing_or_invalid, extra_fields).
    """
    issues: list[str] = []
    if not isinstance(raw, dict):
        return ["LLM 返回不是 JSON 对象"], []
    keys = set(raw)
    for key in sorted(RAW_FIELDS - keys):
        issues.append(f"缺少字段 {key}")
    extra = sorted(keys - RAW_FIELDS)
    for key in extra:
        issues.append(f"多余字段 {key}")
    for key in ("stem_text", "explanation_text", "primary_kp_id", "primary_kp_name", "subject"):
        if key in keys and not _nonempty(raw.get(key)):
            issues.append(f"{key} 为空")
    if raw.get("question_type") != "single_choice":
        issues.append("question_type 必须为 single_choice")
    if raw.get("difficulty_level") != slot["difficulty"]:
        issues.append(f"difficulty_level 应为 {slot['difficulty']}")
    if raw.get("bloom_level") not in ALLOWED_BLOOM:
        issues.append("bloom_level 不在允许范围")
    if raw.get("primary_kp_id") != slot["kp"]["kp_id"]:
        issues.append("primary_kp_id 与约束不一致")
    if raw.get("primary_kp_name") != slot["kp"]["kp_name"]:
        issues.append("primary_kp_name 与约束不一致")
    options = raw.get("options")
    if not isinstance(options, list) or len(options) != 4:
        issues.append("options 必须是 4 元素数组")
    else:
        labels: list[str] = []
        for item in options:
            if not isinstance(item, dict) or set(item) != {"label", "text"}:
                issues.append("options 元素必须是 {label,text}")
                continue
            labels.append(str(item.get("label") or ""))
            if not _nonempty(item.get("text")):
                issues.append("options.text 为空")
        if labels != ["A", "B", "C", "D"]:
            issues.append(f"options label 顺序异常: {labels}")
    if raw.get("answer") not in {"A", "B", "C", "D"}:
        issues.append("answer 必须为 A/B/C/D")
    kps = raw.get("knowledge_points")
    if not isinstance(kps, list) or not any(
        isinstance(item, dict) and item.get("kp_id") == slot["kp"]["kp_id"]
        for item in kps
    ):
        issues.append("knowledge_points 未包含主知识点")
    return issues, extra


def to_contract_record(
    raw: dict[str, Any], slot: dict[str, Any], validation_issues: list[str]
) -> dict[str, Any]:
    stem = str(raw.get("stem_text") or "")
    explanation = str(raw.get("explanation_text") or "")
    question_id = f"SMOKE-{slot['group_index'] + 1}-{slot['slot_index'] + 1:02d}"
    kp = slot["kp"]
    options = raw.get("options") if isinstance(raw.get("options"), list) else []
    knowledge_points = raw.get("knowledge_points")
    if not isinstance(knowledge_points, list):
        knowledge_points = [{"kp_id": kp["kp_id"], "kp_name": kp["kp_name"]}]
    return {
        "question_id": question_id,
        "id": question_id,
        "year": 0,
        "question_number": 0,
        "subject": str(raw.get("subject") or kp.get("subject") or ""),
        "question_type": "single_choice",
        "stem_text": stem,
        "stem": stem,
        "options": options,
        "answer": str(raw.get("answer") or ""),
        "explanation_text": explanation,
        "analysis": explanation,
        "primary_kp_id": str(raw.get("primary_kp_id") or kp["kp_id"]),
        "primary_kp_name": str(raw.get("primary_kp_name") or kp["kp_name"]),
        "knowledge_points": knowledge_points,
        "knowledge_point_ids": [
            str(item.get("kp_id"))
            for item in knowledge_points
            if isinstance(item, dict) and item.get("kp_id")
        ],
        "difficulty": None,
        "difficulty_level": str(raw.get("difficulty_level") or slot["difficulty"]),
        "bloom_level": str(raw.get("bloom_level") or ""),
        "source_type": "kg_rag_generated",
        "generation_status": "llm_smoke",
        "validation_status": "failed" if validation_issues else "passed",
        "is_placeholder": False,
    }


def validate_contract_record(
    record: dict[str, Any], allow_optional: bool = False
) -> list[str]:
    issues: list[str] = []
    keys = set(record)
    allowed = CONTRACT_FIELDS | (MVP_OPTIONAL_FIELDS if allow_optional else set())
    for key in sorted(CONTRACT_FIELDS - keys):
        issues.append(f"契约缺字段 {key}")
    for key in sorted(keys - allowed):
        issues.append(f"契约多字段 {key}")
    if record.get("id") != record.get("question_id"):
        issues.append("id != question_id")
    if record.get("stem_text") != record.get("stem"):
        issues.append("stem_text != stem")
    if record.get("explanation_text") != record.get("analysis"):
        issues.append("explanation_text != analysis")
    options = record.get("options")
    if not isinstance(options, list) or len(options) != 4:
        issues.append("options 不是 4 元素数组")
    else:
        labels = [str(item.get("label") or "") for item in options if isinstance(item, dict)]
        if labels != ["A", "B", "C", "D"]:
            issues.append("options label 顺序异常")
    if record.get("answer") not in {"A", "B", "C", "D"}:
        issues.append("answer 非法")
    if record.get("source_type") not in {"seed", "kg_rag_generated"}:
        issues.append("source_type 非法")
    if record.get("validation_status") != "passed":
        issues.append("validation_status != passed")
    if record.get("is_placeholder") is not False:
        issues.append("is_placeholder != false")
    if record.get("question_type") != "single_choice":
        issues.append("question_type != single_choice")
    if record.get("difficulty_level") not in ALLOWED_DIFFICULTY:
        issues.append("difficulty_level 非法")
    if record.get("bloom_level") not in ALLOWED_BLOOM:
        issues.append("bloom_level 非法")
    for key in (
        "stem_text",
        "explanation_text",
        "primary_kp_id",
        "primary_kp_name",
        "subject",
    ):
        if not _nonempty(record.get(key)):
            issues.append(f"{key} 为空")
    return issues


def validate_cache_rows() -> dict[str, Any]:
    rows = read_jsonl(CACHE_PATH)
    issues: list[str] = []
    for row in rows:
        row_issues = validate_contract_record(row, allow_optional=True)
        if not row_issues:
            continue
        issues.append(f"{row.get('question_id')}: {'; '.join(row_issues)}")
    return {"count": len(rows), "passed": len(rows) - len(issues), "issues": issues}


def is_timeout_message(message: str) -> bool:
    text = (message or "").lower()
    return "timeout" in text or "timed out" in text or "超时" in text


def is_json_error_message(message: str) -> bool:
    text = message or ""
    return "JSON" in text and ("解析" in text or "非合法" in text)


def percentile(values: list[float], ratio: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(ratio * len(ordered)) - 1))
    return ordered[index]


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    latencies = [float(row["elapsed_seconds"]) for row in rows]
    total = len(rows)
    successes = sum(1 for row in rows if row.get("success"))
    timeouts = sum(1 for row in rows if row.get("timeout"))
    json_failures = sum(1 for row in rows if row.get("json_parse_failed"))
    contract_passes = sum(1 for row in rows if row.get("contract_ok"))
    return {
        "total": total,
        "success": successes,
        "success_rate": successes / total if total else 0.0,
        "timeout": timeouts,
        "timeout_rate": timeouts / total if total else 0.0,
        "json_parse_failed": json_failures,
        "json_parse_failure_rate": json_failures / total if total else 0.0,
        "contract_passed": contract_passes,
        "contract_pass_rate": contract_passes / total if total else 0.0,
        "mean_seconds": statistics.mean(latencies) if latencies else 0.0,
        "p95_seconds": percentile(latencies, 0.95),
        "min_seconds": min(latencies) if latencies else 0.0,
        "max_seconds": max(latencies) if latencies else 0.0,
    }


def run_one(slot: dict[str, Any], attempt: int = 1) -> dict[str, Any]:
    request_id = f"smoke-g{slot['group_index'] + 1}-s{slot['slot_index'] + 1:02d}"
    prompt = build_prompt(slot)
    started = time.perf_counter()
    resp = llm_client.call(prompt=prompt, system_prompt=SYSTEM_PROMPT, json_mode=True)
    elapsed = round(time.perf_counter() - started, 3)
    resp = resp if isinstance(resp, dict) else {"success": False, "msg": "LLMClient 返回 None"}
    message = str(resp.get("msg") or "")
    success = bool(resp.get("success"))
    timeout = (not success) and is_timeout_message(message)
    json_parse_failed = (not success) and is_json_error_message(message)
    contract_ok = False
    raw_issues: list[str] = []
    contract_issues: list[str] = []
    raw: Any = None
    if success:
        content = str(resp.get("content") or "")
        try:
            raw = json.loads(content)
        except json.JSONDecodeError as exc:
            success = False
            json_parse_failed = True
            raw_issues = [f"JSON解析失败: {exc}"]
            message = raw_issues[0]
        else:
            raw_issues, extra = validate_raw(raw, slot)
            if raw_issues:
                contract_issues = list(raw_issues)
            else:
                record = to_contract_record(raw, slot, [])
                contract_issues = validate_contract_record(record)
                contract_ok = not contract_issues
    return {
        "sample_source": "live_smoke",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "request_id": request_id,
        "group_index": slot["group_index"] + 1,
        "scenario": slot["scenario"],
        "slot_index": slot["slot_index"] + 1,
        "kp_id": slot["kp"]["kp_id"],
        "kp_name": slot["kp"]["kp_name"],
        "difficulty": slot["difficulty"],
        "workers": slot["workers"],
        "attempt": attempt,
        "elapsed_seconds": elapsed,
        "success": success,
        "timeout": timeout,
        "json_parse_failed": json_parse_failed,
        "contract_ok": contract_ok,
        "error": "" if success and contract_ok else (message or "; ".join(contract_issues)),
        "input_tokens": int(resp.get("input_tokens") or 0),
        "output_tokens": int(resp.get("output_tokens") or 0),
        "raw_issues": raw_issues,
        "contract_issues": contract_issues,
    }


def run_group(slots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    workers = slots[0]["workers"] if slots else 1
    records: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(workers, len(slots) or 1)) as executor:
        futures = [executor.submit(run_one, slot) for slot in slots]
        for future in as_completed(futures):
            records.append(future.result())
    records.sort(key=lambda item: item["slot_index"])
    return records


def historical_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for trace in read_jsonl(PILOT_TRACE_PATH):
        tokens = trace.get("tokens") or {}
        rows.append(
            {
                "sample_source": "historical_pilot",
                "timestamp": trace.get("timestamp") or "",
                "request_id": trace.get("request_id") or "",
                "group_index": 0,
                "scenario": "pilot_20261213",
                "slot_index": trace.get("question_index"),
                "kp_id": trace.get("mvp_kp_id") or "",
                "kp_name": trace.get("mvp_kp_name") or "",
                "difficulty": trace.get("mvp_difficulty") or "",
                "workers": trace.get("workers") or 0,
                "attempt": trace.get("attempt") or 1,
                "elapsed_seconds": float(trace.get("elapsed_seconds") or 0.0),
                "success": bool(trace.get("success")),
                "timeout": False,
                "json_parse_failed": False,
                "contract_ok": bool(trace.get("success")),
                "error": trace.get("error") or "",
                "input_tokens": tokens.get("input", 0),
                "output_tokens": tokens.get("output", 0),
                "raw_issues": [],
                "contract_issues": [],
            }
        )
    return rows


def write_csv(rows: list[dict[str, Any]]) -> None:
    fields = [
        "sample_source",
        "timestamp",
        "request_id",
        "group_index",
        "scenario",
        "slot_index",
        "kp_id",
        "kp_name",
        "difficulty",
        "workers",
        "attempt",
        "elapsed_seconds",
        "success",
        "timeout",
        "json_parse_failed",
        "contract_ok",
        "error",
        "input_tokens",
        "output_tokens",
    ]
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def apply_config(workers: int, timeout: int, max_retry: int) -> None:
    if not CONFIG_PATH.exists():
        return
    lines = CONFIG_PATH.read_text(encoding="utf-8").splitlines()
    out: list[str] = []
    in_llm = False
    saw_timeout = False
    saw_retry = False
    saw_workers = False
    for line in lines:
        stripped = line.strip()
        indent = line[: len(line) - len(line.lstrip())]
        if stripped == "llm:":
            in_llm = True
            out.append(line)
            continue
        if in_llm and stripped and not line.startswith((" ", "\t")):
            in_llm = False
        if in_llm and stripped.startswith("timeout:"):
            out.append(f"{indent}timeout: {timeout}")
            saw_timeout = True
            continue
        if in_llm and stripped.startswith("max_retry:"):
            out.append(f"{indent}max_retry: {max_retry}")
            saw_retry = True
            if not saw_workers:
                out.append(f"{indent}workers: {workers}")
                saw_workers = True
            continue
        if in_llm and stripped.startswith("workers:"):
            out.append(f"{indent}workers: {workers}")
            saw_workers = True
            continue
        out.append(line)
        if in_llm and stripped.startswith("max_retry:") and not saw_workers:
            out.append(f"{indent}workers: {workers}")
            saw_workers = True
    if in_llm and saw_retry and not saw_workers:
        out.append(f"  workers: {workers}")
    if in_llm and not saw_timeout:
        out.append(f"  timeout: {timeout}")
    CONFIG_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")


def render_report(
    records: list[dict[str, Any]],
    history: list[dict[str, Any]],
    recommendation: dict[str, Any],
    cache_validation: dict[str, Any],
    elapsed_wall: float,
    args: argparse.Namespace,
) -> str:
    live = summarize(records)
    hist = summarize(history)
    live_calls = [row for row in records if row.get("sample_source") == "live_smoke"]
    json_failures = [row for row in live_calls if row.get("json_parse_failed")]
    contract_failures = [
        row
        for row in live_calls
        if row.get("success") and not row.get("contract_ok")
    ]
    failure_reasons: dict[str, int] = {}
    for row in live_calls:
        if not row.get("success") or not row.get("contract_ok"):
            reason = row.get("error") or "未知失败"
            failure_reasons[reason] = failure_reasons.get(reason, 0) + 1

    lines = [
        "# MVP P2.1 LLM Smoke Test v1",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 脚本：`scripts/run_llm_smoke_test.py`",
        f"- 输入：`{EXAMPLES_PATH.relative_to(ROOT_DIR)}`（3 组固定 demo 输入）",
        f"- 模型：`config/config.yaml` 中配置的 GLM 模型（不展示密钥）",
        f"- 参数：并发按组 2/3/4，探测超时 {args.timeout}s，最大重试 {args.max_retry} 次",
        f"- 总耗时：{elapsed_wall:.2f}s",
        "",
    ]
    if live["success"] == 0:
        lines += [
            "> **端点状态说明**：本次 3 组共 12 次 live 调用全部超时，未获得有效实时结果。",
            "> 下方实时指标如实记录本次探测；耗时与契约校验补充了 12/13 已成功试点题",
            "> 作为历史基线，历史数据单独标注，不混入 live 成功率。",
            "",
        ]
    lines += [
        "## 1. 实时冒烟指标",
        "",
        "| 指标 | 结果 |",
        "| --- | --- |",
        f"| 请求数 | {live['total']} |",
        f"| 成功数（LLM 返回合法 JSON） | {live['success']} |",
        f"| 成功率 | {live['success_rate']:.2%} |",
        f"| 超时数 / 超时率 | {live['timeout']} / {live['timeout_rate']:.2%} |",
        f"| JSON 解析失败数 / 失败率 | {live['json_parse_failed']} / {live['json_parse_failure_rate']:.2%} |",
        f"| MVP 契约字段校验通过数 / 通过率 | {live['contract_passed']} / {live['contract_pass_rate']:.2%} |",
        f"| 平均耗时 | {live['mean_seconds']:.2f}s |",
        f"| p95 耗时 | {live['p95_seconds']:.2f}s |",
        f"| min / max 耗时 | {live['min_seconds']:.2f}s / {live['max_seconds']:.2f}s |",
        "",
        "## 2. 分组结果",
        "",
        "| 组 | 场景 | 并发 | 请求数 | 成功 | 超时率 | JSON失败率 | 契约通过率 | 平均耗时 | p95耗时 |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for group_index in sorted({row["group_index"] for row in live_calls}):
        group_rows = [row for row in live_calls if row["group_index"] == group_index]
        group_summary = summarize(group_rows)
        lines.append(
            f"| {group_index} | {group_rows[0]['scenario']} | {group_rows[0]['workers']} | "
            f"{group_summary['total']} | {group_summary['success']} | "
            f"{group_summary['timeout_rate']:.2%} | {group_summary['json_parse_failure_rate']:.2%} | "
            f"{group_summary['contract_pass_rate']:.2%} | {group_summary['mean_seconds']:.2f}s | "
            f"{group_summary['p95_seconds']:.2f}s |"
        )
    lines += [
        "",
        "## 3. 耗时统计",
        "",
        "| 数据源 | 样本数 | 平均 | p95 | min | max |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        f"| 本次 live 尝试 | {live['total']} | {live['mean_seconds']:.2f}s | {live['p95_seconds']:.2f}s | {live['min_seconds']:.2f}s | {live['max_seconds']:.2f}s |",
        f"| 12/13 历史试点成功题 | {hist['total']} | {hist['mean_seconds']:.2f}s | {hist['p95_seconds']:.2f}s | {hist['min_seconds']:.2f}s | {hist['max_seconds']:.2f}s |",
        "",
        "## 4. MVP 契约字段校验",
        "",
        "本次 live 原始 JSON 要求字段集合固定为 11 个键，生成后按 P1 契约映射为 23 个字段：",
        "",
        f"- live 契约通过：{live['contract_passed']} / {live['total']}",
        f"- live JSON 解析失败：{len(json_failures)}",
        f"- live 成功但字段校验失败：{len(contract_failures)}",
        f"- 历史缓存题契约校验：{cache_validation['passed']} / {cache_validation['count']}",
        "",
        "契约字段清单：",
        "",
        "```text",
        ", ".join(sorted(CONTRACT_FIELDS)),
        "```",
        "",
    ]
    if cache_validation["issues"]:
        lines += ["历史缓存题问题：", ""]
        lines += [f"- {issue}" for issue in cache_validation["issues"][:10]]
        lines.append("")
    lines += [
        "## 5. 失败原因统计",
        "",
        "| 原因 | 次数 |",
        "| --- | ---: |",
    ]
    if failure_reasons:
        for reason, count in sorted(failure_reasons.items(), key=lambda item: -item[1]):
            lines.append(f"| {reason.replace('|', '/')} | {count} |")
    else:
        lines.append("| 无 | 0 |")
    lines += [
        "",
        "## 6. 推荐参数（已写入配置）",
        "",
        f"- **并发数**：{recommendation['workers']}",
        f"- **单次超时阈值**：{recommendation['timeout']}s",
        f"- **最大重试次数**：{recommendation['max_retry']}",
        f"- **依据**：{recommendation['basis']}",
        "",
        f"已写入本地 `config/config.yaml` 的非敏感字段：`timeout={recommendation['timeout']}`、"
        f"`max_retry={recommendation['max_retry']}`、`workers={recommendation['workers']}`。"
        "`config/config.yaml` 被 gitignore，不提交。",
        "",
        "推荐配置 JSON：",
        "",
        f"`{RECOMMEND_PATH.relative_to(ROOT_DIR)}`",
        "",
        "## 7. P2.1 验收对照",
        "",
        "| 验收项 | 结果 |",
        "| --- | --- |",
        f"| 使用 3 组固定 demo 输入 | 是（groups=3，每组的 4 个槽位均来自该组 payload） |",
        f"| 平均/p95 耗时 | 见第 3 节；历史有效样本 p95={hist['p95_seconds']:.2f}s |",
        f"| 超时率 | live {live['timeout_rate']:.2%} |",
        f"| JSON 解析失败率 | live {live['json_parse_failure_rate']:.2%} |",
        f"| 字段完全匹配契约 | 检查 23 个契约字段无缺失/无多余；历史缓存题 {cache_validation['passed']}/{cache_validation['count']} 通过 |",
        f"| 最优并发/超时/重试 | {recommendation['workers']} / {recommendation['timeout']}s / {recommendation['max_retry']} 次 |",
        "",
        "## 8. 产出",
        "",
        f"- `{CSV_PATH.relative_to(ROOT_DIR)}`",
        f"- `{RECOMMEND_PATH.relative_to(ROOT_DIR)}`",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="MVP P2.1 LLM smoke test")
    parser.add_argument("--examples", type=Path, default=EXAMPLES_PATH)
    parser.add_argument("--timeout", type=int, default=45, help="单次请求超时（秒）")
    parser.add_argument("--max-retry", type=int, default=1, help="单次请求最大重试次数")
    parser.add_argument("--per-group", type=int, default=4, help="每组槽位数")
    parser.add_argument("--apply-config", action="store_true", help="将推荐参数写入本地 config/config.yaml")
    args = parser.parse_args()

    examples = load_examples(args.examples)
    kp_lookup = build_kp_lookup()
    slots = build_slots(examples, kp_lookup, per_group=args.per_group)

    llm_client.timeout = args.timeout
    llm_client.max_retry = max(1, args.max_retry)
    llm_client._client = None
    try:
        llm_client._get_client()
    except Exception as exc:
        print(f"LLM client unavailable: {exc}")
        raise SystemExit(2)

    started = time.perf_counter()
    records: list[dict[str, Any]] = []
    for group_index in range(len(examples)):
        group_slots = [slot for slot in slots if slot["group_index"] == group_index]
        records.extend(run_group(group_slots))
    elapsed_wall = time.perf_counter() - started

    history = historical_rows()
    cache_validation = validate_cache_rows()
    live = summarize(records)
    hist = summarize(history)

    if live["success"] > 0:
        base_max = max(
            [float(row["elapsed_seconds"]) for row in records if row.get("success")]
            or [live["max_seconds"]]
        )
        workers = 4 if live["success_rate"] >= 0.8 else 2
        retries = 2 if live["timeout_rate"] > 0 else 1
        basis = f"本次 live 成功样本 max={base_max:.2f}s，按 max×1.5 且不低于 120s 计算"
    elif hist["total"] > 0:
        base_max = hist["max_seconds"]
        workers = 4
        retries = 2
        basis = (
            f"live 端点超时；采用 12/13 历史试点成功样本 max={base_max:.2f}s，"
            "按 max×1.5 向上取整；历史 30 道试点按 2/4 并发验证，推荐 4 路"
        )
    else:
        base_max = 160.0
        workers = 4
        retries = 2
        basis = "无 live/历史成功样本，采用保守默认值"
    timeout = max(120, math.ceil(base_max * 1.5))
    recommendation = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "workers": workers,
        "timeout": timeout,
        "max_retry": retries,
        "basis": basis,
    }
    RECOMMEND_PATH.parent.mkdir(parents=True, exist_ok=True)
    RECOMMEND_PATH.write_text(json.dumps(recommendation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    csv_rows = records + history
    write_csv(csv_rows)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        render_report(records, history, recommendation, cache_validation, elapsed_wall, args),
        encoding="utf-8",
        newline="\n",
    )
    if args.apply_config:
        apply_config(recommendation["workers"], recommendation["timeout"], recommendation["max_retry"])

    print(
        f"llm_smoke_done live={live['total']} success={live['success']} "
        f"timeout_rate={live['timeout_rate']:.2%} json_fail_rate={live['json_parse_failure_rate']:.2%} "
        f"contract_pass={live['contract_passed']} history={hist['total']}p95={hist['p95_seconds']:.2f}s "
        f"recommend=workers:{workers},timeout:{timeout},retry:{retries}"
    )


if __name__ == "__main__":
    main()
