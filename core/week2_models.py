from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator


class ReviewDecision(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"
    RETURN = "return"


class KnowledgePointView(BaseModel):
    kp_id: str
    kp_name: str


class MisconceptionTagView(BaseModel):
    tag_id: str
    tag_name: str


class OptionView(BaseModel):
    label: str
    text: str
    formula_normalized: Optional[bool] = None


class QuestionImageView(BaseModel):
    path: str
    url: str
    usage: Literal["stem", "option", "explanation", "shared_context", "other"]
    media_type: str
    available: bool


class QuestionListItem(BaseModel):
    question_id: str
    year: int
    question_number: int
    question_type: str
    subject: str
    stem_preview: str
    options: List[OptionView] = Field(default_factory=list)
    knowledge_points: List[KnowledgePointView] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    difficulty: Optional[str] = None
    bloom_level: Optional[str] = None
    difficulty_source: Optional[str] = None
    bloom_level_source: Optional[str] = None
    primary_kp_id: Optional[str] = None
    primary_kp_name: Optional[str] = None
    source_type: Optional[str] = None
    generation_status: Optional[str] = None
    validation_status: Optional[str] = None
    is_placeholder: bool = False
    misconception_tags: List[MisconceptionTagView] = Field(default_factory=list)
    seed_priority: Optional[str] = None
    review_status: str
    review_decision: Optional[ReviewDecision] = None
    has_images: bool = False
    image_count: int = 0
    images_available: bool = False
    blind_test: bool = False
    answer_available: bool = True


class QuestionDetail(QuestionListItem):
    stem_text: str
    answer: str
    explanation_text: str
    images: List[str] = Field(default_factory=list)
    image_resources: List[QuestionImageView] = Field(default_factory=list)
    shared_context_id: str = ""
    generation_trace: Optional[Dict[str, Any]] = None
    # P5 新增：标识生成接口返回题目来自 llm / cache / frozen；普通题库详情为 None
    source: Optional[Literal["llm", "cache", "frozen"]] = None


class QuestionPageData(BaseModel):
    items: List[QuestionListItem]
    total: int
    page: int
    page_size: int
    pages: int
    stats: Dict[str, Any] = Field(default_factory=dict)


class QuestionFacets(BaseModel):
    subjects: Dict[str, int]
    question_types: Dict[str, int]
    years: Dict[str, int]
    review_statuses: Dict[str, int]
    validation_statuses: Dict[str, int] = Field(default_factory=dict)
    difficulty_levels: Dict[str, int] = Field(default_factory=dict)
    bloom_levels: Dict[str, int] = Field(default_factory=dict)
    knowledge_points: List[KnowledgePointView]
    misconception_tags: List[MisconceptionTagView] = Field(default_factory=list)


class UploadResult(BaseModel):
    upload_id: str
    original_name: str
    stored_name: str
    size_bytes: int
    content_type: str
    subject: str
    status: Literal["stored", "parse_reserved"]
    message: str


class GenerationConstraints(BaseModel):
    subject: Optional[str] = None
    question_types: List[str] = Field(default_factory=lambda: ["单选题"])
    question_type_counts: Optional[Dict[str, int]] = None
    knowledge_points: List[str] = Field(default_factory=list)
    knowledge_points_by_type: Optional[Dict[str, List[str]]] = None
    difficulty: Optional[Literal["easy", "medium", "hard"]] = None
    misconception_tag_ids: List[str] = Field(default_factory=list)
    year_from: int = Field(default=2009, ge=2009, le=2026)
    year_to: int = Field(default=2025, ge=2009, le=2026)
    count: int = Field(default=5, ge=1, le=40)
    include_blind_test: bool = False
    include_fallback: bool = False
    seed: Optional[int] = None
    # v5 主链路追溯字段（可选）
    upload_id: Optional[str] = None
    analysis_id: Optional[str] = None
    # v5 前端状态字段兼容：若前端只传 selected_kp_ids，则映射为 knowledge_points
    selected_kp_ids: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_year_range(self):
        if self.year_from > self.year_to:
            raise ValueError("year_from 不能大于 year_to")
        return self


class GenerationResult(BaseModel):
    job_id: str
    status: Literal["completed", "failed"]
    mode: str
    requested: GenerationConstraints
    question_ids: List[str]
    items: List[QuestionDetail]
    selected_count: int
    retrieval_mode: str = "none"
    retrieval_query: str = ""
    note: str
    created_at: str
    # P5 三级兜底来源：llm / cache / frozen；失败时为 None
    source: Optional[Literal["llm", "cache", "frozen"]] = None
    # v5 主链路追溯字段（可选）
    upload_id: Optional[str] = None
    analysis_id: Optional[str] = None


class KnowledgePointDistributionItem(BaseModel):
    kp_id: str
    kp_name: str
    question_count: int
    ratio: float
    question_numbers: List[int] = Field(default_factory=list)


class ExamAnalysisData(BaseModel):
    """v5 样卷分析结果（POST analyze / GET analysis 共用）。"""

    upload_id: str
    analysis_id: str
    status: Literal["completed", "failed"] = "completed"
    question_count: int = 0
    question_type_distribution: Dict[str, int] = Field(default_factory=dict)
    knowledge_point_distribution: List[KnowledgePointDistributionItem] = Field(
        default_factory=list
    )
    knowledge_point_distribution_by_type: Dict[
        str, List[KnowledgePointDistributionItem]
    ] = Field(default_factory=dict)
    difficulty_distribution: Dict[str, int] = Field(default_factory=dict)
    style_summary: str = ""
    kp_candidates: List[KnowledgePointDistributionItem] = Field(default_factory=list)
    kp_candidates_by_type: Dict[str, List[KnowledgePointDistributionItem]] = Field(
        default_factory=dict
    )
    subject: Optional[str] = None
    created_at: Optional[str] = None


class GenerationReviewRequest(BaseModel):
    question_id: str
    decision: str = Field(description="审核决定：approve 或 reject")
    reason_code: Optional[str] = None
    comment: Optional[str] = Field(default=None, max_length=2000)
    reviewer: str = Field(default="", max_length=80)


class GenerationReviewRecord(BaseModel):
    review_id: str
    job_id: str
    question_id: str
    decision: Literal["approve", "reject"]
    reason_code: Optional[str] = None
    comment: Optional[str] = None
    reviewer: str
    created_at: str


class ReviewCreateRequest(BaseModel):
    decision: ReviewDecision
    reason_code: Optional[str] = None
    comment: Optional[str] = Field(default=None, max_length=2000)
    reviewer: str = Field(default="teacher", max_length=80)


class ReviewRecord(BaseModel):
    review_id: str
    question_id: str
    decision: ReviewDecision
    reason_code: Optional[str] = None
    comment: Optional[str] = None
    reviewer: str
    created_at: str


class ComposeParameters(BaseModel):
    blueprint_id: Optional[str] = None
    paper_title: str = "408 个性化模考卷"
    total_score: int = Field(default=150, ge=10, le=300)
    question_count: int = Field(default=47, ge=1, le=100)
    subject_ratios: Dict[str, float] = Field(
        default_factory=lambda: {
            "数据结构": 0.25,
            "计算机组成原理": 0.25,
            "操作系统": 0.25,
            "计算机网络": 0.25,
        }
    )
    question_type_ratios: Dict[str, float] = Field(
        default_factory=lambda: {"单选题": 0.85, "综合应用题": 0.15}
    )
    difficulty_distribution: Dict[str, float] = Field(
        default_factory=lambda: {"easy": 0.30, "medium": 0.50, "hard": 0.20}
    )
    knowledge_point_ids: List[str] = Field(default_factory=list)
    year_from: int = Field(default=2009, ge=2009, le=2026)
    year_to: int = Field(default=2025, ge=2009, le=2026)
    ratio_basis: Literal["question_count", "score"] = "question_count"
    score_per_type: Dict[str, float] = Field(
        default_factory=lambda: {"单选题": 2, "综合应用题": 10}
    )
    time_limit: int = Field(default=180, ge=10, le=600)
    include_blind_test: bool = False
    include_fallback: bool = False
    personalization_weights: Dict[str, float] = Field(default_factory=dict)
    only_approved: bool = False
    question_pool_ids: List[str] = Field(default_factory=list)
    use_irt_calibration: bool = True
    seed: Optional[int] = None

    @model_validator(mode="after")
    def check_constraints(self):
        if self.year_from > self.year_to:
            raise ValueError("year_from 不能大于 year_to")
        for name, ratios in (
            ("subject_ratios", self.subject_ratios),
            ("question_type_ratios", self.question_type_ratios),
            ("difficulty_distribution", self.difficulty_distribution),
        ):
            if ratios and abs(sum(ratios.values()) - 1.0) > 0.02:
                raise ValueError(f"{name} 之和必须约等于 1.0")
        return self


class ConstraintCheck(BaseModel):
    name: str
    expected: Any
    actual: Any
    passed: bool
    message: str


class ComposeResult(BaseModel):
    paper_id: str
    paper_title: str
    total_score_requested: int
    total_score_actual: float
    question_count_requested: int
    question_count_actual: int
    selected_items: List[QuestionListItem]
    actual_subject_distribution: Dict[str, int]
    actual_type_distribution: Dict[str, int]
    knowledge_coverage: List[str]
    coverage_rate: float
    personalization_weights: Dict[str, float] = Field(default_factory=dict)
    pool_restriction: Optional[str] = None
    irt_difficulty_distribution: Dict[str, int] = Field(default_factory=dict)
    calibration_methods: List[str] = Field(default_factory=list)
    constraint_report: List[ConstraintCheck]
    notes: List[str]
    created_at: str
    generation_job_id: Optional[str] = None
    generation_job_ids: List[str] = Field(default_factory=list)
    upload_id: Optional[str] = None
    analysis_id: Optional[str] = None


class ExportRequest(BaseModel):
    paper_id: str
    format: Literal["pdf", "docx", "json"] = "pdf"
    include_answers: bool = False
    include_rubric: bool = False


class PaperOrderRequest(BaseModel):
    order_mode: Literal["sample_structure", "custom"] = "custom"
    question_order: List[str] = Field(default_factory=list)


class ExportReservation(BaseModel):
    export_id: str
    paper_id: str
    status: Literal["reserved"]
    format: str
    include_answers: bool
    include_rubric: bool
    accepted_formats: List[str]
    message: str


class ExportArtifact(BaseModel):
    export_id: str
    paper_id: str
    format: Literal["docx", "json"]
    filename: str
    media_type: str
    size_bytes: int
    created_at: str


class BlindReviewCreateRequest(BaseModel):
    paper_id: str
    reviewer_alias: str = Field(min_length=1, max_length=80)
    familiarity: Literal["very_familiar", "familiar", "general", "limited"] = "general"
    structure_similarity: int = Field(ge=1, le=5)
    clarity: int = Field(ge=1, le=5)
    difficulty_fit: int = Field(ge=1, le=5)
    item_quality: int = Field(ge=1, le=5)
    overall_acceptance: int = Field(ge=1, le=5)
    recommendation: Literal["accept", "revise", "reject"]
    comment: Optional[str] = Field(default=None, max_length=2000)


class BlindReviewRecord(BlindReviewCreateRequest):
    review_id: str
    created_at: str


class BlindReviewSummaryData(BaseModel):
    total: int
    recommendation_distribution: Dict[str, int] = Field(default_factory=dict)
    mean_structure_similarity: Optional[float] = None
    mean_clarity: Optional[float] = None
    mean_difficulty_fit: Optional[float] = None
    mean_item_quality: Optional[float] = None
    mean_overall_acceptance: Optional[float] = None


class CachePrewarmRequest(BaseModel):
    paper_id: Optional[str] = None
    limit: int = Field(default=10, ge=1, le=30)


class BlueprintListItem(BaseModel):
    blueprint_id: str
    scope: str
    subject: Optional[str] = None
    year: Optional[int] = None
    question_count: int
    question_type_counts: Dict[str, int]
    exam_blueprint: Dict[str, Any]


class RagSearchResult(BaseModel):
    score: float
    question_id: str
    subject: str
    primary_kp_id: str
    primary_kp_name: str
    difficulty_level: str
    bloom_level: str
    misconception_tag_id: str
    misconception_tag: str
    stem_text: str


class RagSearchData(BaseModel):
    query: str
    mode: str
    results: List[RagSearchResult]


class PersonalizedPracticeRequest(BaseModel):
    student_id: str = Field(default="demo-student", max_length=80)
    paper_title: str = "408 薄弱知识点个性化练习"
    question_count: int = Field(default=10, ge=1, le=100)
    total_score: int = Field(default=20, ge=1, le=300)
    time_limit: int = Field(default=30, ge=5, le=120)
    weak_knowledge_weights: Dict[str, float] = Field(default_factory=dict)
    subject: Optional[str] = None
    only_approved: bool = False
    include_blind_test: bool = False
    include_fallback: bool = False
    seed: Optional[int] = None
    score_per_type: Dict[str, float] = Field(default_factory=dict)
    generation_job_id: Optional[str] = None
    generation_job_ids: List[str] = Field(default_factory=list)


class MetricsDashboardData(BaseModel):
    question_total: int
    seed_question_total: int
    misconception_tag_total: int
    blueprint_total: int
    pending_review_total: int
    reviewed_total: int
    approval_rate: Optional[float] = None
    validation_run_total: int
    validation_pass_rate: Optional[float] = None
    generation_job_total: int
    composed_paper_total: int
    image_gap_total: int
    quality_report_total: int = 0
    quality_status_distribution: Dict[str, int] = Field(default_factory=dict)
    mean_combined_confidence: Optional[float] = None
    fail_category_distribution: Dict[str, int] = Field(default_factory=dict)
    warning_count: int = 0
    notice_count: int = 0
    placeholder_count: int = 0
    export_total: int = 0
    blind_review_total: int = 0
    blind_review_summary: Optional[BlindReviewSummaryData] = None
    latest_paper: Optional[Dict[str, Any]] = None


class QuestionBankMetricsData(BaseModel):
    version: str
    source_dataset: str
    total_questions: int
    generated_questions: int
    seed_questions: int
    validation_pass_rate: float
    generation_request_success_rate: float
    knowledge_point_coverage: int
    difficulty_distribution: Dict[str, int]
    subject_distribution: Dict[str, int]
    bloom_distribution: Dict[str, int]
    answer_distribution: Dict[str, int]
    source_distribution: Dict[str, int]
    unclassified_counts: Dict[str, int]
    avg_analysis_length: float
    min_analysis_length: int
    max_analysis_length: int
    source_type_distribution: Dict[str, int] = Field(default_factory=dict)
    question_type_distribution: Dict[str, int] = Field(default_factory=dict)
    knowledge_point_counts: List[Dict[str, Any]] = Field(default_factory=list)
    warning_count: int = 0
    notice_count: int = 0
    placeholder_count: int = 0
