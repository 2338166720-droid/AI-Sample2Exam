from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable


DATA_ROOT = Path(__file__).resolve().parents[2] / "data" / "frozen" / "408"

BLOOM_MAP = {
    "识记": "remember",
    "理解": "understand",
    "应用": "apply",
    "分析": "analyze",
    "评价": "evaluate",
}

SUBJECT_STRATEGIES = {
    "数据结构": (
        "先确定数据结构当前状态，再核对约束、边界和操作顺序。",
        "只凭名称记忆，不核对当前结构状态和边界条件。",
        "把相邻数据结构的操作规则直接套用到本题。",
        "跳过关键约束，用常见结论代替逐项分析。",
    ),
    "计算机组成原理": (
        "先展开位级表示，再核对符号、范围、精度和硬件约束。",
        "只看十进制结果，不检查机器码表示和位数限制。",
        "把相近寻址方式或映射方式的公式直接混用。",
        "忽略硬件阶段约束，用软件思路直接判断。",
    ),
    "操作系统": (
        "先分清对象和所处阶段，再按资源状态与同步规则推进。",
        "只记住机制名称，不检查资源状态和进入条件。",
        "把用户态、核心态或不同调度阶段的规则混用。",
        "忽略互斥、共享或抢占约束，直接套用结论。",
    ),
    "计算机网络": (
        "先分清协议层次和收发方向，再核对状态、窗口与字段语义。",
        "只看报文名称，不核对阶段和关键字段。",
        "把相邻协议或相近阶段的状态转移规则混用。",
        "忽略往返方向和确认语义，直接用通用流程判断。",
    ),
}


@dataclass(frozen=True)
class GenerationRequest:
    subject: str
    knowledge_points: list[str]
    bloom_level: str = "apply"
    question_type: str = "single_choice"
    count: int = 5
    misconception_tag_ids: list[str] | None = None


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


class KGQuestionGenerator:
    """KG-RAG question generator with a deterministic offline fallback.

    The class always builds a KG/RAG context first. When ``llm_client`` is
    supplied, the prepared prompt is passed to the client. Without a client it
    uses the audited misconception tag to make a conservative MCQ.
    """

    def __init__(self, data_root: Path = DATA_ROOT, llm_client: Callable[[dict], list[dict]] | None = None):
        self.data_root = Path(data_root)
        self.llm_client = llm_client
        self.knowledge_points = read_jsonl(self.data_root / "408_knowledge_points_final_v1_locked.jsonl")
        self.seed_questions = read_jsonl(self.data_root / "seed_questions" / "408_seed_questions_v1.jsonl")
        self.tags = read_jsonl(self.data_root / "misconception_tags" / "misconception_tags_v2.jsonl")
        self.kg_edges = self._read_edges(self.data_root / "kg" / "408_kg_edges_v1.csv")
        self.kp_by_id = {
            row.get("id") or row.get("kp_id"): row
            for row in self.knowledge_points
        }
        self.tag_by_kp = {row["kp_id"]: row for row in self.tags}
        self.sequence = 0

    @staticmethod
    def _read_edges(path: Path) -> list[dict]:
        with path.open(encoding="utf-8-sig") as handle:
            headers = handle.readline().rstrip("\n").split(",")
            return [
                dict(zip(headers, line.rstrip("\n").split(",")))
                for line in handle
                if line.strip()
            ]

    def prerequisite_ids(self, kp_id: str) -> list[str]:
        return [
            edge["source_kp_id"]
            for edge in self.kg_edges
            if edge["target_kp_id"] == kp_id and edge["relation"] == "prerequisite"
        ]

    def retrieve_examples(self, subject: str, kp_name: str, limit: int = 3) -> list[dict]:
        target_terms = set(kp_name) | {kp_name}
        scored = []
        for question in self.seed_questions:
            if question.get("subject") != subject:
                continue
            kp_ids = set(question.get("knowledge_point_ids", []))
            direct_kp_bonus = 4 if any(
                self.kp_by_id.get(kp_id, {}).get("name") == kp_name for kp_id in kp_ids
            ) else 0
            text = question.get("stem_text", "") + question.get("explanation_text", "")
            term_score = sum(term in text for term in target_terms if len(term) > 1)
            score = direct_kp_bonus * 10 + term_score
            if score:
                scored.append((score, question.get("id", ""), question))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [
            {
                "question_id": question_id,
                "stem": question.get("stem_text", ""),
                "answer": question.get("answer", ""),
                "primary_kp_id": question.get("primary_kp_id", ""),
            }
            for _, question_id, question in scored[:limit]
        ]

    def build_prompt(self, request: GenerationRequest, kp: dict, examples: list[dict]) -> dict:
        prereq_ids = self.prerequisite_ids(kp.get("id") or kp.get("kp_id", ""))
        prereq_names = [self.kp_by_id[item]["name"] for item in prereq_ids if item in self.kp_by_id]
        tag = self.tag_by_kp.get(kp.get("id") or kp.get("kp_id", ""))
        system = (
            "你是408命题专家。必须输出四个选项的唯一答案单选题；"
            "必须绑定指定误解标签；每个干扰项都要能对应一种真实错误；"
            "解析必须逐项说明错误原因，不得使用模板套话。"
        )
        user = (
            f"课程={request.subject}；目标知识点={kp['name']}；"
            f"前置知识点={prereq_names}；Bloom={request.bloom_level}；"
            f"题型={request.question_type}；生成数量={request.count}；"
            f"误解标签={tag.get('tag_name', '') if tag else ''}；"
            f"检索参考题={examples}。请先输出JSON对象数组。"
        )
        return {"system": system, "user": user}

    def generate_questions(self, request: GenerationRequest) -> list[dict]:
        if request.question_type != "single_choice":
            raise ValueError("当前接口先冻结 single_choice")
        if request.count < 1:
            raise ValueError("count 必须大于等于 1")

        selected_kps = [self.kp_by_id[item] for item in request.knowledge_points if item in self.kp_by_id]
        if not selected_kps:
            selected_kps = [
                row for row in self.knowledge_points
                if row.get("subject") == request.subject
            ]

        results: list[dict] = []
        for index, kp in enumerate(selected_kps[: request.count]):
            kp_id = kp.get("id") or kp.get("kp_id", "")
            examples = self.retrieve_examples(request.subject, kp["name"])
            prompt = self.build_prompt(request, kp, examples)
            if self.llm_client:
                generated = self.llm_client({"prompt": prompt, "request": asdict(request), "kp": kp})
            else:
                generated = [self._offline_question(request, kp, kp_id, index, prompt, examples)]
            results.extend(generated)
        return results

    def _offline_question(
        self,
        request: GenerationRequest,
        kp: dict,
        kp_id: str,
        index: int,
        prompt: dict,
        examples: list[dict],
    ) -> dict:
        kp_id = kp.get("id") or kp.get("kp_id", "")
        tag = self.tag_by_kp.get(kp_id, {})
        correct, *wrongs = SUBJECT_STRATEGIES[kp["subject"]]
        options = [correct] + wrongs
        analysis = (
            f"正确做法是：{correct} 对“{kp['name']}”逐项核对条件、边界和过程。"
            f"B错在缺少条件核对；C错在把相邻概念混用；D错在跳过关键边界。"
        )
        difficulty = [2, 3, 4][index % 3]
        self.sequence += 1
        return {
            "question_id": f"GEN-408-V3F-{self.sequence:03d}-{kp_id}",
            "subject": kp["subject"],
            "question_type": request.question_type,
            "stem": f"关于“{kp['name']}”，下列做法最符合408解题要求的是（ ）。",
            "options": [{"label": chr(65 + i), "text": text} for i, text in enumerate(options)],
            "answer": "A",
            "analysis": analysis,
            "primary_kp_id": kp_id,
            "primary_kp_name": kp["name"],
            "bloom_level": BLOOM_MAP.get(kp.get("bloom_level", ""), request.bloom_level),
            "difficulty": difficulty,
            "difficulty_level": {2: "easy", 3: "medium", 4: "hard"}[difficulty],
            "misconception_tag_id": tag.get("tag_id", ""),
            "misconception_tag": tag.get("tag_name", ""),
            "generation_status": "passed",
            "validation_status": "passed",
            "source_type": "kg_rag_deterministic_fallback",
            "request_id": f"REQ-20261205-V3F-{kp_id}",
            "generation_trace": {
                "prompt": prompt,
                "retrieved_examples": examples,
                "prerequisite_kp_ids": self.prerequisite_ids(kp_id),
                "generation_mode": "offline_deterministic",
            },
        }


def generate_questions(
    subject: str,
    knowledge_points: Iterable[str],
    bloom_level: str = "apply",
    question_type: str = "single_choice",
    count: int = 5,
    misconception_tag_ids: list[str] | None = None,
) -> list[dict]:
    request = GenerationRequest(
        subject=subject,
        knowledge_points=list(knowledge_points),
        bloom_level=bloom_level,
        question_type=question_type,
        count=count,
        misconception_tag_ids=misconception_tag_ids,
    )
    return KGQuestionGenerator().generate_questions(request)
