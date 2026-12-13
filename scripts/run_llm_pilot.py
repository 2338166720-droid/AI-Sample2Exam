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
    return [row for row in rows if row.get("id") and row.get("name")]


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


def main() -> None:
    parser = argparse.ArgumentParser(description="真实 LLM 出题试点（20~50 道）")
    parser.add_argument("--total", type=int, default=30, help="试点题量（建议 20~50）")
    parser.add_argument("--output", default="data/llm_pilot_v1.jsonl")
    parser.add_argument("--trace", default="data/llm_pilot_trace.jsonl")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    if not 20 <= args.total <= 50:
        raise SystemExit("试点题量必须控制在 20~50 道")

    kps = load_locked_kps()
    total_kps = max(1, min(10, args.total))
    selected = select_balanced_kps(kps, total_kps=total_kps)
    kp_names = [str(row["name"]) for row in selected]
    logger.info(
        f"[pilot] 选中知识点 {len(kp_names)} 个："
        + "、".join(f"{row['id']} {row['name']}" for row in selected)
    )

    output_path = Path(args.output)
    trace_path = Path(args.trace)
    # 试点交付物每次重新生成，避免旧轨迹混入
    trace_path.unlink(missing_ok=True)
    trace_path.parent.mkdir(parents=True, exist_ok=True)

    agent = QuestionAgent(trace_path=str(trace_path), workers=args.workers)
    per_difficulty = max(1, args.total // 3)
    difficulties = [
        (DifficultyLevel.EASY, per_difficulty),
        (DifficultyLevel.MEDIUM, args.total - 2 * per_difficulty),
        (DifficultyLevel.HARD, per_difficulty),
    ]

    questions: List[dict] = []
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

    write_jsonl(output_path, questions)
    traces = [
        json.loads(line)
        for line in trace_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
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
