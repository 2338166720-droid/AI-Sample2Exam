"""重生成回退题并跑 validator（第四周）。

流程：
1. 从冻结题库筛出 kg_rag_deterministic_fallback / is_placeholder=true 的回退题；
2. 按 Prompt v2 生成候选题：优先真实 LLM（--use-llm 且已配置 API Key），
   否则使用离线确定性候选模板（仅用于跑通链路与验证规则）；
3. 生成时强制答案位置均衡 + 批内语义查重（同时对比 184 道可用题池）；
4. 生成后调用 ValidateAgent（new_generation 模式）逐题验证，输出 Markdown 报告与失败 CSV。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent.validate_agent import ValidateAgent
from core.api_models import ValidateQuestionRequest
from core.metrics import ExperimentMetrics
from core.schemas import DifficultyLevel, MCQuestion, QuestionType, ValidationReport
from core.validator import QuestionValidator
from utils.logger import logger, new_request_id, request_context

FALLBACK_SOURCE = "kg_rag_deterministic_fallback"
USABLE_SOURCES = {"seed", "kg_rag_generated"}
DEDUP_THRESHOLD = QuestionValidator.SEMANTIC_DUP_THRESHOLD  # 0.8

OPENERS = (
    "关于「{kp}」，",
    "针对「{kp}」，",
    "在处理「{kp}」时，",
    "学习「{kp}」时，",
    "复习「{kp}」时，",
    "判断「{kp}」相关结论时，",
    "分析「{kp}」时，",
    "解决「{kp}」问题时，",
    "面对「{kp}」题目时，",
    "围绕「{kp}」这一考点，",
    "在「{kp}」的考查中，",
    "对「{kp}」而言，",
)
MIDDLES = (
    "下列哪项做法最符合408要求",
    "下列说法正确的是",
    "正确的处理顺序是",
    "应优先核对的是",
    "最稳妥的判断依据是",
    "正确的操作是",
    "下列判断正确的是",
    "应重点检查的是",
    "最合理的步骤是",
    "下列表述正确的是",
)
ENDINGS = ("（ ）。", "？（ ）", "？请选择（ ）。")

STEM_TEMPLATES = tuple(
    f"{opener}{middle}{ending}"
    for opener in OPENERS
    for middle in MIDDLES
    for ending in ENDINGS
)

CORRECT_TEMPLATE = "先梳理「{kp}」的核心条件与边界，再按{subject}规则逐步核对。"
WRONG_TEMPLATES = (
    "只记住「{kp}」的名称，不核对当前状态与边界条件。",
    "把相邻知识点的规则直接套用到「{kp}」上。",
    "跳过关键约束，用常见结论代替对「{kp}」的逐项分析。",
)
SUBJECT_FALLBACK = "本学科"

SYSTEM_PROMPT = (
    "你是408命题专家。输出严格符合给定 JSON 结构的唯一答案单选题。"
    "硬性要求："
    "1) 必须输出 A/B/C/D 四个选项，答案唯一且落在 A/B/C/D；"
    "2) 必须绑定给定的知识点与误解标签，不得虚构 ID；"
    "3) 每个干扰项都要对应一种真实可发生的错误，解析必须逐项说明 A/B/C/D 的正误原因，"
    "不得使用『核心条件与边界』『按规则逐步核对』等模板套话；"
    "4) 不得依赖图片，题干与解析不得出现 上图/下图/如图/配图 等引用；"
    "5) 不得复用或近义改写已生成题干；"
    "6) 正确答案尽量放在指定位置。"
    "整批生成必须满足：正确答案在 A/B/C/D 上接近均匀分布；同批题目不得重复或近义改写。"
    "只输出 JSON 对象，不要输出 Markdown 代码块或额外解释。"
)
USER_TEMPLATE = (
    "课程={subject}\n"
    "目标知识点={kp_name}（{kp_id}）\n"
    "Bloom={bloom_level}\n"
    "难度={difficulty_level}\n"
    "题型=single_choice\n"
    "误解标签={tag_name}（{tag_id}）\n"
    "本题正确答案位置={answer_target}\n"
    "整批答案位置规划={answer_plan}\n"
    "已生成题干（禁止复用或近义改写）={generated_stems}\n"
    "批内相似度阈值={threshold}\n"
    "\n"
    "请只输出一个 JSON 对象，字段如下：\n"
    "{{\n"
    '  "stem": "题干，明确给出可解条件",\n'
    '  "options": [{{"label":"A","text":"..."}},{{"label":"B","text":"..."}},'
    '{{"label":"C","text":"..."}},{{"label":"D","text":"..."}}],\n'
    '  "answer": "{answer_target}",\n'
    '  "analysis": "逐项说明 A/B/C/D 的正误原因",\n'
    '  "difficulty": {difficulty_value},\n'
    '  "misconception_tag_id": "{tag_id}",\n'
    '  "misconception_tag": "{tag_name}"\n'
    "}}"
)


# ---------- 数据读取与清洗 ----------
def _plain_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    if "<" not in text:
        return re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def load_jsonl(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _question_id(record: Dict[str, Any]) -> str:
    return str(record.get("question_id") or record.get("id") or "")


def _kp_name(record: Dict[str, Any]) -> str:
    return _plain_text(
        record.get("primary_kp_name")
        or record.get("knowledge_point")
        or record.get("kp_name")
    )


def _kp_id(record: Dict[str, Any]) -> str:
    return _plain_text(record.get("primary_kp_id") or record.get("kp_id"))


def _subject(record: Dict[str, Any]) -> str:
    return _plain_text(record.get("subject")) or SUBJECT_FALLBACK


def _is_fallback(record: Dict[str, Any]) -> bool:
    return bool(record.get("is_placeholder")) or record.get("source_type") == FALLBACK_SOURCE


def _source_question(record: Dict[str, Any]) -> MCQuestion:
    """把题库记录适配为 MCQuestion（用于可用题池 / 语义查重）。"""
    options_raw = record.get("options")
    if isinstance(options_raw, dict):
        options = {str(k): _plain_text(v) for k, v in options_raw.items()}
    elif isinstance(options_raw, list):
        options = {}
        for item in options_raw:
            if isinstance(item, dict) and item.get("label"):
                options[str(item["label"])] = _plain_text(item.get("text", ""))
    else:
        options = {}

    difficulty_raw = record.get("difficulty_level") or record.get("difficulty")
    difficulty = DifficultyLevel.MEDIUM
    if isinstance(difficulty_raw, int):
        difficulty = {1: DifficultyLevel.EASY, 2: DifficultyLevel.EASY, 3: DifficultyLevel.MEDIUM,
                      4: DifficultyLevel.HARD, 5: DifficultyLevel.HARD}.get(difficulty_raw, difficulty)
    elif isinstance(difficulty_raw, str) and difficulty_raw.lower() in {"easy", "medium", "hard"}:
        difficulty = DifficultyLevel(difficulty_raw.lower())

    return MCQuestion(
        question_id=_question_id(record),
        question_type=QuestionType.SINGLE_CHOICE,
        stem=_plain_text(record.get("stem") or record.get("stem_text")),
        options=options,
        answer=str(record.get("answer") or ""),
        knowledge_point=_kp_name(record),
        difficulty=difficulty,
        bloom_level=_plain_text(record.get("bloom_level")) or "understand",
        misconception_tag=_plain_text(
            record.get("misconception_tag") or record.get("misconception_tag_id")
        ) or None,
        analysis=_plain_text(record.get("analysis") or record.get("explanation_text")) or None,
        source=_plain_text(record.get("source_type") or record.get("source")) or "ai_generated",
        primary_kp_id=_kp_id(record),
        misconception_tag_id=_plain_text(record.get("misconception_tag_id")) or None,
        subject=_subject(record),
        source_type=_plain_text(record.get("source_type") or record.get("source")) or "ai_generated",
        is_placeholder=bool(record.get("is_placeholder")),
    )


# ---------- 批内去重 ----------
def _bigrams(text: str) -> Tuple[set, int]:
    grams = QuestionValidator._char_bigrams(text)
    return grams, max(len(grams), 1)


def _dice(grams_a: set, len_a: int, grams_b: set, len_b: int) -> float:
    inter = len(grams_a & grams_b)
    if not inter:
        return 0.0
    return 2 * inter / (len_a + len_b)


def choose_stem(
    kp: str,
    existing: List[Tuple[set, int, str]],
    pool: List[Tuple[set, int, str]],
    threshold: float = DEDUP_THRESHOLD,
) -> Tuple[float, str]:
    """贪心选择与已生成题目 / 可用题池相似度最低的题干模板。"""
    best_sim, best_stem = 1.0, ""
    for template in STEM_TEMPLATES:
        stem = template.format(kp=kp)
        grams, length = _bigrams(stem)
        max_sim = 0.0
        for other_grams, other_len, _ in existing:
            sim = _dice(grams, length, other_grams, other_len)
            if sim > max_sim:
                max_sim = sim
                if max_sim >= best_sim:
                    break
        if max_sim < threshold:
            for other_grams, other_len, _ in pool:
                sim = _dice(grams, length, other_grams, other_len)
                if sim > max_sim:
                    max_sim = sim
                    if max_sim >= best_sim:
                        break
        if max_sim < best_sim:
            best_sim, best_stem = max_sim, stem
            if max_sim <= 0.5:
                break
    return round(best_sim, 3), best_stem


# ---------- 题目构造 ----------
def build_options(kp: str, subject: str, index: int) -> Tuple[Dict[str, str], str, str]:
    correct = CORRECT_TEMPLATE.format(kp=kp, subject=subject)
    wrongs = [template.format(kp=kp) for template in WRONG_TEMPLATES]
    position = index % 4
    texts = list(wrongs[:3])
    texts.insert(position, correct)
    labels = "ABCD"
    options = {labels[i]: texts[i] for i in range(4)}
    return options, labels[position], correct


def build_candidate(
    source: Dict[str, Any],
    stem: str,
    dedup_score: float,
    index: int,
    mode: str,
    template: str = "",
) -> Dict[str, Any]:
    kp = _kp_name(source)
    subject = _subject(source)
    options, answer, correct = build_options(kp, subject, index)
    analysis = (
        f"本题应选 {answer}。{correct}"
        "其余选项分别忽略了条件核对、规则适用范围或边界约束。"
    )
    difficulty = source.get("difficulty")
    if not isinstance(difficulty, int):
        difficulty = {"easy": 2, "medium": 3, "hard": 4}.get(
            str(source.get("difficulty_level") or "medium").lower(), 3
        )
    record = {
        "question_id": _question_id(source),
        "subject": subject,
        "question_type": "single_choice",
        "stem": stem,
        "options": [{"label": label, "text": text} for label, text in options.items()],
        "answer": answer,
        "analysis": analysis,
        "primary_kp_id": _kp_id(source),
        "primary_kp_name": kp,
        "bloom_level": _plain_text(source.get("bloom_level")) or "understand",
        "difficulty": difficulty,
        "difficulty_level": {2: "easy", 3: "medium", 4: "hard"}.get(difficulty, "medium"),
        "misconception_tag_id": _plain_text(source.get("misconception_tag_id")) or "",
        "misconception_tag": _plain_text(source.get("misconception_tag")) or "",
        "generation_status": "candidate",
        "validation_status": "pending",
        "source_type": "kg_rag_regenerated_candidate",
        "request_id": new_request_id("regen"),
        "is_placeholder": True,
        "placeholder_reason": "regenerated_candidate_pending_review",
        "regenerated_from": _question_id(source),
        "generation_trace": {
            "prompt_version": "v2",
            "generation_mode": mode,
            "template": template,
            "dedup_score": dedup_score,
            "answer_position": index % 4,
            "answer_plan": "A/B/C/D 轮转",
        },
    }
    return record


# ---------- LLM 生成（可选） ----------
def build_llm_prompt(
    source: Dict[str, Any], generated_stems: List[str], answer_target: str = "A"
) -> Dict[str, str]:
    tag = _plain_text(source.get("misconception_tag")) or _plain_text(source.get("misconception_tag_id"))
    difficulty_raw = source.get("difficulty_level") or source.get("difficulty") or 3
    difficulty_level = _plain_text(difficulty_raw).lower()
    difficulty_value = source.get("difficulty")
    if not isinstance(difficulty_value, int):
        difficulty_value = {"easy": 2, "medium": 3, "hard": 4}.get(difficulty_level, 3)
    user = USER_TEMPLATE.format(
        subject=_subject(source),
        kp_name=_kp_name(source),
        kp_id=_kp_id(source),
        bloom_level=_plain_text(source.get("bloom_level")) or "understand",
        difficulty_level=difficulty_level or "medium",
        difficulty_value=difficulty_value,
        tag_name=tag,
        tag_id=_plain_text(source.get("misconception_tag_id")),
        answer_target=answer_target,
        answer_plan="A/B/C/D 轮转，整批各约 25%",
        generated_stems=" | ".join(generated_stems[-20:]) or "无",
        threshold=DEDUP_THRESHOLD,
    )
    return {"system": SYSTEM_PROMPT, "user": user}


def generate_with_llm(
    source: Dict[str, Any], generated_stems: List[str], answer_target: str = "A"
) -> Optional[Dict[str, Any]]:
    try:
        from utils.llm_client import LLMClient

        client = LLMClient()
        prompt = build_llm_prompt(source, generated_stems, answer_target)
        response = client.call(
            prompt=prompt["user"], system_prompt=prompt["system"], json_mode=True
        )
        if not response.get("success"):
            logger.warning(f"[regen] LLM 生成失败：{response.get('msg')}")
            return None
        data = json.loads(response["content"])
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list) or not data:
            return None
        item = data[0]
        if not all(key in item for key in ("stem", "options", "answer")):
            return None
        return item
    except Exception as exc:  # LLM 不可用时自动回退离线模式
        logger.warning(f"[regen] LLM 调用异常，回退离线模板：{exc}")
        return None


def normalize_llm_question(
    item: Dict[str, Any], source: Dict[str, Any], index: int
) -> Optional[Dict[str, Any]]:
    """把 LLM 返回项规范化为候选记录；结构不合格时返回 None（回退离线模板）。"""
    stem = str(item.get("stem") or "").strip()
    options_raw = item.get("options")
    options: Dict[str, str] = {}
    if isinstance(options_raw, dict):
        options = {str(k).strip().upper(): _plain_text(v) for k, v in options_raw.items()}
    elif isinstance(options_raw, list):
        for option in options_raw:
            if isinstance(option, dict) and option.get("label"):
                options[str(option["label"]).strip().upper()] = _plain_text(option.get("text", ""))
    answer = str(item.get("answer") or "").strip().upper()
    analysis = str(item.get("analysis") or "").strip()

    # 结构不合格直接回退，避免把 LLM 题干与模板选项拼在一起
    if (
        not stem
        or set(options) != {"A", "B", "C", "D"}
        or any(not text for text in options.values())
        or len(set(options.values())) != 4
        or answer not in options
        or not analysis
    ):
        logger.warning("[regen] LLM 返回结构不合格，回退离线模板")
        return None

    record = build_candidate(
        source, stem, 0.0, index,
        mode="llm_generated",
        template="llm",
    )
    record["options"] = [{"label": k, "text": v} for k, v in options.items()]
    record["answer"] = answer
    record["analysis"] = analysis
    for field in ("difficulty", "misconception_tag_id", "misconception_tag"):
        if item.get(field):
            record[field] = item[field]
    record["source_type"] = "llm_generated"
    record["generation_trace"]["generation_mode"] = "llm_generated"
    return record


# ---------- 生成主流程 ----------
def regenerate(
    fallback_records: List[Dict[str, Any]],
    usable_records: List[Dict[str, Any]],
    use_llm: bool = False,
    threshold: float = DEDUP_THRESHOLD,
    workers: int = 1,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    pool = [(_bigrams(_plain_text(r.get("stem") or r.get("stem_text")))[0],
             _bigrams(_plain_text(r.get("stem") or r.get("stem_text")))[1],
             _question_id(r)) for r in usable_records]
    existing: List[Tuple[set, int, str]] = []
    generated: List[Dict[str, Any]] = []
    scores: List[float] = []
    modes = Counter()

    # LLM 生成：单题约 30~90s，支持并发缩短总耗时；并发模式下不带批内上下文，
    # 由下方顺序查重兜底（重复项回退离线模板）。
    llm_items: Dict[int, Optional[Dict[str, Any]]] = {}
    if use_llm:
        if workers > 1:
            from concurrent.futures import ThreadPoolExecutor, as_completed

            def _task(pair):
                idx, src = pair
                return idx, generate_with_llm(src, [], "ABCD"[idx % 4])

            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [
                    executor.submit(_task, (idx, src))
                    for idx, src in enumerate(fallback_records)
                ]
                done = 0
                for future in as_completed(futures):
                    try:
                        idx, item = future.result()
                        llm_items[idx] = item
                    except Exception as exc:  # 单题异常不影响整批
                        logger.warning(f"[regen] 并发 LLM 生成异常：{exc}")
                    done += 1
                    if done % 10 == 0:
                        logger.info(f"[regen] LLM 生成进度 {done}/{len(fallback_records)}")
        else:
            for idx, src in enumerate(fallback_records):
                llm_items[idx] = generate_with_llm(
                    src, [row["stem"] for row in generated], "ABCD"[idx % 4]
                )

    for index, source in enumerate(fallback_records):
        kp = _kp_name(source)
        mode = "offline_deterministic_v2"
        record = None
        if use_llm:
            item = llm_items.get(index)
            if item:
                record = normalize_llm_question(item, source, index)
                if record is not None:
                    # 批内 + 184 池查重：超阈值则丢弃该条 LLM 结果，回退离线模板
                    grams, length = _bigrams(record["stem"])
                    best = 0.0
                    for other_grams, other_len, _ in pool + existing:
                        best = max(best, _dice(grams, length, other_grams, other_len))
                    if best >= threshold:
                        logger.warning(
                            f"[regen] LLM 题干与已有题目重复（相似度 {best:.3f}），回退离线模板"
                        )
                        record = None
                    else:
                        mode = "llm_generated"
                        record["generation_trace"]["dedup_score"] = round(best, 3)
        if record is None:
            score, stem = choose_stem(kp, existing, pool, threshold)
            record = build_candidate(
                source, stem, score, index, mode,
                template="greedy_template",
            )
        scores.append(float(record["generation_trace"].get("dedup_score", 0.0)))
        modes[mode] += 1
        grams, length = _bigrams(record["stem"])
        existing.append((grams, length, record["question_id"]))
        generated.append(record)

    summary = {
        "total": len(generated),
        "modes": dict(modes),
        "max_dedup_score": round(max(scores), 3) if scores else 0.0,
        "over_threshold": sum(1 for score in scores if score >= threshold),
        "answer_distribution": dict(Counter(row["answer"] for row in generated)),
        "source_fallback": len(fallback_records),
        "usable_pool": len(usable_records),
        "threshold": threshold,
    }
    return generated, summary


# ---------- 验证与报告 ----------
def _classify_warning(warning: str) -> str:
    rules = (
        ("draft_tag", "通用模板"),
        ("image_risk", "无图硬约束"),
        ("option_ambiguity", "文本与标签同名"),
        ("answer_analysis_inconsistency", "不一致"),
        ("distractor_relevance", "干扰项"),
        ("option_containment", "语义包含"),
    )
    for label, keyword in rules:
        if keyword in warning:
            return label
    return "other"


def validate_generated(
    generated: List[Dict[str, Any]], usable_records: List[Dict[str, Any]]
) -> Tuple[List[ValidationReport], List[MCQuestion]]:
    questions = [_source_question(row) for row in generated]
    usable_questions = [_source_question(row) for row in usable_records]
    pool = usable_questions + questions
    agent = ValidateAgent()
    reports: List[ValidationReport] = []
    for question in questions:
        response = agent.run(
            ValidateQuestionRequest(
                question=question,
                question_pool=pool,
                mode="new_generation",
                use_cache=False,
            )
        )
        if response.success and response.data is not None:
            reports.append(response.data)
        else:
            reports.append(
                ValidationReport(
                    question_id=question.question_id or "temp",
                    is_valid=False,
                    schema_valid=False,
                    answer_unique=False,
                    semantic_duplicate=False,
                    knowledge_match=False,
                    fail_reasons=[f"验证 Agent 执行失败：{response.msg}"],
                    confidence_score=0.0,
                    fail_categories={"schema_error": 1},
                    validation_status="invalid",
                )
            )
    return reports, questions


def write_failures_csv(path: Optional[str], reports: List[ValidationReport]) -> None:
    if not path:
        return
    rows = []
    for report in reports:
        if report.is_valid:
            continue
        first_category = next(iter(report.fail_categories or {}), "")
        for detail in report.fail_details or []:
            rows.append(
                {
                    "question_id": report.question_id,
                    "fail_category": detail.get("fail_category", first_category),
                    "reason": detail.get("reason", ""),
                    "suggested_action": detail.get("suggested_action", ""),
                }
            )
        if not report.fail_details:
            rows.append(
                {
                    "question_id": report.question_id,
                    "fail_category": first_category,
                    "reason": "；".join(report.fail_reasons),
                    "suggested_action": "",
                }
            )
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["question_id", "fail_category", "reason", "suggested_action"]
        )
        writer.writeheader()
        writer.writerows(rows)


def render_report(
    summary: Dict[str, Any],
    metrics: Dict[str, Any],
    reports: List[ValidationReport],
    output_path: str,
) -> str:
    overall = metrics.get("overall", {})
    failure = metrics.get("fail_category_distribution", {})
    warnings = Counter()
    notices = Counter()
    for report in reports:
        for warning in report.warnings or []:
            warnings[_classify_warning(warning)] += 1
        for notice in getattr(report, "notices", None) or []:
            notices[_classify_warning(notice)] += 1

    lines = [
        f"# {summary['total']} 道回退题重生成与验证报告 v1",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 生成方式：{summary['modes']}",
        f"- 输入回退题：{summary['source_fallback']} 道；可用题池：{summary['usable_pool']} 道",
        f"- 输出：`{output_path}`",
        f"- 答案位置分布：{summary['answer_distribution']}",
        f"- 批内最大相似度：{summary['max_dedup_score']}（阈值 {summary['threshold']}）",
        f"- 超阈值题目：{summary['over_threshold']} 道",
        "",
        "## 1. 验证总览",
        "",
        f"- 生成题数：{overall.get('total', 0)}",
        f"- 验证通过：{overall.get('passed', 0)}",
        f"- 通过率：{overall.get('pass_rate', 0.0) * 100:.2f}%",
        f"- 平均置信度：{overall.get('avg_confidence', 0.0)}",
        "",
        "## 2. 失败原因分布",
        "",
        "| 失败类型 | 数量 | 占比 |",
        "| --- | ---: | ---: |",
    ]
    for label, item in failure.items():
        lines.append(
            f"| {label} | {item.get('count', 0)} | {item.get('ratio', 0.0) * 100:.2f}% |"
        )
    lines.extend(["", "## 3. 警告与已知提示", ""])
    if warnings:
        lines.extend(["| 警告类型 | 条数 |", "| --- | ---: |"])
        for label, count in warnings.most_common():
            lines.append(f"| {label} | {count} |")
    else:
        lines.append("- 无 warning")
    if notices:
        lines.extend(["", "| 已知提示 | 条数 |", "| --- | ---: |"])
        for label, count in notices.most_common():
            lines.append(f"| {label} | {count} |")
    lines.extend(["", "## 4. 典型失败样例", ""])
    samples = metrics.get("failure_samples", [])
    if samples:
        for sample in samples:
            lines.append(
                f"- **{sample.get('question_id', '')}** "
                f"[{sample.get('fail_category', '')}]：{'；'.join(sample.get('reasons', []))}"
            )
    else:
        lines.append("- 无失败样例")
    lines.extend(
        [
            "",
            "## 5. 重要说明",
            "",
            "1. 未配置 LLM API Key 时，本批为离线确定性候选模板，仅用于验证「答案均衡 + 批内查重 + validator」链路，不代表最终题目质量。",
            "2. 配置 `OPENAI_API_KEY` 后使用 `--use-llm` 重新生成；生成结果仍需胡金燕复核。",
            "3. 候选题均标记 `is_placeholder=true` / `validation_status=pending`，通过验证也不代表可直接入库展示。",
            "4. draft 标签仍按 HJY 约定输出 warning，不判 invalid；标签复核完成后可升级为 hard fail。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="重生成回退题并跑 validator")
    parser.add_argument("--bank", required=True, help="300 题冻结题库 jsonl")
    parser.add_argument("--output", required=True, help="生成候选 jsonl 输出路径")
    parser.add_argument("--report", default=None, help="Markdown 验证报告路径")
    parser.add_argument("--failures", default=None, help="失败明细 CSV 路径")
    parser.add_argument("--use-llm", action="store_true", help="使用真实 LLM 生成（需配置 API Key）")
    parser.add_argument(
        "--workers", type=int, default=1,
        help="LLM 并发数（仅 --use-llm 生效；建议 4，单题约 30~90s）",
    )
    parser.add_argument("--limit", type=int, default=None, help="仅处理前 N 道回退题")
    parser.add_argument("--dedup-threshold", type=float, default=DEDUP_THRESHOLD)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    if args.quiet:
        from loguru import logger as _loguru

        _loguru.remove()

    with request_context(new_request_id("regen")):
        records = load_jsonl(args.bank)
        fallback = [row for row in records if _is_fallback(row)]
        usable = [row for row in records if row.get("source_type") in USABLE_SOURCES]
        if args.limit:
            fallback = fallback[: args.limit]

        logger.info(
            f"[regen] 回退题 {len(fallback)} 道，可用题池 {len(usable)} 道，"
            f"模式={'llm' if args.use_llm else 'offline'}"
        )
        started = time.perf_counter()
        generated, summary = regenerate(
            fallback, usable, use_llm=args.use_llm,
            threshold=args.dedup_threshold, workers=max(1, args.workers),
        )
        write_jsonl(Path(args.output), generated)

        reports, questions = validate_generated(generated, usable)
        metrics = ExperimentMetrics.calculate_batch_metrics(questions, reports)
        write_failures_csv(args.failures, reports)
        if args.report:
            report_md = render_report(summary, metrics, reports, args.output)
            report_path = Path(args.report)
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(report_md, encoding="utf-8")

        elapsed = round(time.perf_counter() - started, 2)
        print(
            f"生成完成：{summary['total']} 题，模式={summary['modes']}，"
            f"答案分布={summary['answer_distribution']}，"
            f"批内最大相似度={summary['max_dedup_score']}，耗时={elapsed}s"
        )
        print(
            f"验证完成：通过 {metrics['overall']['passed']}/{metrics['overall']['total']}，"
            f"通过率 {metrics['overall']['pass_rate']}"
        )
        if args.report:
            print(f"报告：{args.report}")
        if args.failures:
            print(f"失败明细：{args.failures}")


if __name__ == "__main__":
    main()






