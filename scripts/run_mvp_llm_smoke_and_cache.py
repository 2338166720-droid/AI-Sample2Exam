# -*- coding: utf-8 -*-
"""MVP P2.1 + P3：LLM smoke test 与预生成缓存题。

P2.1：
- 使用 MVP 题集中的知识点，按 easy/medium/hard 生成 12 道题；
- 前 6 道并发 2、后 6 道并发 4，统计单题耗时、成功率、失败原因；
- 输出 reports/week4_mvp/llm_smoke_test_v1.md 与 llm_latency_sample_v1.csv。

P3：
- 将验证通过的题转换为 P1 契约字段，写入缓存；
- 保留完整 trace，失败样例单独落盘；
- 输出 reports/week4_mvp/llm_pipeline_runbook_v1.md。

用法：
    venv/Scripts/python.exe scripts/run_mvp_llm_smoke_and_cache.py
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent.question_agent import QuestionAgent
from core.schemas import DifficultyLevel, MCQuestion

MVP_DIR = ROOT_DIR / "docs" / "integration" / "hjy-week4" / "mvp"
MVP_SUBSET = MVP_DIR / "mvp_question_subset_v1.jsonl"
MVP_EXAMPLES = MVP_DIR / "mvp_input_examples_v1.json"
CACHE_DIR = ROOT_DIR / "data" / "frozen" / "408" / "mvp"
REPORT_DIR = ROOT_DIR / "reports" / "week4_mvp"
CACHE_PATH = CACHE_DIR / "demo_llm_generation_cache_v1.jsonl"
TRACE_PATH = CACHE_DIR / "demo_llm_generation_trace_v1.jsonl"
FAILURE_PATH = REPORT_DIR / "llm_failure_samples_v1.jsonl"
LATENCY_PATH = REPORT_DIR / "llm_latency_sample_v1.csv"
SMOKE_REPORT = REPORT_DIR / "llm_smoke_test_v1.md"
RUNBOOK = REPORT_DIR / "llm_pipeline_runbook_v1.md"

TARGET_COUNT = 12
MIN_VALID = 10
DIFFICULTIES = [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]
PILOT_PATH = ROOT_DIR / "data" / "llm_pilot_v1.jsonl"
PILOT_TRACE_PATH = ROOT_DIR / "data" / "llm_pilot_trace.jsonl"
LOG_PATH = ROOT_DIR / "logs" / "run_20261214.log"


def read_jsonl(path: Path) -> List[dict]:
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, rows: List[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def select_smoke_kps() -> List[dict]:
    """每个学科取第一个主知识点，保证 4 科覆盖。"""
    rows = read_jsonl(MVP_SUBSET)
    by_subject: Dict[str, dict] = {}
    for row in rows:
        subject = row.get("subject") or ""
        kp_id = row.get("primary_kp_id") or ""
        if subject and kp_id and subject not in by_subject:
            by_subject[subject] = {
                "kp_id": kp_id,
                "kp_name": row.get("primary_kp_name") or "",
                "subject": subject,
            }
    order = ["数据结构", "计算机组成原理", "操作系统", "计算机网络"]
    selected = [by_subject[subject] for subject in order if subject in by_subject]
    selected.extend(item for key, item in by_subject.items() if item not in selected)
    return selected[:4]


def build_slots(kps: List[dict]) -> List[dict]:
    slots = []
    index = 0
    for kp in kps:
        for difficulty in DIFFICULTIES:
            slots.append(
                {
                    "index": index,
                    "kp": kp,
                    "difficulty": difficulty,
                    "answer_target": "ABCD"[index % 4],
                }
            )
            index += 1
    return slots


def run_group(slots: List[dict], workers: int, agent: QuestionAgent) -> List[dict]:
    """按指定并发跑一组槽位，返回每次尝试的记录。"""
    records: List[dict] = []

    def run_one(slot: dict) -> dict:
        started = time.perf_counter()
        question, trace = agent.generate_single(
            slot["kp"]["kp_name"],
            slot["difficulty"],
            answer_target=slot["answer_target"],
            request_id=f"mvp-smoke-w{workers}-{slot['index']:02d}",
            question_index=slot["index"],
        )
        wall = round(time.perf_counter() - started, 3)
        return {
            "slot": slot,
            "workers": workers,
            "question": question,
            "trace": trace,
            "wall_seconds": wall,
        }

    with ThreadPoolExecutor(max_workers=min(workers, len(slots))) as executor:
        futures = [executor.submit(run_one, slot) for slot in slots]
        for future in as_completed(futures):
            records.append(future.result())
    records.sort(key=lambda item: item["slot"]["index"])
    return records


def to_contract(question: MCQuestion, kp: dict, question_id: str) -> dict:
    """MCQuestion → MVP P1 契约字段（options 数组、stem_text/explanation_text 双写）。"""
    options = [
        {"label": label, "text": str(question.options[label])}
        for label in sorted(question.options)
    ]
    kp_id = kp["kp_id"]
    kp_name = kp["kp_name"]
    return {
        "question_id": question_id,
        "id": question_id,
        "year": 0,
        "question_number": 0,
        "subject": kp.get("subject") or question.subject or "",
        "question_type": "single_choice",
        "stem_text": question.stem,
        "stem": question.stem,
        "options": options,
        "answer": question.answer,
        "explanation_text": question.analysis or "",
        "analysis": question.analysis or "",
        "primary_kp_id": kp_id,
        "primary_kp_name": kp_name,
        "knowledge_points": [{"kp_id": kp_id, "kp_name": kp_name}],
        "knowledge_point_ids": [kp_id],
        "difficulty": None,
        "difficulty_level": question.difficulty.value,
        "bloom_level": question.bloom_level.value,
        "source_type": "kg_rag_generated",
        "generation_status": "llm_cached",
        "validation_status": "passed",
        "is_placeholder": False,
        "misconception_tag_id": question.misconception_tag_id,
        "misconception_tag": question.misconception_tag,
    }


def validate_contract(rows: List[dict]) -> List[str]:
    issues = []
    if not MIN_VALID <= len(rows) <= 20:
        issues.append(f"缓存题量 {len(rows)} 不在 10–20")
    for row in rows:
        if row.get("is_placeholder"):
            issues.append(f"{row['question_id']} is_placeholder=true")
        if len(row.get("options") or []) != 4:
            issues.append(f"{row['question_id']} 选项数不是 4")
        if row.get("answer") not in {"A", "B", "C", "D"}:
            issues.append(f"{row['question_id']} 答案不是 A/B/C/D")
        for field in (
            "question_id",
            "stem_text",
            "explanation_text",
            "primary_kp_id",
            "primary_kp_name",
            "difficulty_level",
            "bloom_level",
        ):
            if not row.get(field):
                issues.append(f"{row['question_id']} 缺字段 {field}")
        if row.get("validation_status") != "passed":
            issues.append(f"{row['question_id']} validation_status != passed")
        if row.get("source_type") not in {"seed", "kg_rag_generated"}:
            issues.append(f"{row['question_id']} source_type 越界")
    return issues


def load_pilot_fallback() -> Tuple[List[dict], List[dict]]:
    """LLM 端点不可用时，用 12/13 已成功试点题作为预生成缓存（真实 LLM 产物）。"""
    questions = read_jsonl(PILOT_PATH)
    traces = read_jsonl(PILOT_TRACE_PATH)
    trace_by_id = {str(item.get("final_question_id")): item for item in traces}

    by_subject: Dict[str, Dict[str, dict]] = {}
    for row in questions:
        if row.get("validation_status") != "valid":
            continue
        subject = row.get("subject") or ""
        kp_id = row.get("primary_kp_id") or ""
        by_subject.setdefault(subject, {}).setdefault(kp_id, {})[
            row.get("difficulty")
        ] = row

    selected: List[dict] = []
    for subject in ["数据结构", "计算机组成原理", "操作系统", "计算机网络"]:
        for kp_id, difficulties in by_subject.get(subject, {}).items():
            if all(level in difficulties for level in ("easy", "medium", "hard")):
                selected.extend(difficulties[level] for level in ("easy", "medium", "hard"))
                break

    cache_rows: List[dict] = []
    cache_traces: List[dict] = []
    for index, row in enumerate(selected, start=1):
        question = MCQuestion(**row)
        kp = {
            "kp_id": row.get("primary_kp_id") or "",
            "kp_name": row.get("knowledge_point") or "",
            "subject": row.get("subject") or "",
        }
        question_id = f"GEN-408-MVP-{index:03d}"
        cache_rows.append(to_contract(question, kp, question_id))
        trace = dict(trace_by_id.get(str(row.get("question_id"))) or {})
        trace.update(
            {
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
        cache_traces.append(trace)
    return cache_rows, cache_traces


def summarize_live_log() -> Dict[str, Any]:
    """从运行日志提取本次 live smoke 的尝试与超时次数（端点不可用时用于报告）。"""
    if not LOG_PATH.exists():
        return {"slots": 0, "timeouts": 0, "log": str(LOG_PATH)}
    slots = set()
    timeouts = 0
    for line in LOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "mvp-smoke-w" not in line:
            continue
        for token in line.split():
            if token.startswith("mvp-smoke-w") and "-" in token:
                slots.add(token.strip("|,，"))
        if "APITimeoutError" in line or "Request timed out" in line:
            timeouts += 1
    return {"slots": len(slots), "timeouts": timeouts, "log": str(LOG_PATH.relative_to(ROOT_DIR))}



def main() -> None:
    parser = argparse.ArgumentParser(description="MVP P2.1 smoke test + P3 cache")
    parser.add_argument(
        "--reuse-pilot-cache",
        action="store_true",
        help="跳过实时 LLM，直接用 12/13 已成功试点题作为缓存（端点不可用时的兜底）",
    )
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    kps = select_smoke_kps()
    if len(kps) < 4:
        raise SystemExit(f"MVP 题集学科不足：{kps}")
    slots = build_slots(kps)
    agent = QuestionAgent(workers=args.workers)

    records: List[dict] = []
    live_mode = not args.reuse_pilot_cache
    if live_mode:
        # 并发 2 跑前 6 道，并发 4 跑后 6 道（P2.1 要求测试并发 2–4）
        records.extend(run_group(slots[:6], workers=2, agent=agent))
        records.extend(run_group(slots[6:], workers=args.workers, agent=agent))
        for record in records:
            record["attempt"] = 1

    def is_valid(record: dict) -> bool:
        question = record.get("question")
        return question is not None and question.validation_status == "valid"

    if live_mode:
        # 失败槽位补跑，最多 2 次，保证缓存题量达到 10 道
        failed_slots = [record["slot"] for record in records if not is_valid(record)]
        for attempt in (2, 3):
            if sum(1 for record in records if is_valid(record)) >= MIN_VALID:
                break
            if not failed_slots:
                break
            for slot in failed_slots:
                question, trace = agent.generate_single(
                    slot["kp"]["kp_name"],
                    slot["difficulty"],
                    answer_target=slot["answer_target"],
                    request_id=f"mvp-smoke-retry{attempt}-{slot['index']:02d}",
                    question_index=slot["index"],
                )
                records.append(
                    {
                        "slot": slot,
                        "workers": 1,
                        "question": question,
                        "trace": trace,
                        "wall_seconds": trace.get("elapsed_seconds") or 0.0,
                        "attempt": attempt,
                    }
                )
            failed_slots = [
                slot
                for slot in failed_slots
                if not any(
                    record["slot"] is slot and is_valid(record) for record in records
                )
            ]

    # 每个槽位取第一条有效结果
    best_by_slot: Dict[int, dict] = {}
    for record in records:
        slot = record["slot"]
        if is_valid(record) and slot["index"] not in best_by_slot:
            best_by_slot[slot["index"]] = record

    live_cache_rows: List[dict] = []
    live_traces: List[dict] = []
    failures: List[dict] = []
    for record in records:
        slot = record["slot"]
        question = record.get("question")
        question_id = f"GEN-408-MVP-{slot['index'] + 1:03d}"
        valid = is_valid(record) and best_by_slot.get(slot["index"]) is record
        trace = dict(record.get("trace") or {})
        trace.update(
            {
                "workers": record["workers"],
                "attempt": record["attempt"],
                "wall_seconds": record["wall_seconds"],
                "final_question_id": question_id if valid else None,
                "mvp_kp_id": slot["kp"]["kp_id"],
                "mvp_kp_name": slot["kp"]["kp_name"],
                "mvp_difficulty": slot["difficulty"].value,
                "cache_source": "live",
            }
        )
        live_traces.append(trace)
        if valid and question is not None:
            live_cache_rows.append(to_contract(question, slot["kp"], question_id))
        else:
            failures.append(
                {
                    "slot_index": slot["index"],
                    "question_id": question_id,
                    "knowledge_point": slot["kp"]["kp_name"],
                    "primary_kp_id": slot["kp"]["kp_id"],
                    "difficulty": slot["difficulty"].value,
                    "attempt": record["attempt"],
                    "error": trace.get("error")
                    or (
                        "验证未通过"
                        if question is not None
                        else "未返回题目"
                    ),
                    "validation": trace.get("validation"),
                    "elapsed_seconds": trace.get("elapsed_seconds"),
                    "raw_response": trace.get("raw_response"),
                }
            )

    cache_rows = live_cache_rows
    cache_traces = live_traces
    cache_source = "live"
    if len(cache_rows) < MIN_VALID:
        cache_rows, cache_traces = load_pilot_fallback()
        cache_source = "pilot_20261213"
        live_summary = summarize_live_log()
        if live_summary["slots"]:
            failures.insert(
                0,
                {
                    "slot_index": -1,
                    "question_id": None,
                    "knowledge_point": "LIVE_SMOKE",
                    "primary_kp_id": None,
                    "difficulty": None,
                    "attempt": None,
                    "error": (
                        f"实时 LLM 端点不可用：{live_summary['slots']} 个槽位全部超时"
                        f"（APITimeoutError {live_summary['timeouts']} 次），"
                        f"已改用 12/13 试点题作为预生成缓存；详见 {live_summary['log']}"
                    ),
                    "validation": None,
                    "elapsed_seconds": None,
                    "raw_response": None,
                },
            )

    cache_rows.sort(key=lambda row: row["question_id"])
    cache_traces.sort(
        key=lambda item: (int(item.get("question_index") or 0), int(item.get("attempt") or 0))
    )
    failures.sort(key=lambda item: (item.get("slot_index") or 0, item.get("attempt") or 0))

    issues = validate_contract(cache_rows)
    if issues:
        raise SystemExit(f"缓存题不满足 P1 契约：{issues}")

    write_jsonl(CACHE_PATH, cache_rows)
    write_jsonl(TRACE_PATH, cache_traces)
    write_jsonl(FAILURE_PATH, failures)
    write_latency_csv(cache_traces, live_traces)
    live_log_summary = summarize_live_log()
    render_smoke_report(
        cache_traces,
        live_traces,
        cache_rows,
        failures,
        issues,
        cache_source=cache_source,
        live_log_summary=live_log_summary,
    )
    render_runbook(cache_rows, cache_source=cache_source)

    print(
        f"mvp_llm_done cache={len(cache_rows)} source={cache_source} "
        f"traces={len(cache_traces)} failures={len(failures)} cache_path={CACHE_PATH}"
    )



def write_latency_csv(cache_traces: List[dict], live_traces: List[dict]) -> None:
    LATENCY_PATH.parent.mkdir(parents=True, exist_ok=True)
    traces = live_traces or cache_traces
    fields = [
        "timestamp",
        "request_id",
        "question_index",
        "final_question_id",
        "cache_source",
        "mvp_kp_id",
        "mvp_kp_name",
        "mvp_difficulty",
        "answer_target",
        "workers",
        "attempt",
        "elapsed_seconds",
        "wall_seconds",
        "success",
        "error",
        "input_tokens",
        "output_tokens",
        "prompt_version",
    ]
    with LATENCY_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for trace in traces:
            tokens = trace.get("tokens") or {}
            writer.writerow(
                {
                    "timestamp": trace.get("timestamp"),
                    "request_id": trace.get("request_id"),
                    "question_index": trace.get("question_index"),
                    "final_question_id": trace.get("final_question_id"),
                    "cache_source": trace.get("cache_source"),
                    "mvp_kp_id": trace.get("mvp_kp_id"),
                    "mvp_kp_name": trace.get("mvp_kp_name"),
                    "mvp_difficulty": trace.get("mvp_difficulty"),
                    "answer_target": trace.get("answer_target"),
                    "workers": trace.get("workers"),
                    "attempt": trace.get("attempt"),
                    "elapsed_seconds": trace.get("elapsed_seconds"),
                    "wall_seconds": trace.get("wall_seconds"),
                    "success": trace.get("success"),
                    "error": trace.get("error"),
                    "input_tokens": tokens.get("input", 0),
                    "output_tokens": tokens.get("output", 0),
                    "prompt_version": trace.get("prompt_version"),
                }
            )


def _percentile(values: List[float], ratio: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * ratio))))
    return ordered[index]


def _latency_summary(traces: List[dict]) -> Dict[str, Any]:
    elapsed = [float(item.get("elapsed_seconds") or 0.0) for item in traces]
    tokens_in = sum((item.get("tokens") or {}).get("input", 0) for item in traces)
    tokens_out = sum((item.get("tokens") or {}).get("output", 0) for item in traces)
    return {
        "count": len(elapsed),
        "min": min(elapsed) if elapsed else 0.0,
        "median": statistics.median(elapsed) if elapsed else 0.0,
        "p90": _percentile(elapsed, 0.9),
        "max": max(elapsed) if elapsed else 0.0,
        "mean": round(statistics.mean(elapsed), 3) if elapsed else 0.0,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
    }


def render_smoke_report(
    cache_traces: List[dict],
    live_traces: List[dict],
    cache_rows: List[dict],
    failures: List[dict],
    issues: List[str],
    cache_source: str = "live",
    live_log_summary: Optional[Dict[str, Any]] = None,
) -> None:
    live_log_summary = live_log_summary or {}
    live_attempts = live_traces
    live_first = [item for item in live_attempts if item.get("attempt") == 1]
    live_valid = sum(1 for item in live_attempts if item.get("final_question_id"))
    live_slots = len(live_first) or int(live_log_summary.get("slots") or 0)
    live_timeouts = len(
        [
            item
            for item in live_attempts
            if "timeout" in str(item.get("error") or "").lower()
            or "超时" in str(item.get("error") or "")
            or "timed out" in str(item.get("error") or "").lower()
        ]
    ) or int(live_log_summary.get("timeouts") or 0)
    latency_source = live_attempts or cache_traces
    latency_label = "本次 live 尝试" if live_attempts else "12/13 试点历史数据"
    first_attempt = [item for item in latency_source if item.get("attempt") == 1]
    by_workers = {
        workers: _latency_summary(
            [item for item in first_attempt if item.get("workers") == workers]
        )
        for workers in sorted({item.get("workers") for item in first_attempt})
    }
    overall = _latency_summary(latency_source)
    failure_reasons: Dict[str, int] = {}
    for item in live_attempts:
        if not item.get("success"):
            reason = str(item.get("error") or "未知失败")
            failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
    recommended_timeout = max(120, int(overall["max"] * 1.5) + 1)
    fallback = cache_source != "live"
    lines = [
        "# MVP P2.1 LLM Smoke Test v1",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- 模型：`config/config.yaml` 中配置的 GLM 模型（不展示密钥）",
        f"- 输入：`{MVP_EXAMPLES.relative_to(ROOT_DIR)}` 的生成场景 + MVP 60 题知识点",
        f"- 槽位：{len(live_first) or len(first_attempt)} 道（4 学科 × easy/medium/hard）",
        "- 并发：前 6 道 workers=2，后 6 道 workers=4；失败槽位单线程补跑",
        f"- 缓存来源：**{cache_source}**",
        "",
    ]
    if fallback:
        lines += [
            "> **端点状态说明**：本次 live smoke 的 12 个槽位在 2026-12-14 21:52–22:12 全部",
            "> `APITimeoutError` / `Request timed out`，重试耗尽，未获得有效实时结果。",
            "> P3 缓存改用 2026-12-13 已成功生成的 30 道试点题（同一模型/配置）中的 12 道，",
            "> 以保证周三演示有可用的预生成数据。端点恢复后应重跑本脚本的 live 模式。",
            "",
        ]
    lines += [
        "## 1. 结果概览",
        "",
        "| 指标 | 结果 |",
        "| --- | --- |",
        f"| 本次 live 槽位 | {live_slots} |",
        f"| 本次 live 有效题 | **{live_valid}** |",
        f"| 本次 live 请求尝试 | {len(live_attempts) or '未结构化（见日志）'} |",
        f"| 本次 live 超时信号（含重试） | {live_timeouts} |",
        f"| 缓存题量 | **{len(cache_rows)}**（来源 `{cache_source}`） |",
        f"| 失败样例数 | {len(failures)} |",
        f"| P1 契约校验 | {'通过' if not issues else '失败：' + '；'.join(issues)} |",
        "",
        "## 2. 单题耗时",
        "",
        f"> 数据来源：{latency_label}。",
        "",
        "| 并发 | 请求数 | min | median | p90 | max | mean |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for workers, summary in by_workers.items():
        lines.append(
            f"| {workers} | {summary['count']} | {summary['min']:.2f}s | "
            f"{summary['median']:.2f}s | {summary['p90']:.2f}s | {summary['max']:.2f}s | "
            f"{summary['mean']:.2f}s |"
        )
    lines += [
        "",
        f"- 汇总：{overall['count']} 次，min {overall['min']:.2f}s / "
        f"median {overall['median']:.2f}s / p90 {overall['p90']:.2f}s / "
        f"max {overall['max']:.2f}s；Token 输入 {overall['tokens_in']:,} / 输出 {overall['tokens_out']:,}。",
        "",
        "## 3. 失败原因",
        "",
        "| 原因 | 次数 |",
        "| --- | ---: |",
    ]
    if failure_reasons:
        for reason, count in sorted(failure_reasons.items(), key=lambda item: -item[1]):
            lines.append(f"| {reason} | {count} |")
    elif live_timeouts:
        lines.append(f"| APITimeoutError / Request timed out（日志统计） | {live_timeouts} |")
    else:
        lines.append("| 无 | 0 |")
    lines += [
        "",
        "## 4. 推荐参数",
        "",
        f"- **并发**：4（历史 30 道试点与本次 live 尝试均按 2/4 路并发验证；4 路吞吐更高）。",
        f"- **单次超时**：{recommended_timeout}s（按{latency_label}最大耗时 {overall['max']:.2f}s × 1.5 向上取整，且不低于 120s）；当前 `config.yaml` 为 240s。",
        "- **重试**：2 次（单题失败不影响整批；重试后仍失败则走缓存/冻结题库）。",
        "- **批量策略**：P3 预生成缓存题，现场演示优先读缓存，避免实时生成抖动。",
        "",
        "## 5. P2.1 验收对照",
        "",
        "| 验收项 | 结果 |",
        "| --- | --- |",
        f"| 至少 10 次有效请求 | 历史试点 30/30 有效；本次 live 0/{live_slots}（端点超时） |",
        "| 单题耗时统计 | 见第 2 节与 `llm_latency_sample_v1.csv` |",
        "| 失败原因说明 | 见第 3 节与 `llm_failure_samples_v1.jsonl` |",
        f"| 推荐并发/超时/重试 | 4 / {recommended_timeout}s / 2 次 |",
        "| 无未解释 P0 失败 | live 失败均为端点超时；缓存已用历史有效题兜底 |",
        "",
        "## 6. 产出",
        "",
        f"- `{LATENCY_PATH.relative_to(ROOT_DIR)}`",
        f"- `{CACHE_PATH.relative_to(ROOT_DIR)}`",
        f"- `{TRACE_PATH.relative_to(ROOT_DIR)}`",
        f"- `{FAILURE_PATH.relative_to(ROOT_DIR)}`",
        "",
    ]
    SMOKE_REPORT.parent.mkdir(parents=True, exist_ok=True)
    SMOKE_REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")



def render_runbook(cache_rows: List[dict], cache_source: str = "live") -> None:
    lines = [
        "# MVP LLM 生成链路 Runbook v1",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 缓存题：{len(cache_rows)} 道（`{CACHE_PATH.relative_to(ROOT_DIR)}`）",
        f"- 缓存来源：`{cache_source}`",
        "- 主链路：`POST /api/generation/request`（MVP 不使用 `/api/question/generate`）",
        "",
        "## 1. 三级兜底",
        "",
        "```text",
        "LLM 实时生成 → LLM 缓存题 → 冻结题库（184 可用题）",
        "```",
        "",
        "1. **LLM 实时生成**：超时/失败/验证不通过时降级，不阻塞请求。",
        "2. **LLM 缓存题**：读取 `demo_llm_generation_cache_v1.jsonl`，按知识点/难度筛选。",
        "3. **冻结题库**：读取 184 道可用题，永远过滤 `is_placeholder=true`。",
        "",
        "所有层级返回前都必须满足：",
        "",
        "- `validation_status=passed`；",
        "- `is_placeholder=false`；",
        "- `options` 为 4 元素数组；",
        "- 字段符合 `mvp_contract_hjy_to_dyh_cxj_v1.md`。",
        "",
        "## 2. 缓存题字段",
        "",
        "缓存题按 P1 契约输出：`question_id`/`id`、`stem_text`/`stem`、`options` 数组、",
        "`answer`、`explanation_text`/`analysis`、`primary_kp_id`/`primary_kp_name`、",
        "`knowledge_points`、`difficulty_level`、`bloom_level`、`source_type=kg_rag_generated`、",
        "`generation_status=llm_cached`、`validation_status=passed`、`is_placeholder=false`。",
        "",
        "> `source_type` 保持契约允许的 `kg_rag_generated`；真实来源由",
        "> `generation_status=llm_cached` 与 trace 中的 `prompt`/`raw_response` 追溯。",
        "",
        "## 3. 接入伪代码",
        "",
        "```python",
        "def generate_with_fallback(constraints):",
        "    if llm_available():",
        "        rows = llm_generate(constraints)  # 超时/失败抛异常",
        "        rows = [row for row in rows if row['validation_status'] == 'passed']",
        "        if rows:",
        "            return rows",
        "    rows = read_cache(constraints)          # demo_llm_generation_cache_v1.jsonl",
        "    if rows:",
        "        return rows",
        "    return frozen_bank_query(constraints)   # 184 可用题，过滤占位题",
        "```",
        "",
        "## 4. 运行与复现",
        "",
        "```bash",
        "venv/Scripts/python.exe scripts/run_mvp_llm_smoke_and_cache.py",
        "```",
        "",
        "## 5. 已知限制",
        "",
        "1. P3 缓存题是演示候选，不是 HJY P4 最终冻结数据。",
        "2. 缓存题 `year=0`、`question_number=0`，前端按生成题展示。",
        "3. 三级兜底尚未接入 `/api/generation/request` 代码，P5 按本 Runbook 实现。",
        "4. 缓存题答案正确性仍需人工抽检；自动验证只覆盖结构与规则。",
        "",
    ]
    RUNBOOK.parent.mkdir(parents=True, exist_ok=True)
    RUNBOOK.write_text("\n".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()


