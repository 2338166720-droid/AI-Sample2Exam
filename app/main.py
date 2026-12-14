from __future__ import annotations

import csv
import json
import sys
import uuid
from io import StringIO
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from app.question_bank import question_bank, utc_now
from app.question_metrics import question_metrics
from app.generated_question_bank import generated_question_bank
from app.blueprint_service import blueprint_service
from app.rag_service import rag_search
from app.runtime_store import RuntimeStore
from core.api_models import (
    BaseResponse,
    BatchQualityReportRequest,
    CalibrateDifficultyRequest,
    CalibrateDifficultyResponse,
    ComposePaperRequest,
    ComposePaperResponse,
    GenerateQuestionRequest,
    GenerateQuestionResponse,
    ParseExamRequest,
    ParseExamResponse,
    QualityReportRequest,
    ValidateQuestionRequest,
    ValidateQuestionResponse,
)
from core.quality_pipeline import QualityPipeline
from core.metrics import ExperimentMetrics
from core.schemas import MCQuestion, QuestionType, ValidationReport
from core.week2_models import (
    BlindReviewSummaryData,
    ComposeParameters,
    ExportRequest,
    ExportReservation,
    GenerationConstraints,
    GenerationResult,
    MetricsDashboardData,
    QuestionPageData,
    RagSearchData,
    ReviewCreateRequest,
    ReviewRecord,
    UploadResult,
)
from utils.logger import logger, new_request_id, request_context

from agent.calibrate_agent import CalibrateAgent
from agent.compose_agent import ComposeAgent
from agent.parse_agent import ParseAgent
from agent.question_agent import QuestionAgent
from agent.validate_agent import ValidateAgent


app = FastAPI(
    title="AI-Sample2Exam 自动出题系统 API",
    description="样例卷驱动的可验证自动出题与个性化模考系统接口契约",
    version="0.2.0-week2",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """为每个请求生成/继承请求 ID，写入日志上下文与响应头，并兜底未处理异常。"""
    rid = request.headers.get("X-Request-ID") or new_request_id("api")
    with request_context(rid):
        try:
            response = await call_next(request)
        except Exception as exc:  # 任意未处理异常 → 标准化失败响应，不向外抛 500
            logger.exception(f"[api] 未处理异常: {exc}")
            response = JSONResponse(
                status_code=200,
                content={
                    "success": False,
                    "data": None,
                    "msg": f"服务内部错误：{exc}（request_id={rid}）",
                    "confidence": None,
                },
            )
        response.headers["X-Request-ID"] = rid
        return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """全局异常处理器：统一返回 BaseResponse 结构，便于前端稳定解析。"""
    rid = request.headers.get("X-Request-ID") or "-"
    logger.exception(f"[api] 全局异常: {exc}")
    return JSONResponse(
        status_code=200,
        content={
            "success": False,
            "data": None,
            "msg": f"服务内部错误：{exc}（request_id={rid}）",
            "confidence": None,
        },
    )

store = RuntimeStore()
UPLOAD_DIR = ROOT_DIR / "data" / "runtime" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def ok(data=None, msg: str = "ok", confidence: float | None = None) -> BaseResponse:
    return BaseResponse(success=True, data=data, msg=msg, confidence=confidence)


def fail(msg: str) -> BaseResponse:
    return BaseResponse(success=False, data=None, msg=msg, confidence=None)


def dump_model(value) -> dict:
    return value.model_dump(mode="json")


# ========== Agent 骨架实例（最小链路联调接入） ==========
_parse_agent = ParseAgent()
_question_agent = QuestionAgent()
_validate_agent = ValidateAgent()
_calibrate_agent = CalibrateAgent()
_compose_agent = ComposeAgent()


def agent_response(response_model, resp):
    """把 Agent 返回的 core.schemas.BaseResponse 转成接口的 api_models 响应模型。

    两类 BaseResponse 结构一致（success/data/msg/confidence），
    这里逐字段搬运，保证接口契约（response_model）完全不变。
    """
    return response_model(
        success=resp.success,
        data=resp.data,
        msg=resp.msg,
        confidence=resp.confidence,
    )


@app.get("/health", response_model=BaseResponse, summary="服务健康检查")
def health_check():
    decisions = store.latest_decisions()
    _, _, stats = question_bank.list_questions(
        page=1,
        page_size=1,
        decisions=decisions,
        include_fallback=True,
    )
    total = len(question_bank.records)
    return ok(
        {
            "status": "running",
            "dataset_questions": total,
            "reviewed_questions": len(decisions),
            "seed_questions": len(question_bank.seed_by_id),
            "misconception_tags": len(question_bank.misconception_by_id),
            "blueprints": len(blueprint_service.blueprints),
            "rag_corpus_chunks": len(rag_search.corpus),
            **stats,
        }
    )


@app.post("/api/exams/upload", response_model=BaseResponse, summary="上传样例卷文件")
async def upload_exam(
    file: UploadFile = File(...),
    subject: str = Form(default="408 计算机学科专业基础"),
):
    original_name = Path(file.filename or "unnamed").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        return fail("仅支持 PDF 或 DOCX 文件")
    content = await file.read()
    if not content:
        return fail("上传文件为空")
    if len(content) > 20 * 1024 * 1024:
        return fail("文件超过 20 MB 限制")

    stored_name = f"{uuid.uuid4().hex}{suffix}"
    (UPLOAD_DIR / stored_name).write_bytes(content)
    upload_id = store.record_upload(
        original_name=original_name,
        stored_name=stored_name,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content),
        subject=subject,
        status="parse_reserved",
    )
    result = UploadResult(
        upload_id=upload_id,
        original_name=original_name,
        stored_name=stored_name,
        size_bytes=len(content),
        content_type=file.content_type or "application/octet-stream",
        subject=subject,
        status="parse_reserved",
        message="文件已保存；解析 Agent 接口仍为预留桩",
    )
    return ok(dump_model(result), msg=result.message, confidence=1.0)


@app.get("/api/questions", response_model=BaseResponse, summary="分页查询题目列表")
def list_questions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    subject: Optional[str] = None,
    question_type: Optional[str] = None,
    year_from: Optional[int] = Query(default=None, ge=2009, le=2026),
    year_to: Optional[int] = Query(default=None, ge=2009, le=2026),
    knowledge_point: Optional[str] = None,
    search: Optional[str] = None,
    review_status: Optional[str] = None,
    validation_status: Optional[str] = None,
    include_fallback: bool = False,
    source_type: Optional[str] = None,
    is_placeholder: Optional[bool] = None,
    has_images: Optional[bool] = None,
    difficulty: Optional[str] = None,
    bloom_level: Optional[str] = None,
    mvp_only: bool = False,
    sort: str = Query(default="year_desc", pattern="^(year|subject|review)_(asc|desc)$"),
):
    decisions = store.latest_decisions()
    items, total, stats = question_bank.list_questions(
        page=page,
        page_size=page_size,
        subject=subject,
        question_type=question_type,
        year_from=year_from,
        year_to=year_to,
        knowledge_point=knowledge_point,
        search=search,
        review_status=review_status,
        validation_status=validation_status,
        include_fallback=include_fallback,
        source_type=source_type,
        is_placeholder=is_placeholder,
        has_images=has_images,
        difficulty=difficulty,
        bloom_level=bloom_level,
        mvp_only=mvp_only,
        sort=sort,
        decisions=decisions,
    )
    data = QuestionPageData(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
        stats=stats,
    )
    return ok(dump_model(data))


@app.get("/api/questions/facets", response_model=BaseResponse, summary="题目筛选项与统计")
def question_facets(mvp_only: bool = False):
    return ok(
        dump_model(
            question_bank.facets(
                store.latest_decisions(),
                mvp_only=mvp_only,
            )
        )
    )


# ========== 第四周：300 题生成题库专用接口 ==========
@app.get(
    "/api/generated-questions",
    response_model=BaseResponse,
    summary="分页查询第四周冻结生成题库",
)
def list_generated_questions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    subject: Optional[str] = None,
    question_type: Optional[str] = None,
    validation_status: Optional[str] = None,
    source_type: Optional[str] = None,
    search: Optional[str] = None,
    include_fallback: bool = False,
    is_placeholder: Optional[bool] = None,
):
    return ok(
        generated_question_bank.list(
            page=page,
            page_size=page_size,
            subject=subject,
            question_type=question_type,
            validation_status=validation_status,
            source_type=source_type,
            search=search,
            include_fallback=include_fallback,
            is_placeholder=is_placeholder,
        )
    )


@app.get(
    "/api/generated-questions/facets",
    response_model=BaseResponse,
    summary="查询生成题库筛选项",
)
def generated_question_facets():
    return ok(generated_question_bank.facets())


@app.get(
    "/api/generated-questions/{question_id}",
    response_model=BaseResponse,
    summary="查询生成题库题目详情",
)
def generated_question_detail(question_id: str):
    item = generated_question_bank.get(question_id)
    if not item:
        return fail("题目不存在")
    return ok(item)


@app.get("/api/blueprints", response_model=BaseResponse, summary="查询官方试卷蓝图")
def list_blueprints(
    scope: Optional[str] = None,
    subject: Optional[str] = None,
    year: Optional[int] = None,
):
    rows = blueprint_service.list()
    if scope:
        rows = [row for row in rows if row.scope == scope]
    if subject:
        rows = [row for row in rows if row.subject == subject]
    if year:
        rows = [row for row in rows if row.year == year]
    return ok([dump_model(row) for row in rows])


@app.get(
    "/api/blueprints/{blueprint_id}",
    response_model=BaseResponse,
    summary="查询单个试卷蓝图",
)
def get_blueprint(blueprint_id: str):
    row = blueprint_service.get(blueprint_id)
    if not row:
        return fail("试卷蓝图不存在")
    return ok(dump_model(row))


@app.get(
    "/api/rag/search",
    response_model=BaseResponse,
    summary="检索第二周种子题 RAG 索引",
)
def rag_query(
    q: str = Query(default="", max_length=300),
    top: int = Query(default=5, ge=1, le=50),
    subject: Optional[str] = None,
    knowledge_point_id: Optional[str] = None,
    difficulty: Optional[str] = None,
    misconception_tag_id: Optional[str] = None,
):
    mode, rows = rag_search.search(
        q,
        top=top,
        subject=subject,
        kp_ids={knowledge_point_id} if knowledge_point_id else set(),
        difficulty=difficulty,
        misconception_tag_ids={misconception_tag_id} if misconception_tag_id else set(),
    )
    data = RagSearchData(query=q, mode=mode, results=rows)
    return ok(dump_model(data), confidence=rows[0]["score"] if rows else 0.0)


@app.get("/api/questions/{question_id}", response_model=BaseResponse, summary="教师查看题目详情")
def question_detail(question_id: str, mvp_only: bool = False):
    record = question_bank.get(question_id)
    if not record:
        return fail("题目不存在")
    if mvp_only and question_id not in question_bank.mvp_ids:
        return fail("题目不在 MVP 冻结题集中")
    item = question_bank.to_detail(record, store.latest_decisions())
    return ok(dump_model(item))


@app.get("/api/reviews/pending", response_model=BaseResponse, summary="待审核题目")
def pending_reviews(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    subject: Optional[str] = None,
    question_type: Optional[str] = None,
):
    decisions = store.latest_decisions()
    records = [
        record
        for record in question_bank.records
        if decisions.get(record["id"]) not in {"approve", "reject"}
        and (not subject or record["subject"] == subject)
        and (not question_type or record["question_type"] == question_type)
    ]
    records.sort(key=lambda record: (record["year"], record["question_number"]), reverse=True)
    total = len(records)
    start = (page - 1) * page_size
    items = [
        question_bank.to_list_item(record, decisions)
        for record in records[start : start + page_size]
    ]
    data = QuestionPageData(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
        stats={"latest_reviews": len(decisions)},
    )
    return ok(dump_model(data))


@app.post(
    "/api/questions/{question_id}/review",
    response_model=BaseResponse,
    summary="提交人工审核决定",
)
def review_question(question_id: str, req: ReviewCreateRequest):
    if not question_bank.get(question_id):
        return fail("题目不存在")
    if req.decision.value in {"reject", "return"} and not (req.reason_code or req.comment):
        return fail("拒绝或退回时必须填写原因")
    record = store.add_review(
        question_id=question_id,
        decision=req.decision.value,
        reason_code=req.reason_code,
        comment=req.comment,
        reviewer=req.reviewer,
    )
    return ok(dump_model(ReviewRecord(**record)), msg="审核结果已保存", confidence=1.0)


@app.get(
    "/api/questions/{question_id}/review-history",
    response_model=BaseResponse,
    summary="查看题目审核历史",
)
def review_history(question_id: str):
    if not question_bank.get(question_id):
        return fail("题目不存在")
    return ok(store.review_history(question_id))


@app.post(
    "/api/generation/request",
    response_model=BaseResponse,
    summary="创建题目生成任务并返回候选结果",
)
def create_generation_request(req: GenerationConstraints):
    decisions = store.latest_decisions()
    items = question_bank.select_for_generation(req, decisions)
    kp_names = [
        question_bank.kp_by_id[kp_id]["name"]
        for kp_id in req.knowledge_points
        if kp_id in question_bank.kp_by_id
    ]
    tag_names = [
        question_bank.misconception_by_id[tag_id]["tag_name"]
        for tag_id in req.misconception_tag_ids
        if tag_id in question_bank.misconception_by_id
    ]
    retrieval_query = " ".join(kp_names + tag_names)
    retrieval_mode, _ = rag_search.search(
        retrieval_query,
        top=1,
        subject=req.subject,
        kp_ids=set(req.knowledge_points),
        difficulty=req.difficulty,
        misconception_tag_ids=set(req.misconception_tag_ids),
    )
    result = GenerationResult(
        job_id=f"generation-{uuid.uuid4().hex}",
        status="completed" if items else "failed",
        mode="frozen_bank_retrieval_demo",
        requested=req,
        question_ids=[item.question_id for item in items],
        items=items,
        selected_count=len(items),
        retrieval_mode=retrieval_mode,
        retrieval_query=retrieval_query,
        note=(
            "当前为冻结题库检索演示，未调用大模型生成。"
            if items
            else "没有满足条件的题目，请放宽年份、题型或知识点条件。"
        ),
        created_at=utc_now(),
    )
    store.save_generation_job(
        job_id=result.job_id,
        status=result.status,
        mode=result.mode,
        request=dump_model(req),
        result=dump_model(result),
    )
    return ok(dump_model(result), msg=result.note, confidence=0.5 if items else 0.0)


@app.get(
    "/api/generation/{job_id}",
    response_model=BaseResponse,
    summary="查询生成任务与结果",
)
def get_generation(job_id: str):
    job = store.get_generation_job(job_id)
    if not job:
        return fail("生成任务不存在")
    return ok(job["result"], msg="ok", confidence=0.5)


@app.post(
    "/api/paper/compose-preview",
    response_model=BaseResponse,
    summary="按前端组卷参数生成本地预览卷",
)
def compose_preview(params: ComposeParameters):
    try:
        params = blueprint_service.apply_to_parameters(params)
    except ValueError as exc:
        return fail(str(exc))
    result = question_bank.compose(params, store.latest_decisions())
    hard_failures = [
        check
        for check in result.constraint_report
        if check.name in {"题量", "总分"} and not check.passed
    ]
    success = not hard_failures
    return BaseResponse(
        success=success,
        data=dump_model(result),
        msg="组卷完成" if success else "组卷完成，但存在硬约束冲突",
        confidence=0.6,
    )


@app.post(
    "/api/papers/export",
    response_model=BaseResponse,
    summary="预留试卷导出接口",
)
def reserve_export(req: ExportRequest):
    export_id = f"export-{uuid.uuid4().hex}"
    reservation = ExportReservation(
        export_id=export_id,
        paper_id=req.paper_id,
        status="reserved",
        format=req.format,
        include_answers=req.include_answers,
        include_rubric=req.include_rubric,
        accepted_formats=["pdf", "docx", "json"],
        message="导出任务已预留，实际文档生成服务将在后续迭代接入。",
    )
    store.reserve_export(
        export_id=export_id,
        paper_id=req.paper_id,
        request=dump_model(req),
    )
    return ok(dump_model(reservation), msg=reservation.message, confidence=0.0)


# ========== 第一周冻结接口：保持路径和签名 ==========
@app.post("/api/exam/parse", response_model=ParseExamResponse, summary="解析样例卷生成蓝图")
def parse_exam(req: ParseExamRequest):
    return agent_response(ParseExamResponse, _parse_agent.run(req))


@app.post("/api/question/generate", response_model=GenerateQuestionResponse, summary="批量生成题目")
def generate_questions(req: GenerateQuestionRequest):
    if req.question_type != QuestionType.MULTIPLE_CHOICE:
        return GenerateQuestionResponse(
            success=False,
            data=None,
            msg="当前 MCQuestion 契约不能表达综合/算法题，请使用 /api/generation/request",
            confidence=0.0,
        )
    return agent_response(GenerateQuestionResponse, _question_agent.run(req))


@app.post("/api/question/validate", response_model=ValidateQuestionResponse, summary="自动验证题目质量")
def validate_question(req: ValidateQuestionRequest):
    return agent_response(ValidateQuestionResponse, _validate_agent.run(req))


@app.post("/api/question/calibrate", response_model=CalibrateDifficultyResponse, summary="IRT难度校准")
def calibrate_difficulty(req: CalibrateDifficultyRequest):
    return agent_response(CalibrateDifficultyResponse, _calibrate_agent.run(req))


@app.post("/api/paper/compose", response_model=ComposePaperResponse, summary="按蓝图约束组卷")
def compose_paper(req: ComposePaperRequest):
    response = agent_response(ComposePaperResponse, _compose_agent.run(req))
    if response.success and response.data is not None:
        store.save_composed_paper(response.data.model_dump(mode="json"))
    return response


# ========== 第三周新增：质量报告接口（验证 + 校准 + 审核标记） ==========
@app.post("/api/quality/report", response_model=BaseResponse, summary="单题质量报告")
def quality_report(req: QualityReportRequest):
    try:
        result = QualityPipeline.process_single_question(
            req.question,
            question_pool=req.question_pool or [],
            use_cache=req.use_cache,
        )
        store.save_quality_reports([result])
        return ok(result, msg="质量评估完成", confidence=result["combined_confidence"])
    except Exception as exc:
        logger.exception(f"[quality_report] 处理失败: {exc}")
        return fail(str(exc))


@app.post("/api/quality/report/batch", response_model=BaseResponse, summary="批量质量报告")
def batch_quality_report(req: BatchQualityReportRequest):
    try:
        results = QualityPipeline.batch_process(req.questions, use_cache=req.use_cache)
        store.save_quality_reports(results)
        return ok(results, msg=f"批量评估完成 {len(results)} 题")
    except Exception as exc:
        logger.exception(f"[batch_quality_report] 处理失败: {exc}")
        return fail(str(exc))


# ========== 第四周：实验指标接口 ==========
def _generated_row_to_objects(row: dict):
    """把生成题库 CSV 行转换为 ExperimentMetrics 需要的 MCQuestion + ValidationReport。"""
    try:
        options_list = json.loads(row.get("options") or "[]")
    except (TypeError, ValueError):
        options_list = []
    options = {
        str(item.get("label")): str(item.get("text") or "")
        for item in options_list
        if isinstance(item, dict) and item.get("label")
    }
    if not options:
        return None, None
    valid = row.get("validation_status") == "passed"
    question = MCQuestion(
        question_id=row.get("question_id") or "temp",
        question_type=QuestionType.SINGLE_CHOICE,
        stem=row.get("stem") or "",
        options=options,
        answer=row.get("answer") or "",
        knowledge_point=row.get("primary_kp_name") or "未标注知识点",
        difficulty=row.get("difficulty_level") or "medium",
        bloom_level=row.get("bloom_level") or "understand",
        analysis=row.get("analysis") or None,
        primary_kp_id=row.get("primary_kp_id") or "",
        misconception_tag=row.get("misconception_tag") or None,
        misconception_tag_id=row.get("misconception_tag_id") or None,
        subject=row.get("subject") or "",
        source_type=row.get("source_type") or "ai_generated",
        is_placeholder=bool(row.get("is_placeholder")),
    )
    report = ValidationReport(
        question_id=question.question_id,
        is_valid=valid,
        schema_valid=valid,
        answer_unique=valid,
        semantic_duplicate=True,
        knowledge_match=valid,
        fail_reasons=[] if valid else ["生成题库记录 validation_status != passed"],
        confidence_score=1.0 if valid else 0.0,
        fail_categories={} if valid else {"schema_error": 1},
        validation_status="valid" if valid else "invalid",
    )
    return question, report


@app.get(
    "/api/metrics/experiment",
    response_model=BaseResponse,
    summary="按 ExperimentMetrics 口径输出批量实验指标",
)
def experiment_metrics():
    questions = []
    reports = []
    for row in generated_question_bank.records:
        question, report = _generated_row_to_objects(row)
        if question is not None:
            questions.append(question)
            reports.append(report)
    return ok(ExperimentMetrics.calculate_batch_metrics(questions, reports))


@app.get(
    "/api/metrics/questions/summary",
    response_model=BaseResponse,
    summary="300 题生成题库质量指标",
)
def generated_question_summary():
    return ok(dump_model(question_metrics.summary()))


@app.get(
    "/api/metrics/dashboard",
    response_model=BaseResponse,
    summary="实验指标面板（兼容前端 dashboard 接口）",
)
def metrics_dashboard():
    decisions = store.latest_decisions()
    _, _, stats = question_bank.list_questions(
        page=1,
        page_size=1,
        decisions=decisions,
        include_fallback=True,
    )
    summary = question_metrics.summary()
    quality_stats = store.quality_report_stats()
    paper_stats = store.composed_paper_stats()
    approved_total = sum(1 for decision in decisions.values() if decision == "approve")
    approval_rate = (
        round(approved_total / len(decisions), 4) if decisions else None
    )
    data = MetricsDashboardData(
        question_total=len(question_bank.records),
        seed_question_total=len(question_bank.seed_by_id),
        misconception_tag_total=len(question_bank.misconception_by_id),
        blueprint_total=len(blueprint_service.blueprints),
        pending_review_total=len(question_bank.records) - len(decisions),
        reviewed_total=len(decisions),
        approval_rate=approval_rate,
        validation_run_total=quality_stats["total"],
        validation_pass_rate=summary.validation_pass_rate,
        generation_job_total=store.count_rows("generation_jobs"),
        composed_paper_total=paper_stats["total"],
        image_gap_total=stats.get("image_gap_total", 0),
        quality_report_total=quality_stats["total"],
        quality_status_distribution=quality_stats["status_distribution"],
        mean_combined_confidence=quality_stats["mean_confidence"],
        fail_category_distribution=quality_stats["fail_categories"],
        warning_count=summary.warning_count,
        notice_count=summary.notice_count,
        placeholder_count=summary.placeholder_count,
        export_total=store.count_rows("export_reservations"),
        blind_review_total=0,
        blind_review_summary=BlindReviewSummaryData(total=0),
        latest_paper=paper_stats["latest"],
    )
    return ok(dump_model(data))


@app.get("/api/metrics/stage4.csv", summary="导出第四周阶段实验表")
def export_stage4_metrics():
    summary = question_metrics.summary()
    _, _, stats = question_bank.list_questions(
        page=1,
        page_size=1,
        decisions=store.latest_decisions(),
        include_fallback=True,
    )

    def status_at_least(value, target):
        if value is None:
            return "pending"
        return "pass" if float(value) >= target else "review"

    rows = [
        ("DATA-01", "冻结题库总量", len(question_bank.records), "", "recorded", "question_bank"),
        ("DATA-02", "生成题数量", summary.generated_questions, ">= 200", "pass" if summary.generated_questions >= 200 else "review", "v3 metrics"),
        ("DATA-03", "知识点覆盖", summary.knowledge_point_coverage, "110", "pass" if summary.knowledge_point_coverage >= 110 else "review", "v3 metrics"),
        ("QUAL-01", "自动验证通过率", summary.validation_pass_rate, ">= 0.90", status_at_least(summary.validation_pass_rate, 0.90), "quality pipeline"),
        ("QUAL-02", "生成请求成功率", summary.generation_request_success_rate, ">= 0.95", status_at_least(summary.generation_request_success_rate, 0.95), "v3 metrics"),
        ("QUAL-03", "教师题目批准率", None, ">= 0.80", "pending", "review records"),
        ("QUAL-04", "含图题资源缺口", stats.get("image_gap_total", 0), "= 0", "pass" if stats.get("image_gap_total", 0) == 0 else "review", "question bank"),
        ("PAPER-01", "已生成试卷数", 0, ">= 1", "pending", "composed papers"),
        ("PAPER-02", "最近试卷知识点覆盖", None, ">= 0.80", "pending", "latest paper"),
        ("PAPER-03", "实际导出次数", 0, ">= 1", "pending", "export artifacts"),
        ("HUMAN-01", "盲评样本数", 0, ">= 3", "pending", "blind reviews"),
        ("HUMAN-02", "整卷接受度均值", None, ">= 4.0", "pending", "blind reviews"),
        ("HUMAN-03", "题意清晰度均值", None, ">= 4.0", "pending", "blind reviews"),
        ("HUMAN-04", "难度适配均值", None, ">= 4.0", "pending", "blind reviews"),
        ("HUMAN-05", "题目质量均值", None, ">= 4.0", "pending", "blind reviews"),
        ("HUMAN-06", "结构相似度均值", None, ">= 4.0", "pending", "blind reviews"),
        ("HUMAN-07", "建议直接接受比例", None, ">= 0.70", "pending", "blind reviews"),
    ]
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["indicator_id", "indicator", "value", "target", "status", "source"])
    for row in rows:
        value = "" if row[2] is None else row[2]
        writer.writerow((*row[:2], value, *row[3:]))
    return Response(
        content="﻿" + buffer.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                'attachment; filename="stage4-experiment-results.csv"'
            )
        },
    )


WEB_DIR = ROOT_DIR / "frontend" / "web"
if WEB_DIR.exists():
    app.mount("/app", StaticFiles(directory=str(WEB_DIR), html=True), name="web")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/app/")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
