"""第四周步骤 B：真实 LLM 出题试点（20~50 道）+ 生成轨迹。

用法：
    python scripts/run_llm_pilot.py --total 30 --workers 4

产出：
    data/llm_pilot_v1.jsonl        —— 严格对齐 MCQuestion 的试点题目
    data/llm_pilot_trace.jsonl     —— 每题 Prompt / 原始返回 / Token / 耗时 / 校验结果

设计：
1. 从 v3.3 锁定知识点表中按学科均衡选点，每个知识点覆盖 easy/medium/hard；
2. 调用 QuestionAgent（真实 LLM + JSON 模式 + 4 路并发），单题失败不拖垮整批；
3. 轨迹由 Agent 异步落盘，脚本退出前 flush，保证交付文件完整。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent.question_agent import QuestionAgent
from core.api_models import GenerateQuestionRequest
from core.schemas import DifficultyLevel, QuestionType
from utils.logger import logger

DATA_ROOT = ROOT_DIR / "data" / "frozen" / "408"
KP_FILE = DATA_ROOT / "408_knowledge_points_final_v1_locked.jsonl"


def load_locked_kps() -> List[dict]:
    rows = [
        json.loads(line)
        for line in KP_FILE.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    return [
        row
        for row in rows
        if (row.get("id") or row.get("kp_id")) and row.get("name")
    ]


def select_balanced_kps(rows: List[dict], total_kps: int = 10) -> List[dict]:
    """按学科均衡选点：每个学科尽量均分，学科内等距取样。"""
    by_subject: Dict[str, List[dict]] = {}
    for row in rows:
        by_subject.setdefault(str(row.get("subject") or ""), []).append(row)
    subjects = sorted(by_subject)
    if not subjects:
        return []

    base = total_kps // len(subjects)
    remainder = total_kps % len(subjects)
    selected: List[dict] = []
    for position, subject in enumerate(subjects):
        quota = base + (1 if position < remainder else 0)
        items = by_subject[subject]
        quota = max(1, min(quota, len(items)))
        if quota == 1:
            indexes = [0]
        else:
            indexes = sorted(
                {round(i * (len(items) - 1) / (quota - 1)) for i in range(quota)}
            )
        selected.extend(items[index] for index in indexes)
    return selected


def write_jsonl(path: Path, rows: List[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def pilot_question_id(request_id: str, index: int) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "", request_id)[-10:] or "RUN"
    return f"GEN-408-PILOT-{slug}-{index + 1:03d}"


def load_jsonl(path: Path) -> List[dict]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="真实 LLM 出题试点（20~50 道）")
    parser.add_argument("--total", type=int, default=30, help="试点题量（建议 20~50）")
    parser.add_argument("--output", default="data/llm_pilot_v1.jsonl")
    parser.add_argument("--trace", default="data/llm_pilot_trace.jsonl")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="断点补跑：保留已有题目与轨迹，只重新生成缺失的槽位",
    )
    args = parser.parse_args()

    if not 20 <= args.total <= 50:
        raise SystemExit("试点题量必须控制在 20~50 道")

    kps = load_locked_kps()
    total_kps = max(1, min(10, args.total))
    selected = select_balanced_kps(kps, total_kps=total_kps)
    kp_names = [str(row["name"]) for row in selected]
    logger.info(
        f"[pilot] 选中知识点 {len(kp_names)} 个："
        + "、".join(
            f"{row.get('id') or row.get('kp_id')} {row['name']}" for row in selected
        )
    )

    output_path = Path(args.output)
    trace_path = Path(args.trace)
    per_difficulty = max(1, args.total // 3)
    difficulties = [
        (DifficultyLevel.EASY, per_difficulty),
        (DifficultyLevel.MEDIUM, args.total - 2 * per_difficulty),
        (DifficultyLevel.HARD, per_difficulty),
    ]
    order = {difficulty.value: position for position, (difficulty, _) in enumerate(difficulties)}

    def tag_trace_ids(rows: List[dict]) -> None:
        for trace in rows:
            if trace.get("success"):
                trace["final_question_id"] = pilot_question_id(
                    str(trace.get("request_id") or ""),
                    int(trace.get("question_index") or 0),
                )

    if args.resume:
        questions: List[dict] = load_jsonl(output_path)
        traces: List[dict] = load_jsonl(trace_path)
        # 同一槽位只保留一条轨迹：优先保留成功记录，避免旧失败轨迹混入
        best_traces: Dict[tuple, dict] = {}
        for trace in traces:
            key = (
                str(trace.get("request_id") or ""),
                int(trace.get("question_index") or 0),
            )
            if key not in best_traces or (
                trace.get("success") and not best_traces[key].get("success")
            ):
                best_traces[key] = trace
        traces = list(best_traces.values())
        existing = {str(question["question_id"]) for question in questions}
        missing = []
        for difficulty, count in difficulties:
            request_id = f"pilot-{difficulty.value}"
            for index in range(count):
                if pilot_question_id(request_id, index) not in existing:
                    missing.append(
                        (
                            difficulty,
                            index,
                            request_id,
                            kp_names[index % len(kp_names)],
                            "ABCD"[index % 4],
                        )
                    )
        logger.info(
            f"[pilot] 断点补跑：已有 {len(questions)} 道，轨迹 {len(traces)} 条，"
            f"待补 {len(missing)} 道"
        )
        agent = QuestionAgent(workers=args.workers)
        for difficulty, index, request_id, kp_name, target in missing:
            question, trace = agent.generate_single(
                kp_name,
                difficulty,
                answer_target=target,
                request_id=request_id,
                question_index=index,
            )
            question_id = pilot_question_id(request_id, index)
            trace["final_question_id"] = question_id if question is not None else None
            traces.append(trace)
            if question is not None:
                questions.append(question.model_dump(mode="json"))
                existing.add(question_id)
                logger.info(f"[pilot] 补跑成功：{question_id}")
            else:
                logger.warning(f"[pilot] 补跑失败：{question_id}，{trace.get('error')}")
        questions.sort(
            key=lambda item: (
                order.get(item.get("difficulty"), 9),
                int(str(item["question_id"]).rsplit("-", 1)[-1]),
            )
        )
        traces.sort(
            key=lambda item: (
                order.get(item.get("difficulty"), 9),
                int(item.get("question_index") or 0),
            )
        )
        tag_trace_ids(traces)
    else:
        # 试点交付物每次重新生成，避免旧轨迹混入
        trace_path.unlink(missing_ok=True)
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        agent = QuestionAgent(trace_path=str(trace_path), workers=args.workers)
        questions = []
        for difficulty, count in difficulties:
            request = GenerateQuestionRequest(
                knowledge_points=kp_names,
                question_type=QuestionType.SINGLE_CHOICE,
                difficulty=difficulty,
                count=count,
            )
            response = agent.run(request, request_id=f"pilot-{difficulty.value}")
            if not response.success:
                raise SystemExit(f"[pilot] {difficulty.value} 批次失败：{response.msg}")
            batch = response.data or []
            logger.info(f"[pilot] 难度 {difficulty.value}：生成 {len(batch)}/{count} 道")
            questions.extend(question.model_dump(mode="json") for question in batch)
        agent.flush_traces()
        traces = load_jsonl(trace_path)
        tag_trace_ids(traces)

    write_jsonl(output_path, questions)
    write_jsonl(trace_path, traces)
    subject_counts = Counter(question["subject"] for question in questions)
    answer_counts = Counter(question["answer"] for question in questions)
    valid_counts = Counter(question["validation_status"] for question in questions)
    logger.info(
        f"[pilot] 完成：题量={len(questions)}，轨迹={len(traces)}，"
        f"学科分布={dict(subject_counts)}，答案分布={dict(answer_counts)}，"
        f"验证状态={dict(valid_counts)}"
    )
    if len(questions) < 20:
        logger.warning(f"[pilot] 有效题量 {len(questions)} 少于 20，请检查 LLM 失败轨迹")
    print(
        f"pilot_done questions={len(questions)} traces={len(traces)} "
        f"subjects={dict(subject_counts)} answers={dict(answer_counts)} "
        f"validation={dict(valid_counts)}"
    )


if __name__ == "__main__":
    main()
