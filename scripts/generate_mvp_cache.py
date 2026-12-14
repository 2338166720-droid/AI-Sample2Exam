"""P3: pre-generate MVP cache questions with trace and failure samples.

Modes:
- auto (default): try live LLM generation first; if fewer than 10 valid
  questions are produced, fall back to the validated 12/13 pilot questions.
- live: only live LLM generation.
- fallback: only use the validated 12/13 pilot questions.

Outputs:
- data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl
- data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl
- data/frozen/408/mvp/llm_failure_samples_v1.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(ROOT_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "scripts"))

from utils.llm_client import llm_client

try:
    from run_llm_smoke_test import (
        SYSTEM_PROMPT,
        build_prompt,
        validate_contract_record,
        validate_raw,
    )
except Exception:  # pragma: no cover
    SYSTEM_PROMPT = "你是 408 计算机学科考研命题专家，只输出严格合法的 JSON 对象。"
    build_prompt = None
    validate_contract_record = None
    validate_raw = None

FROZEN_DIR = ROOT_DIR / "data" / "frozen" / "408"
MVP_DIR = FROZEN_DIR / "mvp"
CACHE_PATH = MVP_DIR / "demo_llm_generation_cache_v1.jsonl"
TRACE_PATH = MVP_DIR / "demo_llm_generation_trace_v1.jsonl"
FAILURE_PATH = MVP_DIR / "llm_failure_samples_v1.jsonl"
LEGACY_FAILURE_PATH = ROOT_DIR / "reports" / "week4_mvp" / "llm_failure_samples_v1.jsonl"
PILOT_PATH = ROOT_DIR / "data" / "llm_pilot_v1.jsonl"
PILOT_TRACE_PATH = ROOT_DIR / "data" / "llm_pilot_trace.jsonl"
SUBSET_PATH = ROOT_DIR / "docs" / "integration" / "hjy-week4" / "mvp" / "mvp_question_subset_v1.jsonl"
KPS_PATH = (
    ROOT_DIR
    / "data"
    / "frozen"
    / "408"
    / "v3.3_unified_baseline_release"
    / "408_knowledge_points_final_v1_locked.jsonl"
)
TARGET_COUNT = 15
MIN_VALID = 10
# Preserve the existing 12 cache IDs, then add KP-026 from HJY example 2.
PREFERRED_KPS = ["KP-001", "KP-027", "KP-053", "KP-078", "KP-026", "KP-065", "KP-013", "KP-052", "KP-102", "KP-077"]
DIFFICULTIES = ["easy", "medium", "hard"]
CACHE_FIELDS = {
    "question_id", "id", "year", "question_number", "subject", "question_type",
    "stem_text", "stem", "options", "answer", "explanation_text", "analysis",
    "primary_kp_id", "primary_kp_name", "knowledge_points", "knowledge_point_ids",
    "difficulty", "difficulty_level", "bloom_level", "source_type",
    "generation_status", "validation_status", "is_placeholder",
    "misconception_tag_id", "misconception_tag",
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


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
    return lookup


def pilot_to_contract(
    row: dict[str, Any], kp: dict[str, str], question_id: str
) -> dict[str, Any]:
    options_obj = row.get("options") or {}
    if isinstance(options_obj, dict):
        options = [
            {"label": label, "text": str(options_obj.get(label) or "")}
            for label in sorted(options_obj)
        ]
    else:
        options = list(options_obj)
    stem = str(row.get("stem") or "")
    analysis = str(row.get("analysis") or "")
    kp_id = str(row.get("primary_kp_id") or kp.get("kp_id") or "")
    kp_name = str(row.get("knowledge_point") or kp.get("kp_name") or "")
    return {
        "question_id": question_id,
        "id": question_id,
        "year": 0,
        "question_number": 0,
        "subject": str(row.get("subject") or kp.get("subject") or ""),
        "question_type": "single_choice",
        "stem_text": stem,
        "stem": stem,
        "options": options,
        "answer": str(row.get("answer") or ""),
        "explanation_text": analysis,
        "analysis": analysis,
        "primary_kp_id": kp_id,
        "primary_kp_name": kp_name,
        "knowledge_points": [{"kp_id": kp_id, "kp_name": kp_name}],
        "knowledge_point_ids": [kp_id],
        "difficulty": None,
        "difficulty_level": str(row.get("difficulty") or ""),
        "bloom_level": str(row.get("bloom_level") or ""),
        "source_type": "kg_rag_generated",
        "generation_status": "llm_cached",
        "validation_status": "passed",
        "is_placeholder": False,
        "misconception_tag_id": row.get("misconception_tag_id"),
        "misconception_tag": row.get("misconception_tag"),
    }


def select_pilot_rows(target_count: int) -> list[tuple[dict[str, Any], dict[str, str]]]:
    pilot_rows = [
        row
        for row in read_jsonl(PILOT_PATH)
        if row.get("validation_status") == "valid" and not row.get("is_placeholder")
    ]
    if not pilot_rows:
        raise SystemExit(f"没有可用的历史试点题：{PILOT_PATH}")
    by_kp_diff: dict[tuple[str, str], dict[str, Any]] = {}
    for row in pilot_rows:
        kp_id = str(row.get("primary_kp_id") or "")
        difficulty = str(row.get("difficulty") or "")
        by_kp_diff.setdefault((kp_id, difficulty), row)
    selected: list[tuple[dict[str, Any], dict[str, str]]] = []
    for kp_id in PREFERRED_KPS:
        for difficulty in DIFFICULTIES:
            row = by_kp_diff.get((kp_id, difficulty))
            if not row:
                continue
            kp = {
                "kp_id": kp_id,
                "kp_name": str(row.get("knowledge_point") or ""),
                "subject": str(row.get("subject") or ""),
            }
            selected.append((row, kp))
            if len(selected) >= target_count:
                return selected
    if len(selected) < MIN_VALID:
        raise SystemExit(f"历史试点题不足：仅选到 {len(selected)} 道")
    return selected


def pilot_trace_for(
    pilot_question_id: str, traces: list[dict[str, Any]]
) -> dict[str, Any]:
    for trace in traces:
        if str(trace.get("final_question_id")) == pilot_question_id:
            return trace
    return {}


def build_fallback_cache(
    target_count: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    selected = select_pilot_rows(target_count)
    traces_raw = read_jsonl(PILOT_TRACE_PATH)
    cache_rows: list[dict[str, Any]] = []
    trace_rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for index, (row, kp) in enumerate(selected, start=1):
        question_id = f"GEN-408-MVP-{index:03d}"
        cache_rows.append(pilot_to_contract(row, kp, question_id))
        trace = dict(pilot_trace_for(str(row.get("question_id")), traces_raw))
        if not trace:
            failures.append(
                {
                    "stage": "P3_cache_generation",
                    "question_id": question_id,
                    "source_question_id": row.get("question_id"),
                    "error": "pilot trace 缺失",
                }
            )
        trace.update(
            {
                "question_index": index - 1,
                "final_question_id": question_id,
                "source_question_id": row.get("question_id"),
                "cache_source": "pilot_20261213",
                "mvp_kp_id": kp["kp_id"],
                "mvp_kp_name": kp["kp_name"],
                "mvp_difficulty": row.get("difficulty"),
                "workers": 0,
                "attempt": 1,
                "wall_seconds": trace.get("elapsed_seconds") or 0.0,
            }
        )
        trace_rows.append(trace)
    return cache_rows, trace_rows, failures


def build_live_slots(
    kp_lookup: dict[str, dict[str, str]], target_count: int
) -> list[dict[str, Any]]:
    slots: list[dict[str, Any]] = []
    for kp_id in PREFERRED_KPS:
        kp = kp_lookup.get(kp_id) or {"kp_id": kp_id, "kp_name": kp_id, "subject": ""}
        for difficulty in DIFFICULTIES:
            if len(slots) >= target_count:
                return slots
            slots.append(
                {
                    "slot_index": len(slots),
                    "group_index": 0,
                    "scenario": "mvp_cache_generation",
                    "kp": kp,
                    "difficulty": difficulty,
                    "payload": {
                        "knowledge_points": [kp_id],
                        "difficulty": difficulty,
                        "count": target_count,
                    },
                }
            )
    return slots


def raw_to_contract(
    raw: dict[str, Any], kp: dict[str, str], question_id: str
) -> dict[str, Any]:
    stem = str(raw.get("stem_text") or "")
    explanation = str(raw.get("explanation_text") or "")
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
        "difficulty_level": str(raw.get("difficulty_level") or ""),
        "bloom_level": str(raw.get("bloom_level") or ""),
        "source_type": "kg_rag_generated",
        "generation_status": "llm_cached",
        "validation_status": "passed",
        "is_placeholder": False,
        "misconception_tag_id": None,
        "misconception_tag": None,
    }


def make_live_trace(
    slot: dict[str, Any],
    question_id: str,
    prompt: str,
    response: dict[str, Any],
    elapsed: float,
    valid: bool,
    issues: list[str],
    attempt: int = 1,
) -> dict[str, Any]:
    return {
        "question_index": slot["slot_index"],
        "request_id": f"mvp-cache-{slot['slot_index'] + 1:02d}-a{attempt}",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "knowledge_point": slot["kp"]["kp_name"],
        "primary_kp_id": slot["kp"]["kp_id"],
        "difficulty": slot["difficulty"],
        "prompt": {"system": SYSTEM_PROMPT, "user": prompt},
        "prompt_version": "mvp_cache_v1",
        "raw_response": str(response.get("content") or ""),
        "tokens": {
            "input": int(response.get("input_tokens") or 0),
            "output": int(response.get("output_tokens") or 0),
        },
        "elapsed_seconds": round(elapsed, 3),
        "success": bool(valid),
        "validation": {
            "is_valid": bool(valid),
            "validation_status": "valid" if valid else "invalid",
            "fail_reasons": issues,
        },
        "error": None if valid else (str(response.get("msg") or "") or "; ".join(issues)),
        "final_question_id": question_id if valid else None,
        "source_question_id": None,
        "cache_source": "live",
        "mvp_kp_id": slot["kp"]["kp_id"],
        "mvp_kp_name": slot["kp"]["kp_name"],
        "mvp_difficulty": slot["difficulty"],
        "workers": 4,
        "attempt": attempt,
        "wall_seconds": round(elapsed, 3),
    }


def run_live_one(
    slot: dict[str, Any], question_id: str, attempt: int = 1
) -> dict[str, Any]:
    prompt = (
        build_prompt(slot)
        if build_prompt
        else f"生成 1 道知识点为 {slot['kp']['kp_name']}、难度 {slot['difficulty']} 的单选题 JSON。"
    )
    started = time.perf_counter()
    response = llm_client.call(prompt=prompt, system_prompt=SYSTEM_PROMPT, json_mode=True)
    elapsed = time.perf_counter() - started
    response = response if isinstance(response, dict) else {"success": False, "msg": "LLMClient 返回 None"}
    issues: list[str] = []
    record: dict[str, Any] | None = None
    if response.get("success"):
        try:
            raw = json.loads(str(response.get("content") or ""))
        except json.JSONDecodeError as exc:
            issues = [f"JSON解析失败: {exc}"]
        else:
            if validate_raw:
                issues, _ = validate_raw(raw, slot)
            if not issues:
                record = raw_to_contract(raw, slot["kp"], question_id)
                if validate_contract_record:
                    issues = validate_contract_record(record, allow_optional=True)
            else:
                record = raw_to_contract(raw, slot["kp"], question_id)
    else:
        issues = [str(response.get("msg") or "LLM 调用失败")]
    valid = record is not None and not issues
    trace = make_live_trace(slot, question_id, prompt, response, elapsed, valid, issues, attempt)
    return {
        "slot": slot,
        "question_id": question_id,
        "attempt": attempt,
        "record": record,
        "valid": valid,
        "trace": trace,
        "issues": issues,
    }


def run_live(
    kp_lookup: dict[str, dict[str, str]],
    target_count: int,
    workers: int,
    timeout: int,
    max_retry: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    slots = build_live_slots(kp_lookup, target_count)
    llm_client.timeout = timeout
    llm_client.max_retry = max(1, max_retry)
    llm_client._client = None
    llm_client._get_client()
    pending = list(slots)
    best: dict[int, dict[str, Any]] = {}
    traces: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for attempt in range(1, 4):
        if not pending or len(best) >= target_count:
            break
        results: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
            futures = {
                executor.submit(
                    run_live_one,
                    slot,
                    f"GEN-408-MVP-{slot['slot_index'] + 1:03d}",
                    attempt,
                ): slot
                for slot in pending
            }
            for future in as_completed(futures):
                results.append(future.result())
        results.sort(key=lambda item: item["slot"]["slot_index"])
        failed_slots: list[dict[str, Any]] = []
        for item in results:
            traces.append(item["trace"])
            if item["valid"]:
                best.setdefault(item["slot"]["slot_index"], item)
            else:
                failed_slots.append(item["slot"])
                failures.append(
                    {
                        "stage": "P3_cache_generation_live",
                        "question_id": item["question_id"],
                        "primary_kp_id": item["slot"]["kp"]["kp_id"],
                        "knowledge_point": item["slot"]["kp"]["kp_name"],
                        "difficulty": item["slot"]["difficulty"],
                        "attempt": attempt,
                        "error": "; ".join(item["issues"]),
                        "validation": item["trace"].get("validation"),
                        "elapsed_seconds": item["trace"].get("elapsed_seconds"),
                        "raw_response": item["trace"].get("raw_response"),
                    }
                )
        pending = failed_slots
    cache_rows = [best[index]["record"] for index in sorted(best)]
    return cache_rows, traces, failures


def validate_cache(
    cache_rows: list[dict[str, Any]], trace_rows: list[dict[str, Any]]
) -> list[str]:
    issues: list[str] = []
    if not MIN_VALID <= len(cache_rows) <= 20:
        issues.append(f"缓存题量 {len(cache_rows)} 不在 10–20")
    ids = [str(row.get("question_id") or "") for row in cache_rows]
    if len(set(ids)) != len(ids):
        issues.append("缓存题 question_id 不唯一")
    trace_by_id = {str(t.get("final_question_id")): t for t in trace_rows}
    for row in cache_rows:
        qid = str(row.get("question_id") or "")
        if set(row) != CACHE_FIELDS:
            missing = sorted(CACHE_FIELDS - set(row))
            extra = sorted(set(row) - CACHE_FIELDS)
            issues.append(f"{qid} 字段不匹配 missing={missing} extra={extra}")
        if row.get("id") != qid:
            issues.append(f"{qid} id != question_id")
        if row.get("stem_text") != row.get("stem"):
            issues.append(f"{qid} stem_text != stem")
        if row.get("explanation_text") != row.get("analysis"):
            issues.append(f"{qid} explanation_text != analysis")
        if len(row.get("options") or []) != 4:
            issues.append(f"{qid} options 不是 4 项")
        else:
            labels = [str(item.get("label") or "") for item in row["options"] if isinstance(item, dict)]
            if labels != ["A", "B", "C", "D"]:
                issues.append(f"{qid} options label 非 ABCD")
        if row.get("answer") not in {"A", "B", "C", "D"}:
            issues.append(f"{qid} answer 非法")
        if row.get("is_placeholder") is not False:
            issues.append(f"{qid} is_placeholder != false")
        if row.get("validation_status") != "passed":
            issues.append(f"{qid} validation_status != passed")
        if row.get("source_type") not in {"seed", "kg_rag_generated"}:
            issues.append(f"{qid} source_type 非法")
        for field in (
            "stem_text", "explanation_text", "primary_kp_id", "primary_kp_name",
            "difficulty_level", "bloom_level",
        ):
            if not str(row.get(field) or "").strip():
                issues.append(f"{qid} {field} 为空")
        trace = trace_by_id.get(qid)
        if not trace:
            issues.append(f"{qid} 缺少 trace")
            continue
        for field in ("prompt", "raw_response", "tokens", "elapsed_seconds", "validation"):
            if trace.get(field) in (None, "", {}, []):
                issues.append(f"{qid} trace 缺 {field}")
    if len(trace_rows) < len(cache_rows):
        issues.append(f"trace 数 {len(trace_rows)} < 缓存题数 {len(cache_rows)}")
    return issues


def merge_failures(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        key = json.dumps(row, ensure_ascii=False, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        merged.append(row)
    return merged


def main() -> None:
    parser = argparse.ArgumentParser(description="P3 MVP cache generator")
    parser.add_argument("--mode", choices=["auto", "live", "fallback"], default="auto")
    parser.add_argument("--target-count", type=int, default=TARGET_COUNT)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--max-retry", type=int, default=1)
    args = parser.parse_args()

    kp_lookup = build_kp_lookup()
    cache_rows: list[dict[str, Any]] = []
    trace_rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    source = "pilot_20261213"

    if args.mode in {"auto", "live"}:
        try:
            cache_rows, trace_rows, live_failures = run_live(
                kp_lookup,
                args.target_count,
                args.workers,
                args.timeout,
                args.max_retry,
            )
            failures.extend(live_failures)
        except Exception as exc:
            if args.mode == "live":
                raise SystemExit(f"live 生成不可用: {exc}")
            failures.append(
                {
                    "stage": "P3_cache_generation_live",
                    "question_id": None,
                    "error": f"live 生成不可用: {exc}",
                }
            )
        if len(cache_rows) >= MIN_VALID:
            source = "live"
        elif args.mode == "live":
            raise SystemExit(f"live 有效题不足：{len(cache_rows)} < {MIN_VALID}")
        else:
            cache_rows, trace_rows, fallback_failures = build_fallback_cache(
                args.target_count
            )
            failures.extend(fallback_failures)
            failures.append(
                {
                    "stage": "P3_cache_generation",
                    "slot_index": -1,
                    "question_id": None,
                    "knowledge_point": "LIVE_LLM",
                    "primary_kp_id": None,
                    "difficulty": None,
                    "attempt": None,
                    "source": "pilot_20261213",
                    "error": (
                        f"实时 LLM 未产出足够有效题（{len(cache_rows)}），"
                        f"已改用 12/13 已验证试点题生成 {len(cache_rows)} 道缓存题；"
                        "详见 reports/week4_mvp/llm_smoke_test_v1.md"
                    ),
                    "validation": None,
                    "elapsed_seconds": None,
                    "raw_response": None,
                }
            )
            source = "pilot_20261213"
    else:
        cache_rows, trace_rows, fallback_failures = build_fallback_cache(
            args.target_count
        )
        failures.extend(fallback_failures)
        failures.append(
            {
                "stage": "P3_cache_generation",
                "slot_index": -1,
                "question_id": None,
                "knowledge_point": "LIVE_LLM",
                "primary_kp_id": None,
                "difficulty": None,
                "attempt": None,
                "source": "pilot_20261213",
                "error": (
                    f"按 --mode fallback 使用 12/13 已验证试点题生成 {len(cache_rows)} 道缓存题；"
                    "live 端点状态见 reports/week4_mvp/llm_smoke_test_v1.md"
                ),
                "validation": None,
                "elapsed_seconds": None,
                "raw_response": None,
            }
        )

    failures = merge_failures(failures)
    cache_rows.sort(key=lambda row: row["question_id"])
    trace_rows.sort(key=lambda item: int(item.get("question_index") or 0))
    issues = validate_cache(cache_rows, trace_rows)
    if issues:
        raise SystemExit(f"缓存题校验失败: {issues}")

    write_jsonl(CACHE_PATH, cache_rows)
    write_jsonl(TRACE_PATH, trace_rows)
    write_jsonl(FAILURE_PATH, failures)
    write_jsonl(LEGACY_FAILURE_PATH, failures)
    print(
        f"mvp_cache_done count={len(cache_rows)} source={source} "
        f"traces={len(trace_rows)} failures={len(failures)}"
    )


if __name__ == "__main__":
    main()
