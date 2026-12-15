from typing import List, Optional
from pydantic import BaseModel, Field
from core.schemas import (
    ExamBlueprint, MCQuestion, ValidationReport,
    DifficultyParams, ExamPaper, QuestionType, DifficultyLevel
)


# ========== 通用返回结构（全接口统一） ==========
class BaseResponse(BaseModel):
    success: bool
    data: Optional[object] = None
    msg: str = "ok"
    confidence: Optional[float] = None


# ========== 1. 样例卷解析接口 ==========
class ParseExamRequest(BaseModel):
    exam_text: str = Field(description="样例卷纯文本内容")
    subject: str = Field(default="数据结构", description="学科名称")


class ParseExamResponse(BaseResponse):
    data: Optional[ExamBlueprint] = None


# ========== 2. 题目生成接口 ==========
class GenerateQuestionRequest(BaseModel):
    knowledge_points: List[str] = Field(description="知识点列表")
    question_type: QuestionType = Field(default=QuestionType.MULTIPLE_CHOICE, description="题型")
    difficulty: DifficultyLevel = Field(default=DifficultyLevel.MEDIUM, description="难度")
    count: int = Field(default=5, ge=1, le=20, description="生成数量")
    misconception_tags: Optional[List[str]] = Field(default=None, description="误解标签列表")
    blueprint_constraint: Optional[ExamBlueprint] = Field(default=None, description="试卷蓝图约束")


class GenerateQuestionResponse(BaseResponse):
    data: Optional[List[MCQuestion]] = None


# ========== 3. 题目验证接口 ==========
class ValidateQuestionRequest(BaseModel):
    question: MCQuestion = Field(description="待验证题目")
    # 第三周新增：语义查重的对比题库（可选，向后兼容）
    question_pool: Optional[List[MCQuestion]] = Field(default=None, description="用于语义查重的已有题库")
    # 第四周整改：验证模式
    mode: str = Field(default="new_generation", description="验证模式：frozen_bank_audit / new_generation")
    # 第四周稳定性：结果缓存开关（默认开启，不影响原有业务逻辑）
    use_cache: bool = Field(default=True, description="是否启用结果缓存")


class ValidateQuestionResponse(BaseResponse):
    data: Optional[ValidationReport] = None


# ========== 3.1 编程题验证（第三周新增） ==========
class TestCodeCase(BaseModel):
    input: str = Field(default="", description="标准输入（stdin）")
    expected_output: str = Field(description="期望输出（stdout）")


class ValidateCodeRequest(BaseModel):
    code: str = Field(description="待验证的 Python 代码")
    test_cases: List[TestCodeCase] = Field(description="测试用例列表（input/expected_output）")
    timeout: int = Field(default=3, ge=1, description="单组用例超时（秒）")
    use_cache: bool = Field(default=True, description="是否启用结果缓存")


# ========== 3.2 质量报告（第三周新增） ==========
class QualityReportRequest(BaseModel):
    question: MCQuestion = Field(description="待评估题目")
    question_pool: Optional[List[MCQuestion]] = Field(default=None, description="语义查重对比题库")
    use_cache: bool = Field(default=True, description="是否启用结果缓存")


class BatchQualityReportRequest(BaseModel):
    questions: List[MCQuestion] = Field(description="待评估题目列表")
    use_cache: bool = Field(default=True, description="是否启用结果缓存")


# ========== 4. 难度校准接口 ==========
class CalibrateDifficultyRequest(BaseModel):
    questions: List[MCQuestion] = Field(description="待校准题目列表")
    method: str = Field(default="simulated_student_irt", description="校准方法")
    # 第四周新增（可选）：模拟作答随机种子，固定后实验可复现；缺省时保持原有随机行为
    seed: Optional[int] = Field(default=None, description="模拟作答随机种子（可选）")
    # 第四周稳定性：结果缓存开关（默认开启，不影响原有业务逻辑）
    use_cache: bool = Field(default=True, description="是否启用结果缓存")


class CalibrateDifficultyResponse(BaseResponse):
    data: Optional[List[DifficultyParams]] = None


# ========== 5. 约束组卷接口 ==========
class ComposePaperRequest(BaseModel):
    question_pool: List[MCQuestion] = Field(default_factory=list, description="题目池")
    blueprint: ExamBlueprint = Field(description="试卷蓝图约束")
    # 第四周步骤 D（向后兼容，可选）：固定随机种子便于复现组卷结果
    seed: Optional[int] = Field(default=None, description="随机选题种子（可选，固定后结果可复现）")
    paper_id: Optional[str] = Field(default=None, description="试卷 ID（可选，缺省自动生成）")


class ComposePaperResponse(BaseResponse):
    data: Optional[ExamPaper] = None
