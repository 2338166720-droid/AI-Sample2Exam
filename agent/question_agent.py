"""出题 Agent：按知识点 / 难度 / 误解标签调用真实 LLM 生成标准化选择题。

第四周步骤 B 升级：
1. 接入 `utils.llm_client.LLMClient`（JSON 模式），按知识点、难度、题量出题；
2. 每道题生成完整轨迹（Prompt 原文、原始返回、Token、耗时、校验结果），
   可选异步追加落盘到 `trace_path`；
3. 输出严格对齐 `MCQuestion` 统一 Schema，并调用 `ValidateAgent` 做结构化校验；
4. 并发受控（默认 4 路），单题失败只影响该题，不拖垮整批。
"""
from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from agent.base import BaseAgent
from agent.validate_agent import ValidateAgent
from core.api_models import GenerateQuestionRequest, ValidateQuestionRequest
from core.schemas import BloomLevel, DifficultyLevel, MCQuestion, QuestionType
from utils.logger import get_request_id, logger, new_request_id, request_context

DATA_ROOT = Path(__file__).resolve().parents[1] / "data" / "frozen" / "408"

DIFFICULTY_VALUE = {
    DifficultyLevel.EASY: 2,
    DifficultyLevel.MEDIUM: 3,
    DifficultyLevel.HARD: 4,
}
BLOOM_MAP = {
    "识记": BloomLevel.REMEMBER,
    "理解": BloomLevel.UNDERSTAND,
    "应用": BloomLevel.APPLY,
    "分析": BloomLevel.ANALYZE,
    "评价": BloomLevel.EVALUATE,
    "创造": BloomLevel.CREATE,
}

SYSTEM_PROMPT = (
    "你是408命题专家。输出严格符合给定 JSON 结构的唯一答案单选题。"
    "硬性要求："
    "1) 必须输出 A/B/C/D 四个选项，四个选项内容必须互不相同（去除空白/大小写后也不得相同），"
    "答案唯一且落在 A/B/C/D；"
    "2) 必须绑定给定的知识点与误解标签，不得虚构 ID；"
    "3) 每个干扰项都要对应一种真实可发生的错误，解析必须逐项说明 A/B/C/D 的正误原因，"
    "不得使用『核心条件与边界』『按规则逐步核对』等模板套话；"
    "4) 不得依赖图片，题干与解析不得出现 上图/下图/如图/配图 等引用；"
    "5) 不得直接复用检索参考题的题干；"
    "6) 正确答案放在指定位置；"
    "7) 四个选项的文本长度应尽量接近，正确选项不得明显长于其他选项；"
    "8) 不得用选项长度暗示答案：正确选项不得成为四个选项中唯一最长的一项（允许并列）；"
    "9) 不得跨知识点出题：题干与选项必须落在目标知识点的考查范围内，"
    "不得把相邻知识点的内容当作目标知识点来考。"
    "例如目标为『计算机网络体系结构』时，应考分层模型、协议栈、层间接口等，"
    "不得考 DNS/HTTP/FTP/SMTP 等具体应用层协议；"
    "目标为『应用层协议』时，应考具体协议，不得只考 OSI 分层模型。"
    "只输出 JSON 对象，不要输出 Markdown 代码块或额外解释。"
)

USER_TEMPLATE = (
    "课程={subject}\n"
    "目标知识点={kp_name}（{kp_id}）\n"
    "Bloom={bloom_level}\n"
    "难度={difficulty_level}（difficulty={difficulty_value}）\n"
    "题型=single_choice\n"
    "生成数量=1\n"
    "误解标签={tag_name}（{tag_id}）\n"
    "误解标签说明={tag_description}\n"
    "典型错误模式={tag_wrong_pattern}\n"
    "本题正确答案位置={answer_target}\n"
    "检索参考题={retrieved_examples}\n"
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


class QuestionAgent(BaseAgent):
    """出题 Agent：真实 LLM 生成 + 生成轨迹落盘。

    输入：GenerateQuestionRequest
    输出：list[MCQuestion]（校验通过的题目；单题失败只跳过该题）
    """

    agent_name = "question_agent"
    # 单题约 30~90s；默认 4 路并发，批量 20 题约 5 轮
    DEFAULT_TIMEOUT = 600.0
    DEFAULT_WORKERS = 4

    def __init__(
        self,
        llm_client: Any = None,
        trace_path: Optional[str] = None,
        workers: int = DEFAULT_WORKERS,
    ):
        self._llm_client = llm_client
        self.trace_path = trace_path
        self.workers = max(1, int(workers))
        self.last_traces: List[Dict[str, Any]] = []
        self._trace_threads: List[threading.Thread] = []
        self._kp_rows: Optional[List[dict]] = None
        self._tag_by_kp: Optional[Dict[str, dict]] = None

    # ---------- 入参校验 ----------
    def _validate_request(self, request_data: Any) -> GenerateQuestionRequest:
        if isinstance(request_data, GenerateQuestionRequest):
            return request_data
        if isinstance(request_data, dict):
            return GenerateQuestionRequest(**request_data)
        raise ValueError(
            f"[{self.agent_name}] 入参类型错误，期望 dict/GenerateQuestionRequest，"
            f"实际为 {type(request_data).__name__}"
        )

    # ---------- 参考资料 ----------
    def _load_reference(self) -> None:
        if self._kp_rows is not None:
            return
        kp_path = DATA_ROOT / "408_knowledge_points_final_v1_locked.jsonl"
        tag_path = DATA_ROOT / "misconception_tags" / "misconception_tags_v2.jsonl"
        try:
            self._kp_rows = [
                json.loads(line)
                for line in kp_path.read_text(encoding="utf-8-sig").splitlines()
                if line.strip()
            ]
        except Exception as exc:  # 参考资料缺失时退化为按用户传入字符串出题
            logger.warning(f"[{self.agent_name}] 知识点锁定表读取失败：{exc}")
            self._kp_rows = []
        try:
            tags = [
                json.loads(line)
                for line in tag_path.read_text(encoding="utf-8-sig").splitlines()
                if line.strip()
            ]
            self._tag_by_kp = {
                str(tag.get("kp_id")): tag for tag in tags if tag.get("kp_id")
            }
        except Exception as exc:
            logger.warning(f"[{self.agent_name}] 误解标签表读取失败：{exc}")
            self._tag_by_kp = {}

    def _resolve_kp(self, name_or_id: str) -> dict:
        assert self._kp_rows is not None
        for row in self._kp_rows:
            if name_or_id in {str(row.get("id")), str(row.get("name"))}:
                return row
        return {"id": "", "name": name_or_id, "subject": ""}

    def _resolve_tag(self, req: GenerateQuestionRequest, kp_id: str) -> Optional[dict]:
        candidates = list((self._tag_by_kp or {}).values())
        if req.misconception_tags:
            wanted = set(req.misconception_tags)
            for tag in candidates:
                if wanted & {str(tag.get("tag_id")), str(tag.get("tag_name"))}:
                    return tag
        return (self._tag_by_kp or {}).get(kp_id)

    # ---------- Prompt ----------
    def _build_prompt(
        self,
        req: GenerateQuestionRequest,
        kp: dict,
        tag: Optional[dict],
        answer_target: str,
        index: int,
    ) -> Dict[str, str]:
        kp_id = str(kp.get("id") or kp.get("kp_id") or "")
        bloom_raw = str(kp.get("bloom_level") or "")
        user = USER_TEMPLATE.format(
            subject=str(kp.get("subject") or ""),
            kp_name=str(kp.get("name") or ""),
            kp_id=kp_id,
            bloom_level=BLOOM_MAP.get(bloom_raw, BloomLevel.UNDERSTAND).value,
            difficulty_level=req.difficulty.value,
            difficulty_value=DIFFICULTY_VALUE.get(req.difficulty, 3),
            tag_name=str((tag or {}).get("tag_name") or ""),
            tag_id=str((tag or {}).get("tag_id") or ""),
            tag_description=str((tag or {}).get("description") or ""),
            tag_wrong_pattern=str((tag or {}).get("wrong_pattern") or ""),
            answer_target=answer_target,
            retrieved_examples="无",
        )
        return {"system": SYSTEM_PROMPT, "user": user}

    # ---------- 生成单题 ----------
    @staticmethod
    def _parse_item(content: str) -> Optional[dict]:
        text = str(content or "").strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].strip().startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip().startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            return None
        if isinstance(data, list):
            data = data[0] if data else None
        return data if isinstance(data, dict) else None

    def _to_question(
        self,
        item: dict,
        req: GenerateQuestionRequest,
        kp: dict,
        tag: Optional[dict],
        index: int,
        request_id: str,
    ) -> Optional[MCQuestion]:
        stem = str(item.get("stem") or item.get("stem_text") or "").strip()
        options_raw = item.get("options")
        options: Dict[str, str] = {}
        if isinstance(options_raw, dict):
            options = {str(k).strip().upper(): str(v).strip() for k, v in options_raw.items()}
        elif isinstance(options_raw, list):
            for option in options_raw:
                if isinstance(option, dict) and option.get("label"):
                    options[str(option["label"]).strip().upper()] = str(
                        option.get("text") or ""
                    ).strip()
        answer = str(item.get("answer") or "").strip().upper()
        analysis = str(
            item.get("analysis") or item.get("explanation_text") or ""
        ).strip()
        if (
            not stem
            or set(options) != {"A", "B", "C", "D"}
            or any(not text for text in options.values())
            or len({text.strip().lower() for text in options.values()}) != 4
            or answer not in options
            or not analysis
        ):
            return None

        # 难度以请求约束为准（LLM 返回的 difficulty 仅作参考，不覆盖调用方设定）
        difficulty = req.difficulty

        bloom_raw = str(kp.get("bloom_level") or "")
        bloom_level = BLOOM_MAP.get(bloom_raw, BloomLevel.UNDERSTAND)

        kp_id = str(
            kp.get("id")
            or kp.get("kp_id")
            or item.get("primary_kp_id")
            or ""
        )
        kp_name = str(
            kp.get("name")
            or kp.get("kp_name")
            or item.get("primary_kp_name")
            or ""
        )
        subject = str(
            kp.get("subject")
            or item.get("subject")
            or ""
        )
        rid_slug = re.sub(r"[^A-Za-z0-9]+", "", request_id)[-10:] or "RUN"
        try:
            return MCQuestion(
                question_id=f"GEN-408-LLM-{rid_slug}-{index + 1:03d}",
                question_type=req.question_type,
                stem=stem,
                options=options,
                answer=answer,
                knowledge_point=kp_name,
                difficulty=difficulty,
                bloom_level=bloom_level,
                misconception_tag=str(
                    item.get("misconception_tag")
                    or (tag or {}).get("tag_name")
                    or ""
                )
                or None,
                analysis=analysis,
                source="llm_live",
                primary_kp_id=kp_id,
                misconception_tag_id=str(
                    item.get("misconception_tag_id")
                    or (tag or {}).get("tag_id")
                    or ""
                )
                or None,
                subject=subject,
                # P4 口径：source_type 保持 kg_rag_generated，不使用 llm_generated 枚举
                generation_status="llm_live",
                validation_status="pending",
                source_type="kg_rag_generated",
                generation_trace={"prompt_version": "v1", "request_id": request_id},
            )
        except Exception as exc:
            logger.warning(f"[{self.agent_name}] MCQuestion 校验失败：{exc}")
            return None

    def _generate_one(
        self,
        req: GenerateQuestionRequest,
        kp: dict,
        tag: Optional[dict],
        index: int,
        request_id: str,
    ) -> Tuple[Optional[MCQuestion], Dict[str, Any]]:
        answer_target = "ABCD"[index % 4]
        prompt = self._build_prompt(req, kp, tag, answer_target, index)
        trace: Dict[str, Any] = {
            "question_index": index,
            "request_id": request_id,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "knowledge_point": kp.get("name"),
            "primary_kp_id": kp.get("id") or kp.get("kp_id"),
            "difficulty": req.difficulty.value,
            "answer_target": answer_target,
            "prompt": prompt,
            "raw_response": "",
            "tokens": {"input": 0, "output": 0},
            "elapsed_seconds": 0.0,
            "success": False,
            "error": None,
            "validation": None,
        }
        started = time.perf_counter()
        try:
            response = self._llm_client.call(
                prompt=prompt["user"],
                system_prompt=prompt["system"],
                json_mode=True,
            )
        except Exception as exc:
            trace["elapsed_seconds"] = round(time.perf_counter() - started, 2)
            trace["error"] = f"LLM 调用异常：{exc}"
            return None, trace

        trace["elapsed_seconds"] = round(time.perf_counter() - started, 2)
        trace["raw_response"] = response.get("content", "")
        trace["tokens"] = {
            "input": response.get("input_tokens", 0),
            "output": response.get("output_tokens", 0),
        }
        if not response.get("success"):
            trace["error"] = response.get("msg") or "LLM 调用失败"
            return None, trace

        item = self._parse_item(trace["raw_response"])
        if item is None:
            trace["error"] = "返回内容不是合法 JSON 对象"
            return None, trace
        question = self._to_question(item, req, kp, tag, index, request_id)
        if question is None:
            trace["error"] = "结构校验失败（题干/选项/答案/解析不完整）"
            return None, trace

        validation = ValidateAgent().run(
            ValidateQuestionRequest(question=question, mode="new_generation")
        )
        if not validation.success or validation.data is None:
            trace["error"] = f"验证 Agent 失败：{validation.msg}"
            return question, trace

        report = validation.data
        question.validation_status = "valid" if report.is_valid else "invalid"
        trace["success"] = True
        trace["final_question_id"] = question.question_id
        if not report.is_valid:
            trace["error"] = "自动验证未通过：" + "；".join(report.fail_reasons)
        trace["validation"] = {
            "is_valid": report.is_valid,
            "validation_status": report.validation_status,
            "fail_reasons": report.fail_reasons,
            "warnings": report.warnings,
            "notices": report.notices,
            "knowledge_match_score": report.knowledge_match_score,
            "semantic_similarity_score": report.semantic_similarity_score,
            "confidence_score": report.confidence_score,
        }
        return question, trace

    # ---------- 轨迹落盘 ----------
    def _save_traces(self, traces: List[Dict[str, Any]]) -> None:
        if not self.trace_path or not traces:
            return
        path = Path(self.trace_path)
        snapshot = [dict(trace) for trace in traces]

        def _writer() -> None:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as handle:
                    for trace in snapshot:
                        handle.write(json.dumps(trace, ensure_ascii=False) + "\n")
            except Exception as exc:  # 轨迹落盘失败不影响主流程
                logger.warning(f"[{self.agent_name}] 轨迹落盘失败：{exc}")

        thread = threading.Thread(target=_writer, daemon=True)
        thread.start()
        self._trace_threads.append(thread)

    def flush_traces(self, timeout: float = 30.0) -> None:
        """等待异步轨迹写完（批量脚本退出前调用）。"""
        for thread in self._trace_threads:
            thread.join(timeout)
        self._trace_threads.clear()

    def generate_single(
        self,
        knowledge_point: str,
        difficulty: DifficultyLevel,
        answer_target: str = "A",
        request_id: Optional[str] = None,
        question_index: Optional[int] = None,
    ) -> Tuple[Optional[MCQuestion], Dict[str, Any]]:
        """单题定向重生成（供批量脚本做答案均衡 / 查重重试）。

        与 ``run`` 共用 Prompt、Schema 校验与轨迹结构，但不经过 BaseAgent 的
        批量超时包装，便于脚本按题精确控制重试。
        """
        self._load_reference()
        if self._llm_client is None:
            from utils.llm_client import LLMClient

            self._llm_client = LLMClient()
        req = GenerateQuestionRequest(
            knowledge_points=[knowledge_point],
            question_type=QuestionType.SINGLE_CHOICE,
            difficulty=difficulty,
            count=1,
        )
        kp = self._resolve_kp(knowledge_point)
        tag = self._resolve_tag(req, str(kp.get("id") or kp.get("kp_id") or ""))
        target = answer_target if answer_target in {"A", "B", "C", "D"} else "A"
        index = (
            int(question_index)
            if question_index is not None
            else "ABCD".index(target)
        )
        rid = request_id or new_request_id(self.agent_name)
        with request_context(rid):
            return self._generate_one(req, kp, tag, index, rid)

    # ---------- 主流程 ----------
    def _execute(self, req: GenerateQuestionRequest) -> List[MCQuestion]:
        self._load_reference()
        if self._llm_client is None:
            from utils.llm_client import LLMClient

            self._llm_client = LLMClient()
        kp_names = req.knowledge_points or [
            str(row.get("name")) for row in (self._kp_rows or [])[: req.count]
        ]
        if not kp_names:
            raise ValueError("知识点列表为空，且锁定表不可用，无法出题")
        plans = [
            (self._resolve_kp(kp_names[index % len(kp_names)]), index)
            for index in range(req.count)
        ]
        logger.info(
            f"[{self.agent_name}] 开始真实 LLM 出题：知识点={len(set(kp_names))} 个，"
            f"数量={req.count}，难度={req.difficulty.value}，并发={self.workers}"
        )

        results: List[Tuple[int, Optional[MCQuestion], Dict[str, Any]]] = []
        request_id = get_request_id()
        with ThreadPoolExecutor(max_workers=min(self.workers, len(plans))) as executor:
            future_map = {
                executor.submit(
                    self._generate_one,
                    req,
                    kp,
                    self._resolve_tag(
                        req, str(kp.get("id") or kp.get("kp_id") or "")
                    ),
                    index,
                    request_id,
                ): index
                for kp, index in plans
            }
            for future in as_completed(future_map):
                index = future_map[future]
                try:
                    question, trace = future.result()
                except Exception as exc:  # 单题异常不影响整批
                    logger.warning(f"[{self.agent_name}] 单题生成异常：{exc}")
                    question, trace = None, {
                        "question_index": index,
                        "request_id": request_id,
                        "success": False,
                        "error": str(exc),
                    }
                results.append((index, question, trace))

        results.sort(key=lambda item: item[0])
        questions = [question for _, question, _ in results if question is not None]
        traces = [trace for _, _, trace in results]
        self.last_traces = traces
        self._save_traces(traces)

        failed = len(traces) - len(questions)
        logger.info(
            f"[{self.agent_name}] 出题完成：成功 {len(questions)}/{len(traces)}，"
            f"失败 {failed}，轨迹条数 {len(traces)}"
        )
        return questions
