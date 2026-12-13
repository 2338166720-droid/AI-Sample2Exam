"""第四周步骤 F：批量生成 116 道占位回退题 + 全量校验。

产出：
    data/placeholders_v1.jsonl              —— 116 道标准 MCQuestion（is_placeholder=True）
    data/placeholder_gen_trace.jsonl        —— 每题 Prompt / 原始返回 / Token / 耗时 / 标签绑定 / 校验
    reports/placeholder_validation_report.md —— 指标 + 答案分布 + 批内查重 + 标签绑定 + 校准摘要
    data/placeholder_fail_samples.jsonl     —— 验证失败与未解决问题样例

流程：
1. 以 v3.3 基线中的 116 道回退题为模板，按原知识点、难度、误解标签逐题调用真实 LLM；
2. 答案位置均衡：按索引 A/B/C/D 轮转，生成后统计偏差，超限题目定向重生成；
3. 批内语义查重：与 184 道可用题池 + 本批已接受题目做字符二元组相似度校验，
   ≥0.8 自动重生成，仍重复则使用离线确定性模板兜底；
4. 全链路 QualityPipeline（验证 + IRT 校准）后，由 ExperimentMetrics 自动生成报告。
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent.question_agent import QuestionAgent
from core.api_models import GenerateQuestionRequest
from core.metrics import ExperimentMetrics
from core.quality_pipeline import QualityPipeline
from core.schemas import (
    DifficultyLevel,
    DifficultyParams,
    MCQuestion,
    QuestionType,
    ValidationReport,
)
from core.validator import QuestionValidator
from utils.logger import logger, new_request_id

BANK_PATH = ROOT_DIR / "data" / "frozen" / "408" / "question_bank_v3" / "408_question_bank_v3.jsonl"
TAG_PATH = ROOT_DIR / "data" / "frozen" / "408" / "misconception_tags" / "misconception_tags_v2.jsonl"
DEDUP_THRESHOLD = QuestionValidator.SEMANTIC_DUP_THRESHOLD
LABELS = "ABCD"
TARGET_COUNT = 116
FINAL_ID_PREFIX = "GEN-408-PH-"
PROMPT_HARDENED_MARK = "四个选项内容必须互不相同"


def final_question_id(question_id: str) -> str:
    """占位题统一使用 GEN-408-PH- 前缀，避免与 LLM 试点题混淆。"""
    if question_id.startswith("GEN-408-PILOT-"):
        return FINAL_ID_PREFIX + question_id[len("GEN-408-PILOT-"):]
    if question_id.startswith("GEN-408-PH") and not question_id.startswith(FINAL_ID_PREFIX):
        return FINAL_ID_PREFIX + question_id[len("GEN-408-PH"):]
    return question_id


def prompt_version_of(trace: dict) -> str:
    system = str((trace.get("prompt") or {}).get("system") or "")
    if not system:
        return "offline"
    if "唯一最长" in system:
        return "v1.3"
    if "长度应尽量接近" in system:
        return "v1.2"
    return "v1.1" if PROMPT_HARDENED_MARK in system else "v1"


def load_jsonl(path: Path) -> List[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]


class _DryRunLLM:
    """--dry-run 专用：不访问网络，返回结构合规的占位题，用于验证脚本链路。"""

    _PAYLOAD = json.dumps(
        {
            "stem": "设 n≥2，下列程序段的执行次数增长量级是（ ）。",
            "options": [
                {"label": "A", "text": "O(log n)"},
                {"label": "B", "text": "O(n)"},
                {"label": "C", "text": "O(n log n)"},
                {"label": "D", "text": "O(n²)"},
            ],
            "answer": "A",
            "analysis": "A 项正确：循环变量倍增；B 项错误：漏掉对数因子；C 项错误：多算一层；D 项错误：误判为平方级。",
            "difficulty": 3,
            "misconception_tag_id": "MIS-DS-001",
            "misconception_tag": "时间复杂度分析复杂度误判",
        },
        ensure_ascii=False,
    )

    def call(self, prompt, system_prompt="", model=None, temperature=None, json_mode=False):
        return {
            "success": True,
            "content": self._PAYLOAD,
            "input_tokens": 10,
            "output_tokens": 20,
            "msg": "ok",
        }


def load_regen_module():
    """复用离线兜底模板（scripts/regenerate_fallback_questions.py）。"""
    path = ROOT_DIR / "scripts" / "regenerate_fallback_questions.py"
    spec = importlib.util.spec_from_file_location("regen_fallback", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tri_grams(question_or_stem) -> Tuple[set, int]:
    stem = (
        question_or_stem.stem
        if isinstance(question_or_stem, MCQuestion)
        else str(question_or_stem)
    )
    grams = QuestionValidator._char_bigrams(stem)
    return grams, max(len(grams), 1)


def dice(a: Tuple[set, int], b: Tuple[set, int]) -> float:
    inter = len(a[0] & b[0])
    if not inter:
        return 0.0
    return 2 * inter / (a[1] + b[1])


def difficulty_enum(record: dict) -> DifficultyLevel:
    raw = str(record.get("difficulty_level") or "").lower()
    if raw in {"easy", "medium", "hard"}:
        return DifficultyLevel(raw)
    value = record.get("difficulty")
    if isinstance(value, int):
        if value <= 2:
            return DifficultyLevel.EASY
        if value >= 4:
            return DifficultyLevel.HARD
    return DifficultyLevel.MEDIUM


def kp_name(record: dict) -> str:
    return str(
        record.get("primary_kp_name") or record.get("knowledge_point") or ""
    )


def tag_binding(record: dict, tag_by_id: Dict[str, dict]) -> Dict[str, Any]:
    tag_id = str(record.get("misconception_tag_id") or "")
    tag = tag_by_id.get(tag_id, {})
    return {
        "tag_id": tag_id,
        "tag_name": str(record.get("misconception_tag") or tag.get("tag_name") or ""),
        "lib_status": tag.get("status", "missing"),
        "wrong_pattern": tag.get("wrong_pattern", ""),
        "bound": bool(tag_id and tag),
    }


# ---------- 生成 ----------
def run_group(
    agent: QuestionAgent,
    items: List[Tuple[int, dict]],
    results: Dict[int, Dict[str, Any]],
) -> None:
    """按难度分组调用 QuestionAgent，并把题目/轨迹映射回源题索引。

    GenerateQuestionRequest.count 上限为 20，因此每 20 道切一批；20 可被 4 整除，
    A/B/C/D 轮转在每批内部仍保持均衡。
    """
    difficulty = difficulty_enum(items[0][1])
    for batch_start in range(0, len(items), 20):
        chunk = items[batch_start : batch_start + 20]
        request = GenerateQuestionRequest(
            knowledge_points=[kp_name(record) for _, record in chunk],
            question_type=QuestionType.SINGLE_CHOICE,
            difficulty=difficulty,
            count=len(chunk),
        )
        response = agent.run(
            request,
            request_id=f"placeholder-{difficulty.value}-{batch_start // 20}",
            timeout=1800,
        )
        if not response.success:
            logger.warning(f"[placeholder] 难度 {difficulty.value} 批次失败：{response.msg}")
            continue

        traces = sorted(agent.last_traces, key=lambda t: t.get("question_index", 0))
        successful = [trace for trace in traces if trace.get("success")]
        for trace, question in zip(successful, response.data or []):
            group_index = int(trace.get("question_index", 0))
            if 0 <= group_index < len(chunk):
                source_index, source = chunk[group_index]
                results[source_index] = {
                    "question": question,
                    "trace": trace,
                    "source": source,
                    "mode": "llm_generated",
                }


def retry_missing(
    agent: QuestionAgent,
    fallback: List[dict],
    results: Dict[int, Dict[str, Any]],
) -> None:
    """单题补生成（并发）：LLM 两次失败后使用离线确定性模板兜底。"""
    missing = [index for index in range(len(fallback)) if index not in results]
    if not missing:
        return
    logger.info(f"[placeholder] 补生成缺失题目 {len(missing)} 道（并发 {agent.workers}）")

    def _retry(index: int):
        source = fallback[index]
        target = LABELS[index % 4]
        for attempt in range(2):
            question, trace = agent.generate_single(
                kp_name(source),
                difficulty_enum(source),
                answer_target=target,
                request_id=f"placeholder-retry-{index}-{attempt}",
            )
            if question is not None:
                return index, {
                    "question": question,
                    "trace": trace,
                    "source": source,
                    "mode": "llm_retry",
                }
        return index, None

    from concurrent.futures import ThreadPoolExecutor, as_completed

    with ThreadPoolExecutor(max_workers=agent.workers) as executor:
        futures = [executor.submit(_retry, index) for index in missing]
        done = 0
        for future in as_completed(futures):
            done += 1
            try:
                index, row = future.result()
            except Exception as exc:
                logger.warning(f"[placeholder] 补生成异常：{exc}")
                continue
            if row is not None:
                results[index] = row
            else:
                results[index] = _offline_result(
                    index, fallback[index], [item["question"] for item in results.values()]
                )
            if done % 5 == 0:
                logger.info(f"[placeholder] 补生成进度 {done}/{len(missing)}")


def _offline_result(
    index: int, source: dict, accepted: List[MCQuestion]
) -> Dict[str, Any]:
    regen = load_regen_module()
    existing = [(*tri_grams(q), q.question_id or "") for q in accepted]
    pool = existing
    score, stem = regen.choose_stem(kp_name(source), existing, pool, DEDUP_THRESHOLD)
    record = regen.build_candidate(
        source, stem, score, index, "offline_deterministic_v2", template="greedy_template"
    )
    question = regen._source_question(record)
    question.question_type = QuestionType.SINGLE_CHOICE
    question.is_placeholder = True
    question.placeholder_reason = "llm_unavailable_offline_candidate"
    trace = {
        "question_index": index,
        "request_id": new_request_id("placeholder-offline"),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "knowledge_point": kp_name(source),
        "primary_kp_id": source.get("primary_kp_id"),
        "difficulty": difficulty_enum(source).value,
        "answer_target": LABELS[index % 4],
        "prompt": None,
        "raw_response": "",
        "tokens": {"input": 0, "output": 0},
        "elapsed_seconds": 0.0,
        "success": True,
        "error": None,
        "validation": None,
        "generation_mode": "offline_fallback",
    }
    return {
        "question": question,
        "trace": trace,
        "source": source,
        "mode": "offline_fallback",
    }


def repair_quality_issues(
    agent: QuestionAgent,
    fallback: List[dict],
    usable_pool: List[MCQuestion],
    results: Dict[int, Dict[str, Any]],
    tag_by_id: Dict[str, dict],
    extra_ids: Optional[set] = None,
    only_extra: bool = False,
) -> None:
    """修复离线模板题 / 未绑定误解标签的题：定向 LLM 重生成（不改答案位置）。

    ``extra_ids`` 可额外指定需要重生成的源题号（如校验失败题），
    重生成结果若未通过 ``ValidateAgent`` 则放弃，保留原题。
    ``only_extra=True`` 时只处理 ``extra_ids``，跳过离线/无标签题。
    """
    extra_ids = {str(item) for item in (extra_ids or set())}
    targets = [
        index
        for index in sorted(results)
        if (
            str(fallback[index].get("question_id") or "") in extra_ids
            if only_extra
            else (
                results[index]["mode"] == "offline_fallback"
                or results[index]["question"].misconception_tag_id not in tag_by_id
                or str(fallback[index].get("question_id") or "") in extra_ids
            )
        )
    ]
    if not targets:
        return
    logger.info(f"[placeholder] 修复离线/无标签题目 {len(targets)} 道")

    from concurrent.futures import ThreadPoolExecutor, as_completed

    def _repair(index: int):
        source = fallback[index]
        current = results[index]["question"]
        rejections: List[str] = []
        for attempt in range(3):
            replacement, trace = agent.generate_single(
                kp_name(source),
                difficulty_enum(source),
                answer_target=current.answer,
                request_id=f"placeholder-repair-{index}-{attempt}",
            )
            if replacement is None:
                rejections.append(f"#{attempt} LLM 未返回可解析题目")
                continue
            if replacement.validation_status == "invalid":
                rejections.append(f"#{attempt} 验证未通过")
                continue
            if replacement.misconception_tag_id not in tag_by_id:
                rejections.append(f"#{attempt} 误解标签未绑定")
                continue
            repl_grams = tri_grams(replacement)
            best = max(
                [dice(repl_grams, tri_grams(q)) for q in usable_pool]
                + [
                    dice(repl_grams, tri_grams(results[other]["question"]))
                    for other in results
                    if other != index
                ]
                + [0.0]
            )
            if best >= DEDUP_THRESHOLD:
                rejections.append(f"#{attempt} 查重 {best:.3f} ≥ {DEDUP_THRESHOLD}")
                continue
            trace["repaired_from"] = results[index]["mode"]
            trace["dedup"] = {
                "max_similarity": round(best, 3),
                "threshold": DEDUP_THRESHOLD,
                "regenerated": True,
            }
            return index, {
                "question": replacement,
                "trace": trace,
                "source": source,
                "mode": "llm_repair",
            }
        logger.info(
            f"[placeholder] 第 {index} 题修复未替换（保留原题）：" + "；".join(rejections)
        )
        return index, None

    with ThreadPoolExecutor(max_workers=agent.workers) as executor:
        futures = [executor.submit(_repair, index) for index in targets]
        for future in as_completed(futures):
            try:
                index, row = future.result()
            except Exception as exc:
                logger.warning(f"[placeholder] 修复异常：{exc}")
                continue
            if row is not None:
                results[index] = row


def load_existing_results(
    output_path: Path,
    trace_path: Path,
    fallback: List[dict],
) -> Dict[int, Dict[str, Any]]:
    """--repair 模式：从已有交付文件恢复 results。"""
    questions = {
        row["question_id"]: row
        for row in load_jsonl(output_path)
        if row.get("question_id")
    }
    index_by_source = {
        str(record.get("question_id")): index
        for index, record in enumerate(fallback)
    }
    results: Dict[int, Dict[str, Any]] = {}
    for trace in load_jsonl(trace_path):
        source_id = str(trace.get("source_question_id") or "")
        index = index_by_source.get(source_id)
        question_payload = questions.get(str(trace.get("final_question_id") or ""))
        if index is None or question_payload is None:
            continue
        results[index] = {
            "question": MCQuestion(**question_payload),
            "trace": trace,
            "source": fallback[index],
            "mode": trace.get("generation_mode") or "llm_generated",
        }
    logger.info(f"[placeholder] 从已有文件恢复 {len(results)} / {len(fallback)} 道")
    return results


def dedup_and_balance(
    agent: QuestionAgent,
    fallback: List[dict],
    usable_pool: List[MCQuestion],
    results: Dict[int, Dict[str, Any]],
) -> None:
    """批内 + 可用池查重，并做答案位置均衡（定向重生成）。"""
    accepted: List[int] = []
    order = sorted(results)
    for index in order:
        row = results[index]
        question: MCQuestion = row["question"]
        source = row["source"]
        grams = tri_grams(question)
        best = 0.0
        for pool_q in usable_pool:
            best = max(best, dice(grams, tri_grams(pool_q)))
        for prior in accepted:
            best = max(best, dice(grams, tri_grams(results[prior]["question"])))
        regenerated = False
        if best >= DEDUP_THRESHOLD:
            for attempt in range(2):
                replacement, trace = agent.generate_single(
                    kp_name(source),
                    difficulty_enum(source),
                    answer_target=question.answer,
                    request_id=f"placeholder-dedup-{index}-{attempt}",
                )
                if replacement is None:
                    continue
                if replacement.validation_status == "invalid":
                    continue
                repl_grams = tri_grams(replacement)
                repl_best = max(
                    [dice(repl_grams, tri_grams(q)) for q in usable_pool]
                    + [dice(repl_grams, tri_grams(results[p]["question"])) for p in accepted]
                    + [0.0]
                )
                if repl_best < DEDUP_THRESHOLD:
                    row.update(
                        question=replacement,
                        trace=trace,
                        mode="llm_dedup_retry",
                    )
                    best = repl_best
                    regenerated = True
                    break
            if not regenerated:
                offline = _offline_result(
                    index, source, [results[p]["question"] for p in accepted]
                )
                row.update(offline)
                best = min(
                    [dice(tri_grams(row["question"]), tri_grams(q)) for q in usable_pool]
                    + [dice(tri_grams(row["question"]), tri_grams(results[p]["question"])) for p in accepted]
                    + [0.0]
                )
                regenerated = True
        row["trace"]["dedup"] = {
            "max_similarity": round(best, 3),
            "threshold": DEDUP_THRESHOLD,
            "regenerated": regenerated,
        }
        accepted.append(index)

    # 答案位置均衡：116 / 4 = 29，允许 ±5% 偏差；超限题目定向重生成
    quota = TARGET_COUNT // 4
    for round_index in range(3):
        counts = Counter(results[index]["question"].answer for index in results)
        over = {label: counts.get(label, 0) - quota for label in LABELS if counts.get(label, 0) > quota}
        under = [label for label in LABELS if counts.get(label, 0) < quota]
        if not over or not under:
            break
        logger.info(
            f"[placeholder] 答案均衡第 {round_index + 1} 轮：超出={over}，不足={under}"
        )
        for over_label, excess in list(over.items()):
            candidates = [
                index
                for index in sorted(results)
                if results[index]["question"].answer == over_label
            ][:excess]
            for index in candidates:
                target = under[0]
                row = results[index]
                source = row["source"]
                replacement, trace = agent.generate_single(
                    kp_name(source),
                    difficulty_enum(source),
                    answer_target=target,
                    request_id=f"placeholder-balance-{index}",
                )
                if replacement is None:
                    continue
                if replacement.validation_status == "invalid":
                    continue
                # 替换前查重（本批 + 184 可用池），避免均衡过程引入重复题
                repl_grams = tri_grams(replacement)
                repl_best = max(
                    [dice(repl_grams, tri_grams(q)) for q in usable_pool]
                    + [
                        dice(repl_grams, tri_grams(results[other]["question"]))
                        for other in results
                        if other != index
                    ]
                    + [0.0]
                )
                if repl_best >= DEDUP_THRESHOLD:
                    continue
                row.update(
                    question=replacement,
                    trace=trace,
                    mode="llm_balance_retry",
                )
                row["trace"]["dedup"] = {
                    "max_similarity": round(repl_best, 3),
                    "threshold": DEDUP_THRESHOLD,
                    "regenerated": True,
                }
                counts = Counter(
                    results[i]["question"].answer for i in results
                )
                if counts[target] >= quota:
                    remaining = [label for label in LABELS if counts[label] < quota]
                    if not remaining:
                        break
                    target = remaining[0]
                under = [label for label in LABELS if counts[label] < quota]


# ---------- 全链路验证 + 校准 ----------
def option_length_ratio(question: MCQuestion) -> float:
    """正确选项长度 / 干扰项平均长度。>1 表示正确项偏长。"""
    correct = len(question.options.get(question.answer, ""))
    others = [
        len(text) for key, text in question.options.items() if key != question.answer
    ]
    mean = sum(others) / len(others) if others else 1
    return correct / mean if mean else 1.0


def strict_length_bias(question: MCQuestion) -> bool:
    """正确项是否构成明显的长度线索：严格最长且领先 ≥6 字或长度比 ≥1.3。"""
    correct = len(question.options.get(question.answer, ""))
    others = [
        len(text) for key, text in question.options.items() if key != question.answer
    ]
    if not others:
        return False
    longest_other = max(others)
    if correct <= longest_other:
        return False
    return correct - longest_other >= 6 or option_length_ratio(question) >= 1.3


def balance_option_lengths(
    agent: QuestionAgent,
    fallback: List[dict],
    usable_pool: List[MCQuestion],
    results: Dict[int, Dict[str, Any]],
    tag_by_id: Dict[str, dict],
    threshold: float = 1.5,
    strict: bool = False,
) -> None:
    """对正确项明显偏长的题定向重生成，降低答案长度线索（不改答案位置）。

    strict=True 时只处理“严格最长且领先明显”的题，并要求替换题不再构成该线索。
    """
    target_questions = {
        index: results[index]["question"] for index in sorted(results)
    }
    if strict:
        targets = [
            (option_length_ratio(question), index)
            for index, question in target_questions.items()
            if strict_length_bias(question)
        ]
    else:
        targets = [
            (option_length_ratio(question), index)
            for index, question in target_questions.items()
            if option_length_ratio(question) > threshold
        ]
    if not targets:
        return
    targets.sort(reverse=True)
    logger.info(
        f"[placeholder] 答案长度偏置修复：{len(targets)} 道（阈值 {threshold}）"
    )
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def _fix(index: int, old_ratio: float):
        source = fallback[index]
        current = results[index]["question"]
        rejections: List[str] = []
        for attempt in range(2):
            replacement, trace = agent.generate_single(
                kp_name(source),
                difficulty_enum(source),
                answer_target=current.answer,
                request_id=f"placeholder-length-{index}-{attempt}",
            )
            if replacement is None:
                rejections.append(f"#{attempt} LLM 未返回可解析题目")
                continue
            if replacement.validation_status == "invalid":
                rejections.append(f"#{attempt} 验证未通过")
                continue
            if replacement.misconception_tag_id not in tag_by_id:
                rejections.append(f"#{attempt} 误解标签未绑定")
                continue
            repl_grams = tri_grams(replacement)
            best = max(
                [dice(repl_grams, tri_grams(q)) for q in usable_pool]
                + [
                    dice(repl_grams, tri_grams(results[other]["question"]))
                    for other in results
                    if other != index
                ]
                + [0.0]
            )
            if best >= DEDUP_THRESHOLD:
                rejections.append(f"#{attempt} 查重 {best:.3f} ≥ {DEDUP_THRESHOLD}")
                continue
            new_ratio = option_length_ratio(replacement)
            if strict:
                if (
                    new_ratio > threshold
                    or strict_length_bias(replacement)
                    or new_ratio > old_ratio + 0.02
                ):
                    rejections.append(
                        f"#{attempt} 长度比 {old_ratio:.2f}→{new_ratio:.2f}，"
                        f"仍构成正确答案长度线索"
                    )
                    continue
            elif new_ratio > threshold or new_ratio >= old_ratio - 0.05:
                rejections.append(
                    f"#{attempt} 长度比 {old_ratio:.2f}→{new_ratio:.2f} 未改善"
                )
                continue
            trace["dedup"] = {
                "max_similarity": round(best, 3),
                "threshold": DEDUP_THRESHOLD,
                "regenerated": True,
            }
            trace["option_length"] = {
                "before": round(old_ratio, 3),
                "after": round(new_ratio, 3),
                "strict": strict,
            }
            return index, {
                "question": replacement,
                "trace": trace,
                "source": source,
                "mode": "llm_length_retry",
            }
        logger.info(
            f"[placeholder] 第 {index} 题长度修复未替换（保留原题）："
            + "；".join(rejections)
        )
        return index, None

    with ThreadPoolExecutor(max_workers=agent.workers) as executor:
        futures = [
            executor.submit(_fix, index, ratio) for ratio, index in targets
        ]
        for future in as_completed(futures):
            try:
                index, row = future.result()
            except Exception as exc:
                logger.warning(f"[placeholder] 长度修复异常：{exc}")
                continue
            if row is not None:
                results[index] = row


def run_pipeline(questions: List[MCQuestion]) -> List[dict]:
    from core import quality_pipeline as pipeline_module

    # 116 题一次性 IRT 校准可能超过默认 120s，批量脚本放宽到 600s
    pipeline_module._calibrate_agent.DEFAULT_TIMEOUT = 600
    results = QualityPipeline.batch_process(questions, use_cache=False)
    for question, result in zip(questions, results):
        report = result.get("validation_report") or {}
        question.validation_status = (
            "valid" if report.get("is_valid") else "invalid"
        )
        question.generation_status = "candidate"
    return results


# ---------- 报告 ----------
def _dedup_audit(questions: List[MCQuestion], usable_pool: List[MCQuestion], threshold: float):
    pairs: List[Tuple[float, str, str, str]] = []
    for i, first in enumerate(questions):
        grams = tri_grams(first)
        for other in usable_pool:
            sim = dice(grams, tri_grams(other))
            if sim >= threshold:
                pairs.append(
                    (round(sim, 3), first.question_id or "", other.question_id or "", "usable_pool")
                )
        for second in questions[i + 1:]:
            sim = dice(grams, tri_grams(second))
            if sim >= threshold:
                pairs.append(
                    (
                        round(sim, 3),
                        first.question_id or "",
                        second.question_id or "",
                        "batch",
                    )
                )
    pairs.sort(reverse=True)
    return pairs


def render_report(
    questions: List[MCQuestion],
    pipeline_results: List[dict],
    metrics: Dict[str, Any],
    modes: Counter,
    tag_stats: Dict[str, Any],
    dedup_pairs: List[Tuple[float, str, str, str]],
    usable_pool_size: int,
) -> str:
    base = ExperimentMetrics.generate_markdown_report(metrics)
    answer_counts = Counter(q.answer for q in questions)
    total = len(questions) or 1
    review_counts = Counter(r.get("review_status") for r in pipeline_results)
    calibration_params = [
        r["difficulty_params"]
        for r in pipeline_results
        if r.get("difficulty_params")
    ]
    methods = Counter(p.get("calibrate_method") for p in calibration_params)
    discrimination = [p.get("discrimination", 0.0) for p in calibration_params]
    placeholder_count = sum(1 for q in questions if q.is_placeholder)

    lines = [
        base,
        "",
        "## 生成口径（脚本自动统计）",
        "",
        f"- 目标题量：{TARGET_COUNT}；实际生成：{len(questions)}",
        f"- 生成方式：{dict(modes)}",
        f"- is_placeholder=true：{placeholder_count} / {len(questions)}",
        f"- 可用题池（语义查重对比）：{usable_pool_size} 道",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 答案位置分布（偏差阈值 ±5%）",
        "",
        "| 选项 | 数量 | 占比 | 偏差 | 是否达标 |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for label in LABELS:
        count = answer_counts.get(label, 0)
        ratio = count / total
        deviation = abs(ratio - 0.25) * 100
        lines.append(
            f"| {label} | {count} | {ratio * 100:.2f}% | {deviation:.2f}% | "
            f"{'是' if deviation <= 5 else '否'} |"
        )
    lines.extend(
        [
            "",
            "## 批内语义查重",
            "",
            f"- 查重阈值：{DEDUP_THRESHOLD}",
            f"- 超阈值重复对：{len(dedup_pairs)}",
            f"- 最大相似度：{dedup_pairs[0][0] if dedup_pairs else 0.0}",
        ]
    )
    if dedup_pairs:
        lines.extend(["", "| 相似度 | 题目 A | 题目 B | 范围 |", "| ---: | --- | --- | --- |"])
        for sim, first, second, scope in dedup_pairs[:10]:
            lines.append(f"| {sim} | {first} | {second} | {scope} |")
    lines.extend(
        [
            "",
            "## 误解标签绑定",
            "",
            f"- 已绑定真实标签：{tag_stats['bound']} / {len(questions)}",
            f"- 标签库状态分布：{tag_stats['statuses']}",
        ]
    )
    if tag_stats["unbound_ids"]:
        lines.append(f"- 未绑定题目：{', '.join(tag_stats['unbound_ids'][:10])}")
    ratios = [option_length_ratio(question) for question in questions]
    strict_count = sum(1 for question in questions if strict_length_bias(question))
    longest_count = 0
    for question in questions:
        lengths = [len(text) for text in question.options.values()]
        if len(question.options.get(question.answer, "")) >= max(lengths or [0]):
            longest_count += 1
    lines.extend(
        [
            "",
            "## 答案长度线索（脚本自动统计）",
            "",
            f"- 正确项长度比 > 1.5：{sum(1 for ratio in ratios if ratio > 1.5)} 道",
            f"- 正确项严格最长（领先 ≥6 字或长度比 ≥1.3）：{strict_count} 道",
            f"- 正确项最长或并列最长：{longest_count} 道（并列不构成可用长度线索）",
            f"- 最大长度比：{max(ratios) if ratios else 0.0:.2f}",
        ]
    )
    lines.extend(
        [
            "",
            "## 校准与审核状态",
            "",
            f"- 审核状态分布：{dict(review_counts)}",
            f"- 校准方法：{dict(methods)}",
        ]
    )
    if discrimination:
        lines.append(
            f"- 区分度 a：最小 {min(discrimination):.4f}，最大 {max(discrimination):.4f}"
        )
    else:
        lines.append("- 校准参数：无（校准失败或超时，已按兜底置信度统计）")
    lines.append("")
    return "\n".join(lines)


# ---------- 主流程 ----------
def main() -> None:
    parser = argparse.ArgumentParser(description="生成 116 道占位回退题并做全量校验")
    parser.add_argument("--bank", default=str(BANK_PATH))
    parser.add_argument("--output", default="data/placeholders_v1.jsonl")
    parser.add_argument("--trace", default="data/placeholder_gen_trace.jsonl")
    parser.add_argument("--report", default="reports/placeholder_validation_report.md")
    parser.add_argument("--fails", default="data/placeholder_fail_samples.jsonl")
    parser.add_argument(
        "--mapping",
        default="data/placeholder_replacement_mapping.csv",
        help="回填映射：旧回退题 ID → 新占位题 ID（供 HJY 逐条替换）",
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=None, help="仅调试用，正式交付必须为 116")
    parser.add_argument("--dry-run", action="store_true", help="用假 LLM 验证脚本链路，不访问网络")
    parser.add_argument(
        "--repair",
        action="store_true",
        help="从已有输出恢复，仅修复离线/无标签题目后重跑查重、均衡与报告",
    )
    parser.add_argument(
        "--repair-ids",
        default="",
        help="配合 --repair 使用：逗号分隔的源题号，强制定向重生成（如校验失败题）",
    )
    parser.add_argument(
        "--repair-only-ids",
        action="store_true",
        help="配合 --repair-ids 使用：只重生成指定题号，跳过离线/无标签题",
    )
    parser.add_argument(
        "--fix-option-length",
        action="store_true",
        help="对正确选项明显偏长的题定向重生成（阈值 1.5，降低答案长度线索）",
    )
    parser.add_argument(
        "--fix-answer-longest",
        action="store_true",
        help="对正确项严格最长且领先明显的题定向重生成（消除答案长度线索）",
    )
    args = parser.parse_args()

    bank = load_jsonl(Path(args.bank))
    fallback = [
        record
        for record in bank
        if record.get("is_placeholder")
        or record.get("source_type") == "kg_rag_deterministic_fallback"
    ]
    if args.limit:
        fallback = fallback[: args.limit]
    if not args.limit and len(fallback) != TARGET_COUNT:
        raise SystemExit(f"回退题数量 {len(fallback)} != {TARGET_COUNT}，请检查 v3.3 基线")
    usable_records = [
        record
        for record in bank
        if record.get("source_type") in {"seed", "kg_rag_generated"}
        and not record.get("is_placeholder")
    ]

    regen = load_regen_module()
    usable_pool = [regen._source_question(record) for record in usable_records]
    tag_by_id = {str(tag.get("tag_id")): tag for tag in load_jsonl(TAG_PATH)}
    logger.info(
        f"[placeholder] 回退题 {len(fallback)} 道，可用题池 {len(usable_pool)} 道，"
        f"误解标签库 {len(tag_by_id)} 条"
    )

    started = time.perf_counter()
    agent = QuestionAgent(
        llm_client=_DryRunLLM() if args.dry_run else None,
        workers=args.workers,
    )
    results: Dict[int, Dict[str, Any]] = {}
    if args.repair:
        results = load_existing_results(Path(args.output), Path(args.trace), fallback)
    else:
        groups: Dict[DifficultyLevel, List[Tuple[int, dict]]] = defaultdict(list)
        for index, record in enumerate(fallback):
            groups[difficulty_enum(record)].append((index, record))
        for difficulty, items in groups.items():
            logger.info(f"[placeholder] 生成难度 {difficulty.value}：{len(items)} 道")
            run_group(agent, items, results)
    retry_missing(agent, fallback, results)
    extra_ids = {item.strip() for item in args.repair_ids.split(",") if item.strip()}
    repair_quality_issues(
        agent,
        fallback,
        usable_pool,
        results,
        tag_by_id,
        extra_ids=extra_ids,
        only_extra=args.repair_only_ids,
    )
    dedup_and_balance(agent, fallback, usable_pool, results)
    if args.fix_option_length:
        balance_option_lengths(
            agent, fallback, usable_pool, results, tag_by_id, threshold=1.5
        )
    if args.fix_answer_longest:
        balance_option_lengths(
            agent, fallback, usable_pool, results, tag_by_id, threshold=1.5, strict=True
        )

    missing = [index for index in range(len(fallback)) if index not in results]
    if missing:
        raise SystemExit(f"仍有 {len(missing)} 道题未生成：{missing[:10]}")

    for index in sorted(results):
        question = results[index]["question"]
        question.is_placeholder = True
        question.placeholder_reason = "llm_regenerated_candidate_pending_review"
        trace = results[index]["trace"]
        question.question_id = final_question_id(question.question_id)
        version = prompt_version_of(trace)
        trace["prompt_version"] = version
        generation_trace = dict(question.generation_trace or {})
        generation_trace["prompt_version"] = version
        question.generation_trace = generation_trace
        results[index]["source"] = fallback[index]
        trace["source_question_id"] = fallback[index].get("question_id") or ""
        trace["regenerated_from"] = fallback[index].get("question_id")
        trace["generation_mode"] = results[index]["mode"]
        trace["tag_binding"] = tag_binding(fallback[index], tag_by_id)
        trace["final_question_id"] = question.question_id

    questions = [results[index]["question"] for index in sorted(results)]
    pipeline_results = run_pipeline(questions)
    order = sorted(results)
    for index, result, question in zip(order, pipeline_results, questions):
        results[index]["trace"]["pipeline"] = {
            "review_status": result.get("review_status"),
            "confidence_level": result.get("confidence_level"),
            "combined_confidence": result.get("combined_confidence"),
            "difficulty_params": result.get("difficulty_params"),
            "validation_status": question.validation_status,
        }

    # 落盘生成结果与轨迹（脚本统一写入，保证交付文件完整）
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for question in questions:
            handle.write(
                json.dumps(question.model_dump(mode="json"), ensure_ascii=False) + "\n"
            )

    trace_path = Path(args.trace)
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    with trace_path.open("w", encoding="utf-8") as handle:
        for index in sorted(results):
            handle.write(json.dumps(results[index]["trace"], ensure_ascii=False) + "\n")

    # 回填映射（旧回退题 ID → 新占位题 ID），供 HJY 逐条替换，禁止按题号直接覆盖
    mapping_path = Path(args.mapping)
    mapping_path.parent.mkdir(parents=True, exist_ok=True)
    with mapping_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "source_question_id",
                "final_question_id",
                "knowledge_point",
                "primary_kp_id",
                "difficulty",
                "answer",
                "generation_mode",
                "review_status",
            ]
        )
        for index in sorted(results):
            row = results[index]
            question = row["question"]
            writer.writerow(
                [
                    row["trace"].get("source_question_id") or "",
                    question.question_id,
                    question.knowledge_point,
                    question.primary_kp_id or "",
                    question.difficulty.value,
                    question.answer,
                    row["mode"],
                    (row["trace"].get("pipeline") or {}).get("review_status") or "",
                ]
            )

    # 指标与报告（完全由脚本生成）
    reports: List[ValidationReport] = []
    for result in pipeline_results:
        payload = result.get("validation_report")
        reports.append(ValidationReport(**payload) if payload else ValidationReport(
            question_id=result.get("question_id", "temp"),
            is_valid=False,
            schema_valid=False,
            answer_unique=False,
            semantic_duplicate=False,
            knowledge_match=False,
            fail_reasons=["验证 Agent 执行失败"],
            confidence_score=0.0,
            fail_categories={"schema_error": 1},
            validation_status="invalid",
        ))
    params = [
        DifficultyParams(**result["difficulty_params"])
        for result in pipeline_results
        if result.get("difficulty_params")
    ]
    metrics = ExperimentMetrics.calculate_batch_metrics(questions, reports, params)
    dedup_pairs = _dedup_audit(questions, usable_pool, DEDUP_THRESHOLD)
    modes = Counter(results[index]["mode"] for index in results)
    tag_stats = {
        "bound": sum(1 for q in questions if q.misconception_tag_id in tag_by_id),
        "statuses": Counter(
            tag_by_id.get(str(q.misconception_tag_id), {}).get("status", "missing")
            for q in questions
        ),
        "unbound_ids": [
            q.question_id
            for q in questions
            if q.misconception_tag_id not in tag_by_id
        ],
    }
    report_text = render_report(
        questions,
        pipeline_results,
        metrics,
        modes,
        tag_stats,
        dedup_pairs,
        len(usable_pool),
    )
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report_text, encoding="utf-8")

    # 失败/风险样例
    fail_path = Path(args.fails)
    fail_path.parent.mkdir(parents=True, exist_ok=True)
    with fail_path.open("w", encoding="utf-8") as handle:
        for index, result, question in zip(order, pipeline_results, questions):
            row = results[index]
            payload = result.get("validation_report") or {}
            if payload.get("is_valid") and row["trace"].get("dedup", {}).get("max_similarity", 0) < DEDUP_THRESHOLD:
                continue
            handle.write(
                json.dumps(
                    {
                        "question_id": question.question_id,
                        "source_question_id": row["trace"].get("source_question_id"),
                        "generation_mode": row["mode"],
                        "review_status": result.get("review_status"),
                        "fail_reasons": payload.get("fail_reasons") or [],
                        "fail_categories": payload.get("fail_categories"),
                        "warnings": payload.get("warnings") or [],
                        "dedup": row["trace"].get("dedup"),
                        "tag_binding": row["trace"].get("tag_binding"),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    answer_counts = Counter(q.answer for q in questions)
    elapsed = round(time.perf_counter() - started, 1)
    summary = {
        "questions": len(questions),
        "placeholders": sum(1 for q in questions if q.is_placeholder),
        "answers": dict(answer_counts),
        "dedup_pairs": len(dedup_pairs),
        "modes": dict(modes),
        "validations": dict(Counter(q.validation_status for q in questions)),
        "elapsed": elapsed,
    }
    logger.info(f"[placeholder] 完成：{summary}")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()


