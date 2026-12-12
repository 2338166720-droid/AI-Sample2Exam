import csv
import json
from collections import defaultdict, deque
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
KG_DIR = DATA / "frozen" / "408" / "kg"
GEN_DIR = DATA / "generated" / "408"
DOCS = ROOT / "docs" / "integration" / "hjy-week3"
REVIEW_DIR = ROOT.parent / "outputs_fixed" / "hjy_week3" / "prompt_review_package"

KP_PATH = DATA / "frozen" / "408" / "408_knowledge_points_final_v1_locked.jsonl"
TAG_PATH = DATA / "frozen" / "408" / "misconception_tags" / "misconception_tags_v2.jsonl"
SEED_PATH = DATA / "frozen" / "408" / "seed_questions" / "408_seed_questions_v1_enriched.jsonl"

NODE_PATH = KG_DIR / "408_kg_nodes_v1.csv"
EDGE_PATH = KG_DIR / "408_kg_edges_v1.csv"
RAG_PATH = GEN_DIR / "kg_rag_retrieval_candidates_v1.jsonl"
PROMPT_PATH = GEN_DIR / "kg_rag_prompt_packs_v1.jsonl"
REPORT_PATH = DOCS / "kg_rag_build_report.md"
CONTRACT_PATH = DOCS / "kg_rag_module_contract.md"

TARGET_KP_IDS = [
    "KP-001", "KP-003", "KP-006", "KP-026",
    "KP-029", "KP-031", "KP-036",
    "KP-054", "KP-057", "KP-068",
    "KP-087", "KP-093", "KP-098", "KP-100",
]

BLOOM_MAP = {
    "记忆": "remember",
    "理解": "understand",
    "应用": "apply",
    "分析": "analyze",
    "评价": "evaluate",
    "创造": "create",
}

TYPE_MAP = {
    "单选题": "single_choice",
    "综合应用题": "short_answer",
}


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def build_kg(kps: list[dict]) -> tuple[list[dict], list[dict], dict[str, list[str]]]:
    kp_by_subject_name = {(row["subject"], row["name"]): row for row in kps}
    nodes = []
    edges = []
    prereq_by_target = defaultdict(list)

    for kp in kps:
        nodes.append({
            "kp_id": kp["kp_id"],
            "kp_name": kp["name"],
            "subject": kp["subject"],
            "importance": kp["importance"],
            "bloom_level": kp["bloom_level"],
            "prerequisite_count": len(kp.get("prerequisites", [])),
            "lock_status": kp["lock_status"],
        })

    edge_no = 0
    for target in kps:
        for prereq_name in target.get("prerequisites", []):
            source = kp_by_subject_name.get((target["subject"], prereq_name))
            if not source:
                continue
            edge_no += 1
            source_id = source["kp_id"]
            target_id = target["kp_id"]
            edges.append({
                "edge_id": f"KG-EDGE-{edge_no:03d}",
                "source_kp_id": source_id,
                "source_kp_name": prereq_name,
                "target_kp_id": target_id,
                "target_kp_name": target["name"],
                "relation": "prerequisite",
                "source": "locked_kp_table_v1",
                "review_status": "approved",
            })
            prereq_by_target[target_id].append(source_id)

    return nodes, edges, prereq_by_target


def ancestor_kp_ids(prereq_by_target: dict[str, list[str]], target_id: str, depth: int = 2) -> list[str]:
    result = []
    queue = deque([(target_id, 0)])
    seen = {target_id}
    while queue:
        current, level = queue.popleft()
        if level >= depth:
            continue
        for parent in prereq_by_target.get(current, []):
            if parent not in seen:
                seen.add(parent)
                result.append(parent)
                queue.append((parent, level + 1))
    return result


def score_seed(
    seed: dict,
    target: dict,
    prereq_ids: list[str],
    tag: dict | None,
) -> tuple[int, list[str]]:
    score = 0
    reasons = []
    if seed.get("primary_kp_id") == target["kp_id"]:
        score += 5
        reasons.append("exact_kp_match")
    if seed.get("subject") == target["subject"]:
        score += 2
        reasons.append("same_subject")
    if seed.get("bloom_level") == BLOOM_MAP.get(target.get("bloom_level", ""), ""):
        score += 2
        reasons.append("same_bloom_level")
    if seed.get("question_type") == "单选题":
        score += 1
        reasons.append("question_type_match")
    if seed.get("primary_kp_id") in prereq_ids:
        score += 1
        reasons.append("prerequisite_kp_match")
    if not seed.get("images"):
        score += 1
        reasons.append("no_images")
    if tag and seed.get("misconception_tag_id") == tag.get("tag_id"):
        score += 1
        reasons.append("misconception_tag_match")
    return score, reasons


def build_retrieval(
    seeds: list[dict],
    kps: list[dict],
    tags: list[dict],
    prereq_by_target: dict[str, list[str]],
) -> tuple[list[dict], dict[str, list[dict]]]:
    kp_by_id = {row["kp_id"]: row for row in kps}
    tag_by_kp = {row["kp_id"]: row for row in tags}
    candidates = []
    selected_by_target = {}

    for target_id in TARGET_KP_IDS:
        target = kp_by_id[target_id]
        prereq_ids = ancestor_kp_ids(prereq_by_target, target_id, depth=2)
        tag = tag_by_kp.get(target_id)
        scored = []
        for seed in seeds:
            score, reasons = score_seed(seed, target, prereq_ids, tag)
            scored.append((score, seed.get("id", ""), seed, reasons))
        scored.sort(key=lambda item: (-item[0], item[1]))
        selected = scored[:3]
        selected_by_target[target_id] = []

        for rank, (score, _, seed, reasons) in enumerate(selected, start=1):
            candidate = {
                "candidate_id": f"RAG-{target_id}-{rank:03d}",
                "request_id": f"REQ-20261204-{target_id}",
                "target_kp_id": target_id,
                "target_kp_name": target["name"],
                "question_id": seed.get("id", ""),
                "score": score,
                "score_reason": reasons,
                "subject": seed.get("subject", ""),
                "year": seed.get("year", ""),
                "question_type": seed.get("question_type", ""),
                "primary_kp_id": seed.get("primary_kp_id", ""),
                "primary_kp_name": seed.get("primary_kp_name", ""),
                "bloom_level": seed.get("bloom_level", ""),
                "difficulty_level": seed.get("difficulty_level", ""),
                "misconception_tag_id": seed.get("misconception_tag_id", ""),
                "misconception_tag": seed.get("misconception_tag", ""),
                "stem_text": seed.get("stem_text", ""),
                "options": seed.get("options", []),
                "answer": seed.get("answer", ""),
                "explanation_text": seed.get("explanation_text", ""),
                "review_status": "pending_review",
            }
            candidates.append(candidate)
            selected_by_target[target_id].append(candidate)

    return candidates, selected_by_target


SYSTEM_PROMPT = """你是计算机考研408出题助手。你必须根据给定的知识点、认知层级、题型和误解标签生成题目。
要求：
1. 题目必须命中指定知识点。
2. 不得偏离指定课程。
3. 单选题必须有四个选项。
4. 只能有一个正确答案。
5. 干扰项必须符合指定误解标签。
6. 解析必须解释正确答案为什么正确。
7. 解析必须说明每个干扰项为什么错误。
8. 输出必须是合法 JSON。"""


def build_user_prompt(
    subject: str,
    target_names: list[str],
    prereq_names: list[str],
    bloom_level: str,
    question_type: str,
    misconception_tags: list[dict],
    examples: list[dict],
    count: int,
) -> str:
    tag_text = "\n".join(
        f"- {row['tag_id']} | {row['tag_name']} | {row['description']} | {row['wrong_pattern']}"
        for row in misconception_tags
    ) or "- 无"
    example_text = "\n\n".join(
        f"[{row['question_id']}] {row['stem_text']}\n"
        + "\n".join(f"{item['label']}. {item['text']}" for item in row.get("options", []))
        + f"\n答案：{row.get('answer', '')}\n解析：{row.get('explanation_text', '')}"
        for row in examples
    ) or "无"
    return f"""请基于以下信息生成题目：

课程：{subject}

目标知识点：
{chr(10).join(f'- {name}' for name in target_names)}

前置知识点：
{chr(10).join(f'- {name}' for name in prereq_names) or '- 无'}

Bloom 层级：{bloom_level}
题型：{question_type}
生成数量：{count}

指定误解标签：
{tag_text}

参考题目：
{example_text}

请只输出合法 JSON，结构如下：
{{
  "questions": [
    {{
      "question_id": "GEN-408-000001",
      "subject": "{subject}",
      "question_type": "{question_type}",
      "stem": "...",
      "options": [
        {{"label": "A", "text": "..."}},
        {{"label": "B", "text": "..."}},
        {{"label": "C", "text": "..."}},
        {{"label": "D", "text": "..."}}
      ],
      "answer": "A",
      "analysis": "...",
      "primary_kp_id": "...",
      "primary_kp_name": "...",
      "bloom_level": "{bloom_level}",
      "difficulty": 3,
      "difficulty_level": "medium",
      "misconception_tag_id": "...",
      "misconception_tag": "...",
      "generation_status": "candidate",
      "validation_status": "pending",
      "source_type": "kg_rag_generated",
      "request_id": "..."
    }}
  ]
}}"""


EXPECTED_SCHEMA = {
    "type": "object",
    "required": ["questions"],
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "question_id", "subject", "question_type", "stem", "options",
                    "answer", "analysis", "primary_kp_id", "primary_kp_name",
                    "bloom_level", "difficulty", "difficulty_level",
                    "misconception_tag_id", "misconception_tag", "generation_status",
                    "validation_status", "source_type", "request_id",
                ],
            },
        }
    },
}


def build_prompt_packs(
    kps: list[dict],
    tags: list[dict],
    prereq_by_target: dict[str, list[str]],
    selected_by_target: dict[str, list[dict]],
) -> list[dict]:
    kp_by_id = {row["kp_id"]: row for row in kps}
    tag_by_kp = {row["kp_id"]: row for row in tags}
    packs = []

    for target_id in TARGET_KP_IDS:
        target = kp_by_id[target_id]
        prereq_ids = ancestor_kp_ids(prereq_by_target, target_id, depth=2)
        prereq_names = [kp_by_id[item]["name"] for item in prereq_ids if item in kp_by_id]
        tag = tag_by_kp.get(target_id)
        misconception_tags = [tag] if tag else []
        bloom = BLOOM_MAP.get(target.get("bloom_level", ""), "understand")
        examples = selected_by_target.get(target_id, [])
        request_id = f"REQ-20261204-{target_id}"
        user_prompt = build_user_prompt(
            subject=target["subject"],
            target_names=[target["name"]],
            prereq_names=prereq_names,
            bloom_level=bloom,
            question_type="single_choice",
            misconception_tags=misconception_tags,
            examples=examples,
            count=5,
        )
        packs.append({
            "request_id": request_id,
            "subject": target["subject"],
            "target_kp_ids": [target_id],
            "target_kp_names": [target["name"]],
            "prerequisite_kp_ids": prereq_ids,
            "prerequisite_kp_names": prereq_names,
            "bloom_level": bloom,
            "question_type": "single_choice",
            "count": 5,
            "misconception_tag_ids": [row["tag_id"] for row in misconception_tags],
            "misconception_tags": misconception_tags,
            "retrieved_examples": examples,
            "prompt": {
                "system": SYSTEM_PROMPT,
                "user": user_prompt,
            },
            "expected_output_schema": EXPECTED_SCHEMA,
            "generation_status": "not_generated",
            "review_status": "pending_review",
        })

    return packs


def write_contract() -> None:
    CONTRACT_PATH.write_text(
        """# KG-RAG 出题模块契约 v1

## 输入

1. 锁定知识点表：`data/frozen/408/408_knowledge_points_final_v1_locked.jsonl`
2. 误解标签库：`data/frozen/408/misconception_tags/misconception_tags_v2.jsonl`
3. 增强种子题：`data/frozen/408/seed_questions/408_seed_questions_v1_enriched.jsonl`

## 中间输出

1. KG 节点表：`data/frozen/408/kg/408_kg_nodes_v1.csv`
2. KG 依赖边表：`data/frozen/408/kg/408_kg_edges_v1.csv`
3. 检索候选：`data/generated/408/kg_rag_retrieval_candidates_v1.jsonl`
4. Prompt 包：`data/generated/408/kg_rag_prompt_packs_v1.jsonl`

## Prompt 包字段

| 字段 | 说明 |
|---|---|
| `request_id` | 本次生成请求唯一 ID |
| `subject` | 课程名 |
| `target_kp_ids` | 目标知识点 ID |
| `prerequisite_kp_ids` | 前置知识点 ID |
| `bloom_level` | 英文 Bloom 层级 |
| `question_type` | 本周固定为 `single_choice` |
| `count` | 生成数量 |
| `misconception_tag_ids` | 误解标签 ID |
| `retrieved_examples` | top3 相似种子题 |
| `prompt.system` | 系统提示词 |
| `prompt.user` | 用户提示词 |
| `expected_output_schema` | LLM 输出 JSON Schema |

## 出题模型输出

每道题必须包含：

1. `question_id`
2. `subject`
3. `question_type`
4. `stem`
5. `options`
6. `answer`
7. `analysis`
8. `primary_kp_id`
9. `primary_kp_name`
10. `bloom_level`
11. `difficulty`
12. `difficulty_level`
13. `misconception_tag_id`
14. `misconception_tag`
15. `generation_status`
16. `validation_status`
17. `source_type`
18. `request_id`

## 调用方式

邓誉华的 Agent 只需要读取 `kg_rag_prompt_packs_v1.jsonl`，把 `prompt.system` 和 `prompt.user` 传给 LLM，再按 `expected_output_schema` 解析结果。
""",
        encoding="utf-8",
    )


def write_report(node_count: int, edge_count: int, rag_count: int, prompt_count: int) -> None:
    REPORT_PATH.write_text(
        f"""# KG-RAG 构建报告 v1

## 生成时间

2026-12-04

## 数据规模

| 文件 | 数量 |
|---|---:|
| KG 节点 | {node_count} |
| KG 依赖边 | {edge_count} |
| RAG 检索候选 | {rag_count} |
| Prompt 包 | {prompt_count} |

## 检索规则

| 条件 | 分数 |
|---|---:|
| `primary_kp_id` 等于目标知识点 | +5 |
| 课程相同 | +2 |
| Bloom 层级相同 | +2 |
| 单选题 | +1 |
| 命中前置知识点 | +1 |
| 无图片 | +1 |
| 命中误解标签 | +1 |

## 说明

1. KG 依赖边来自锁定知识点表。
2. 误解标签使用 `misconception_tags_v2.jsonl`。
3. 每个目标知识点输出 top3 种子题。
4. 每个目标知识点生成一个 Prompt 包。
5. 所有检索候选和 Prompt 包均标记为 `pending_review`。
""",
        encoding="utf-8",
    )


def style_sheet(ws) -> None:
    header_fill = PatternFill("solid", fgColor="1F4E78")
    warn_fill = PatternFill("solid", fgColor="FFF2CC")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = border
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    ws.row_dimensions[1].height = 32


def write_excel(review_rows: list[dict]) -> Path:
    xlsx = REVIEW_DIR / "今日Prompt包与检索结果复核清单.xlsx"
    response = REVIEW_DIR / "review_response_template.csv"
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)

    frames = {
        "README": pd.DataFrame([
            {"item": "用途", "content": "复核 KG-RAG 检索结果和 14 个 Prompt 包。"},
            {"item": "复核范围", "content": "只复核已生成草稿，不复核未生成题目。"},
            {"item": "状态", "content": "全部为 pending_review。"},
            {"item": "下一步", "content": " approved 后再进入正式出题。"},
        ]),
        "P0_Review": pd.DataFrame(review_rows),
        "RAG_Top3": pd.DataFrame(load_jsonl(RAG_PATH)),
        "Prompt_Packs": pd.DataFrame(load_jsonl(PROMPT_PATH)),
    }

    with pd.ExcelWriter(xlsx, engine="openpyxl") as writer:
        for sheet_name, frame in frames.items():
            frame.to_excel(writer, sheet_name=sheet_name, index=False)
            ws = writer.sheets[sheet_name]
            style_sheet(ws)
            for idx, column in enumerate(frame.columns, start=1):
                values = frame[column].astype(str)
                width = min(max(14, int(values.str.len().max() * 1.2) + 2), 90)
                ws.column_dimensions[get_column_letter(idx)].width = width

    with response.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["review_id", "review_status", "reviewer_note", "correction"])
        writer.writeheader()
        for row in review_rows:
            writer.writerow({
                "review_id": row["review_id"],
                "review_status": "",
                "reviewer_note": "",
                "correction": "",
            })

    return xlsx


def build_review_rows(
    kps: list[dict],
    tags: list[dict],
    prereq_by_target: dict[str, list[str]],
    selected_by_target: dict[str, list[dict]],
) -> list[dict]:
    kp_by_id = {row["kp_id"]: row for row in kps}
    tag_by_kp = {row["kp_id"]: row for row in tags}
    rows = []

    rows.append({
        "review_id": "KG-OUTPUT-001",
        "review_type": "KG构建",
        "priority": "P0",
        "file": f"{NODE_PATH}\n{EDGE_PATH}",
        "object_id": "110_nodes_72_edges",
        "review_content": "KG节点数量、依赖边数量、方向和课程归属是否正确。",
        "context_for_llm": f"node_count={len(kps)}; edge_count=72; relation=prerequisite",
        "llm_action": "生成节点表、依赖边表、循环依赖检查结果。",
        "standard": "1) 节点数=110；2) 边数=72；3) 方向为 source→target；4) 无循环依赖；5) 课程归属正确。",
        "status": "pending_review",
        "reviewer_note": "",
    })

    for target_id in TARGET_KP_IDS:
        kp = kp_by_id[target_id]
        tag = tag_by_kp.get(target_id)
        examples = selected_by_target.get(target_id, [])
        rows.append({
            "review_id": f"RAG-REVIEW-{target_id}",
            "review_type": "RAG检索",
            "priority": "P0",
            "file": str(RAG_PATH),
            "object_id": target_id,
            "review_content": f"{kp['name']} 的 top3 种子题是否适合作为 few-shot。",
            "context_for_llm": "; ".join(f"{row['question_id']}:{row['stem_text'][:60]}" for row in examples),
            "llm_action": "生成 top3 检索候选和检索理由。",
            "standard": "1) 题干与目标知识点相关；2) 无图片；3) 答案解析完整；4) 题型和 Bloom 层级匹配；5) 相关度低时标记 rejected。",
            "status": "pending_review",
            "reviewer_note": "",
        })

        rows.append({
            "review_id": f"PROMPT-REVIEW-{target_id}",
            "review_type": "Prompt包",
            "priority": "P0",
            "file": str(PROMPT_PATH),
            "object_id": f"REQ-20261204-{target_id}",
            "review_content": f"{kp['name']} 的 Prompt 包是否可直接交给 Agent。",
            "context_for_llm": (
                f"target_kp={kp['name']}; "
                f"prereq={','.join(ancestor_kp_ids(prereq_by_target, target_id, 2))}; "
                f"tag={tag['tag_id'] if tag else ''}"
            ),
            "llm_action": "生成 Prompt 包、参考题目、误解标签和 JSON Schema。",
            "standard": "1) 目标知识点正确；2) 前置知识点正确；3) Bloom 正确；4) 题型为 single_choice；5) 误解标签正确；6) 输出 Schema 完整。",
            "status": "pending_review",
            "reviewer_note": "",
        })

    rows.append({
        "review_id": "CONTRACT-SCHEMA-001",
        "review_type": "接口契约",
        "priority": "P0",
        "file": str(CONTRACT_PATH),
        "object_id": "kg_rag_prompt_pack",
        "review_content": "Prompt 包字段和出题模型输出 Schema 是否满足 Agent 调用。",
        "context_for_llm": "module=KG-RAG; downstream=Agent; frontend=Web",
        "llm_action": "生成契约文档、字段表和 JSON Schema。",
        "standard": "1) 字段完整；2) 枚举统一；3) JSON 可解析；4) Agent 可直接调用；5) 输出结构稳定。",
        "status": "pending_review",
        "reviewer_note": "",
    })

    return rows


def main() -> None:
    for path in [KG_DIR, GEN_DIR, DOCS, REVIEW_DIR]:
        path.mkdir(parents=True, exist_ok=True)

    kps = load_jsonl(KP_PATH)
    tags = load_jsonl(TAG_PATH)
    seeds = load_jsonl(SEED_PATH)

    nodes, edges, prereq_by_target = build_kg(kps)

    with NODE_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(nodes[0].keys()))
        writer.writeheader()
        writer.writerows(nodes)

    with EDGE_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(edges[0].keys()))
        writer.writeheader()
        writer.writerows(edges)

    candidates, selected_by_target = build_retrieval(seeds, kps, tags, prereq_by_target)
    prompt_packs = build_prompt_packs(kps, tags, prereq_by_target, selected_by_target)

    write_jsonl(RAG_PATH, candidates)
    write_jsonl(PROMPT_PATH, prompt_packs)
    write_contract()
    write_report(len(nodes), len(edges), len(candidates), len(prompt_packs))

    review_rows = build_review_rows(kps, tags, prereq_by_target, selected_by_target)
    xlsx = write_excel(review_rows)

    print(f"nodes={len(nodes)}")
    print(f"edges={len(edges)}")
    print(f"rag_candidates={len(candidates)}")
    print(f"prompt_packs={len(prompt_packs)}")
    print(REPORT_PATH)
    print(CONTRACT_PATH)
    print(xlsx)


if __name__ == "__main__":
    main()
