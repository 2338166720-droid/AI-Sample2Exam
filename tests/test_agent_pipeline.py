"""Agent 最小链路联调测试：蓝图 → 适配 → 出题 → 验证 → 结果。

覆盖四个核心场景（对应步骤 6 验收标准）：
1. 正常链路：合法题目逐题验证通过
2. 异常链路：非法题目被验证 Agent 拦截
3. 适配层：蓝图转出题请求参数正确
4. Agent 基类：业务异常自动捕获，链路不崩溃

另附一条全链路（解析 → 校准 → 组卷）冒烟，证明五个 Agent 可串起来跑。
"""
from __future__ import annotations

import json
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.base import BaseAgent
from agent.calibrate_agent import CalibrateAgent
from agent.compose_agent import ComposeAgent
from agent.parse_agent import ParseAgent
from agent.question_agent import QuestionAgent
from agent.validate_agent import ValidateAgent
from core.adapter import BlueprintAdapter
from core.api_models import (
    CalibrateDifficultyRequest,
    ComposePaperRequest,
    ValidateQuestionRequest,
)
from core.schemas import (
    DifficultyLevel,
    ExamBlueprint,
    MCQuestion,
    QuestionType,
)

class FakeLLM:
    """出题 Agent 冒烟测试用假客户端，避免真实网络请求。"""

    def call(self, prompt, system_prompt="", model=None, temperature=None, json_mode=False):
        kp_name = "队列"
        for line in str(prompt).splitlines():
            if line.startswith("目标知识点="):
                kp_name = line.split("=", 1)[1].split("（")[0] or kp_name
                break
        content = json.dumps(
            {
                "stem": f"关于{kp_name}，下列说法正确的是（ ）。",
                "options": [
                    {"label": "A", "text": f"{kp_name}的定义与基本操作符合教材描述"},
                    {"label": "B", "text": f"{kp_name}不允许任何元素访问"},
                    {"label": "C", "text": f"{kp_name}只能存储整数"},
                    {"label": "D", "text": f"{kp_name}与数组完全等价"},
                ],
                "answer": "A",
                "analysis": (
                    f"A 正确：{kp_name}的教材定义为该表述；"
                    f"B 错误：{kp_name}支持元素访问；"
                    f"C 错误：{kp_name}可存储任意类型；"
                    f"D 错误：{kp_name}与数组不等价。"
                ),
                "difficulty": 3,
            },
            ensure_ascii=False,
        )
        return {
            "success": True,
            "content": content,
            "input_tokens": 10,
            "output_tokens": 20,
            "msg": "ok",
        }


def build_blueprint(**overrides) -> ExamBlueprint:
    """构造一个合法模拟蓝图（占比之和均为 1.0，满足模型校验）。"""
    params = dict(
        exam_title="数据结构模拟试卷",
        total_score=100,
        total_question_count=10,
        question_type_ratio={
            QuestionType.MULTIPLE_CHOICE: 0.7,
            QuestionType.PROGRAMMING: 0.3,
        },
        knowledge_scope=["KP-006", "队列", "二叉树遍历"],
        difficulty_distribution={
            DifficultyLevel.EASY: 0.3,
            DifficultyLevel.MEDIUM: 0.5,
            DifficultyLevel.HARD: 0.2,
        },
        time_limit=120,
    )
    params.update(overrides)
    return ExamBlueprint(**params)


# ---------- 1. 解析 Agent（上游入口） ----------
def test_parse_agent_returns_valid_blueprint():
    resp = ParseAgent().run("样例卷纯文本内容（占位）")
    assert resp.success is True
    blueprint = resp.data
    assert isinstance(blueprint, ExamBlueprint)
    assert blueprint.total_score == 100
    assert blueprint.total_question_count == 10
    assert blueprint.knowledge_scope  # 非空


# ---------- 2. 适配层：蓝图 → 出题请求 ----------
def test_adapter_blueprint_to_generate_request():
    blueprint = build_blueprint()
    req = BlueprintAdapter.blueprint_to_generate_req(blueprint, count=25)

    # 题型 / 难度：取占比最高者
    assert req.question_type == QuestionType.MULTIPLE_CHOICE
    assert req.difficulty == DifficultyLevel.MEDIUM
    # 知识点：kp_id / 原始别名 / 规范名统一归一化
    assert req.knowledge_points == ["栈的定义与操作", "队列的定义与操作", "二叉树遍历"]
    # 数量钳制到合法区间 [1, 20]
    assert req.count == 20
    # 未传误解标签时为空
    assert req.misconception_tags is None
    # 蓝图整体透传
    assert req.blueprint_constraint is blueprint


def test_adapter_clamp_misconception_and_fallback():
    blueprint = build_blueprint()

    # 数量钳制下界与非法值兜底
    assert BlueprintAdapter.blueprint_to_generate_req(blueprint, count=0).count == 1
    assert BlueprintAdapter.blueprint_to_generate_req(blueprint, count=-5).count == 1
    assert BlueprintAdapter.blueprint_to_generate_req(blueprint, count=7).count == 7

    # 误解标签：tag_name → tag_id，且去重
    req = BlueprintAdapter.blueprint_to_generate_req(
        blueprint,
        misconception_tags=["栈的定义与操作顺序/边界误判", "MIS-DS-006"],
    )
    assert req.misconception_tags == ["MIS-DS-006"]

    # 知识点完全缺失时，用兜底哨兵保证请求合法非空
    empty = build_blueprint(knowledge_scope=[])
    req_empty = BlueprintAdapter.blueprint_to_generate_req(empty)
    assert req_empty.knowledge_points == ["默认知识点"]


# ---------- 3. 正常链路：合法题逐题验证通过 ----------
def test_pipeline_normal_questions_all_pass():
    blueprint = build_blueprint()
    req = BlueprintAdapter.blueprint_to_generate_req(blueprint, count=3)

    gen_resp = QuestionAgent(llm_client=FakeLLM()).run(req)
    assert gen_resp.success is True
    questions = gen_resp.data
    assert len(questions) == 3

    validate_agent = ValidateAgent()
    for question in questions:
        v_resp = validate_agent.run(ValidateQuestionRequest(question=question))
        assert v_resp.success is True
        report = v_resp.data
        assert report.is_valid is True, f"合法题不应被拦：{report.fail_reasons}"
        assert report.answer_unique is True
        assert report.schema_valid is True
        assert report.confidence_score == 1.0


# ---------- 4. 异常链路：非法题被拦截 ----------
def test_pipeline_invalid_question_blocked():
    # 选项内容重复：能通过 Pydantic 构造，但应被业务规则拦下
    bad_question = MCQuestion(
        stem="以下哪种数据结构是先进先出？",
        options={"A": "队列", "B": "队列", "C": "链表", "D": "树"},
        answer="A",
        knowledge_point="队列",
        analysis="队列的特点是先进先出 FIFO。",
    )
    resp = ValidateAgent().run(ValidateQuestionRequest(question=bad_question))
    assert resp.success is True  # 验证 Agent 本身执行成功
    report = resp.data
    assert report.is_valid is False
    assert report.answer_unique is False
    assert report.fail_reasons  # 失败原因非空
    assert report.confidence_score < 1.0


# ---------- 5. Agent 基类：业务异常自动捕获 ----------
class _ExplodingAgent(BaseAgent):
    agent_name = "test_exploding_agent"

    def _validate_request(self, request_data):
        return request_data

    def _execute(self, validated_req):
        raise RuntimeError("boom")


def test_base_agent_catches_exception():
    resp = _ExplodingAgent().run({"anything": 1})
    assert resp.success is False
    assert resp.data is None
    assert "boom" in resp.msg


# ---------- 6. 全链路冒烟：解析 → 适配 → 出题 → 校准 → 组卷 ----------
def test_full_loop_calibrate_and_compose():
    blueprint = build_blueprint()
    req = BlueprintAdapter.blueprint_to_generate_req(blueprint, count=4)
    questions = QuestionAgent(llm_client=FakeLLM()).run(req).data
    assert len(questions) == 4

    calib_resp = CalibrateAgent().run(
        CalibrateDifficultyRequest(questions=questions)
    )
    assert calib_resp.success is True
    assert len(calib_resp.data) == 4

    compose_resp = ComposeAgent().run(
        ComposePaperRequest(question_pool=questions, blueprint=blueprint)
    )
    assert compose_resp.success is True
    paper = compose_resp.data
    assert paper.total_questions == 4
    assert paper.total_score == blueprint.total_score
