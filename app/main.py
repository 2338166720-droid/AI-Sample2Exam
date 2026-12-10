from __future__ import annotations

import sys
import uuid
import csv
import json
from collections import Counter
from io import StringIO
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from app.question_bank import question_bank, utc_now
from app.question_metrics import question_metrics
from app.blueprint_service import blueprint_service
from app.rag_service import rag_search
from app.runtime_store import RuntimeStore
from app.paper_export import build_docx, build_json, sanitize_filename
from app.generated_question_bank import generated_question_bank
from app.result_cache import result_cache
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
from core.schemas import MCQuestion, QuestionType
from core.irt_calibrator import IRTCalibrator
from core.week2_models import (
    BlindReviewCreateRequest,
    BlindReviewRecord,
    BlindReviewSummaryData,
    CachePrewarmRequest,
    ComposeParameters,
    ConstraintCheck,
    ExportRequest,
    ExportReservation,
    GenerationConstraints,
    GenerationResult,
    MetricsDashboardData,
    PersonalizedPracticeRequest,
    QuestionPageData,
    RagSearchData,
    ReviewCreateRequest,
    ReviewRecord,
    UploadResult,
)
from utils.logger import logger

from agent.calibrate_agent import CalibrateAgent
from agent.compose_agent import ComposeAgent
from agent.parse_agent import ParseAgent
from agent.question_agent import QuestionAgent
from agent.validate_agent import ValidateAgent


app = FastAPI(
    title="AI-Sample2Exam 自动出题系统 API",
    description="样例卷驱动的可验证自动出题与个性化模考系统接口契约",
    version="0.4.1-week4",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def attach_request_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or f"api-{uuid.uuid4().hex[:12]}"
    request.state.request_id = request_id
    response = await call_next(request)
    content_type = response.headers.get("content-type", "")
    if content_type.startswith("application/json") and response.status_code < 400:
        body = b"".join([chunk async for chunk in response.body_iterator])
        try:
            payload = json.loads(body)
        except (TypeError, ValueError):
            payload = None
        if isinstance(payload, dict):
            if payload.get("success") is False:
                message = str(payload.get("msg") or "请求失败")
                if "request_id=" not in message:
                    payload["msg"] = f"{message}（request_id={request_id}）"
            preserved_headers = {
                key: value
                for key, value in response.headers.items()
                if key.lower() not in {"content-length", "content-type"}
            }
            response = Response(
                content=json.dumps(payload, ensure_ascii=False),
                status_code=response.status_code,
                media_type="application/json",
                headers=preserved_headers,
            )
    response.headers["X-Request-ID"] = request_id
    return response

store = RuntimeStore()
UPLOAD_DIR = ROOT_DIR / "data" / "runtime" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
EXPORT_DIR = ROOT_DIR / "data" / "runtime" / "exports"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def ok(data=None, msg: str = "ok", confidence: float | None = None) -> BaseResponse:
    return BaseResponse(success=True, data=data, msg=msg, confidence=confidence)


def fail(msg: str) -> BaseResponse:
    return BaseResponse(success=False, data=None, msg=msg, confidence=None)


def dump_model(value) -> dict:
    return value.model_dump(mode="json")


def detail_to_mc_question(record: dict) -> MCQuestion | None:
    detail = question_bank.to_detail(record, store.latest_decisions())
    if not detail.options:
        return None
    return MCQuestion(
        question_id=detail.question_id,
        question_type=QuestionType.MULTIPLE_CHOICE,
        stem=detail.stem_text,
        options={option.label: option.text for option in detail.options},
        answer=detail.answer,
        knowledge_point=(
            detail.knowledge_points[0].kp_name
            if detail.knowledge_points
            else "未标注知识点"
        ),
        difficulty=detail.difficulty or "medium",
        bloom_level=detail.bloom_level or "understand",
        misconception_tag=(
            detail.misconception_tags[0].tag_name
            if detail.misconception_tags
            else None
        ),
        analysis=detail.explanation_text,
        source="frozen_408",
        is_placeholder=detail.is_placeholder,
        placeholder_reason=(
            "kg_rag_deterministic_fallback"
            if detail.source_type == "kg_rag_deterministic_fallback"
            else None
        ),
    )


def apply_irt_calibration_to_result(result):
    if not result.selected_items:
        return result
    questions = []
    skipped = 0
    for item in result.selected_items:
        record = question_bank.get(item.question_id)
        question = detail_to_mc_question(record) if record else None
        if question:
            questions.append(question)
        else:
            skipped += 1
    if not questions:
        return result
    response = _calibrate_agent.run(
        CalibrateDifficultyRequest(
            questions=questions,
            method="simulated_student_irt",
        )
    )
    if not response.success or not response.data:
        return result
    counts = Counter(
        IRTCalibrator.difficulty_to_level(param.difficulty_value).value
        for param in response.data
    )
    total = sum(counts.values())
    actual_ratios = {key: value / total for key, value in counts.items()}
    target = {
        "easy": 0.30,
        "medium": 0.50,
        "hard": 0.20,
    }
    all_keys = set(actual_ratios) | set(target)
    deviation = 0.5 * sum(
        abs(actual_ratios.get(key, 0.0) - target.get(key, 0.0))
        for key in all_keys
    )
    result.irt_difficulty_distribution = dict(counts)
    result.calibration_methods = sorted(
        {param.calibrate_method for param in response.data}
    )
    result.constraint_report.append(
        ConstraintCheck(
            name="IRT难度分布",
            expected=target,
            actual={
                "counts": dict(counts),
                "ratios": {key: round(value, 4) for key, value in actual_ratios.items()},
                "calibrated_questions": len(response.data),
                "skipped_questions": skipped,
            },
            passed=deviation <= 0.15,
            message=(
                "IRT难度分布与目标接近"
                if deviation <= 0.15
                else f"IRT难度分布偏差 {deviation:.2f}，需调整题目池"
            ),
        )
    )
    result.notes.append(
        f"已校准 {len(response.data)} 道选择题；{skipped} 道综合题未进入选择题IRT校准。"
    )
    return result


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
def question_facets():
    return ok(dump_model(question_bank.facets(store.latest_decisions())))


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
def question_detail(question_id: str):
    record = question_bank.get(question_id)
    if not record:
        return fail("题目不存在")
    item = question_bank.to_detail(record, store.latest_decisions())
    return ok(dump_model(item))


@app.get(
    "/api/questions/{question_id}/images/{image_index}",
    response_class=FileResponse,
    summary="按题目标识读取安全图片资源",
)
def question_image(question_id: str, image_index: int):
    record = question_bank.get(question_id)
    if not record:
        raise HTTPException(status_code=404, detail="题目不存在")
    images = question_bank.images_for(record)
    if image_index < 0 or image_index >= len(images):
        raise HTTPException(status_code=404, detail="图片序号不存在")
    image_path = question_bank.resolve_image_path(images[image_index])
    if not image_path:
        raise HTTPException(status_code=404, detail="图片资源缺失")
    media_type = (
        "image/jpeg"
        if image_path.suffix.lower() in {".jpg", ".jpeg"}
        else "image/png"
    )
    return FileResponse(
        image_path,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=86400"},
    )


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
    "/api/reviews/blind",
    response_model=BaseResponse,
    summary="提交匿名整卷盲评",
)
def create_blind_review(req: BlindReviewCreateRequest):
    if not store.get_paper(req.paper_id):
        return fail("试卷不存在")
    record = store.add_blind_review(req.model_dump(mode="python"))
    return ok(
        dump_model(BlindReviewRecord(**record)),
        msg="盲评结果已保存",
        confidence=1.0,
    )


@app.get(
    "/api/reviews/blind/summary",
    response_model=BaseResponse,
    summary="查询匿名整卷盲评汇总",
)
def blind_review_summary(paper_id: Optional[str] = None):
    return ok(dump_model(BlindReviewSummaryData(**store.blind_review_summary(paper_id))))


@app.get(
    "/api/reviews/blind",
    response_model=BaseResponse,
    summary="查询匿名整卷盲评记录",
)
def list_blind_reviews(
    limit: int = Query(default=20, ge=1, le=100),
    paper_id: Optional[str] = None,
):
    return ok(store.list_blind_reviews(limit=limit, paper_id=paper_id))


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
    if params.use_irt_calibration:
        result = apply_irt_calibration_to_result(result)
    store.save_paper(
        paper_id=result.paper_id,
        title=result.paper_title,
        parameters=dump_model(params),
        result=dump_model(result),
    )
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
    "/api/papers/personalized-preview",
    response_model=BaseResponse,
    summary="按薄弱知识点生成个性化练习卷",
)
def personalized_preview(req: PersonalizedPracticeRequest):
    weights = {
        kp_id: float(weight)
        for kp_id, weight in req.weak_knowledge_weights.items()
        if kp_id in question_bank.kp_by_id
    }
    if not weights:
        return fail("请至少提供一个有效知识点 ID 和权重")
    if req.subject:
        subject_ratios = {req.subject: 1.0}
    else:
        subject_ratios = {
            "数据结构": 0.25,
            "计算机组成原理": 0.25,
            "操作系统": 0.25,
            "计算机网络": 0.25,
        }
    params = ComposeParameters(
        paper_title=req.paper_title,
        total_score=req.total_score,
        question_count=req.question_count,
        subject_ratios=subject_ratios,
        question_type_ratios={"单选题": 1.0},
        difficulty_distribution={"easy": 0.3, "medium": 0.5, "hard": 0.2},
        knowledge_point_ids=sorted(weights),
        year_from=2009,
        year_to=2025,
        ratio_basis="question_count",
        score_per_type={"单选题": 2},
        time_limit=req.time_limit,
        include_blind_test=req.include_blind_test,
        include_fallback=req.include_fallback,
        personalization_weights=weights,
        only_approved=req.only_approved,
        seed=req.seed,
    )
    result = question_bank.compose(params, store.latest_decisions())
    if params.use_irt_calibration:
        result = apply_irt_calibration_to_result(result)
    store.save_paper(
        paper_id=result.paper_id,
        title=result.paper_title,
        parameters=dump_model(params),
        result=dump_model(result),
    )
    return BaseResponse(
        success=result.question_count_actual > 0,
        data=dump_model(result),
        msg=(
            f"已生成 {result.question_count_actual} 道个性化练习题"
            if result.question_count_actual
            else "没有可用题目，请增加已审核题目或放宽条件"
        ),
        confidence=0.6,
    )


@app.get("/api/papers", response_model=BaseResponse, summary="查询已生成试卷")
def list_papers(limit: int = Query(default=20, ge=1, le=100)):
    return ok(store.list_papers(limit))


@app.get("/api/papers/{paper_id}", response_model=BaseResponse, summary="查询试卷详情")
def paper_detail(paper_id: str):
    paper = store.get_paper(paper_id)
    if not paper:
        return fail("试卷不存在")
    return ok(paper)


@app.get(
    "/api/papers/{paper_id}/export",
    response_class=FileResponse,
    summary="生成并下载试卷文件",
)
def export_paper_file(
    paper_id: str,
    export_format: str = Query(
        default="docx",
        alias="format",
        pattern="^(docx|json)$",
    ),
    include_answers: bool = False,
    include_rubric: bool = False,
):
    paper = store.get_paper(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="试卷不存在")
    decisions = store.latest_decisions()
    details = []
    for item in (paper.get("result") or {}).get("selected_items", []):
        record = question_bank.get(item["question_id"])
        if record:
            details.append(
                dump_model(question_bank.to_detail(record, decisions))
            )
    if not details:
        raise HTTPException(status_code=422, detail="试卷没有可导出的题目")

    if export_format == "docx":
        content = build_docx(
            paper,
            details,
            include_answers=include_answers,
            include_rubric=include_rubric,
        )
        media_type = (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        )
    else:
        content = build_json(
            paper,
            details,
            include_answers=include_answers,
            include_rubric=include_rubric,
        )
        media_type = "application/json; charset=utf-8"

    export_id = f"export-{uuid.uuid4().hex}"
    stored_path = EXPORT_DIR / f"{export_id}.{export_format}"
    stored_path.write_bytes(content)
    filename = f"{sanitize_filename(paper['title'])}.{export_format}"
    store.record_export(
        export_id=export_id,
        paper_id=paper_id,
        format=export_format,
        filename=filename,
        media_type=media_type,
        size_bytes=len(content),
    )
    return FileResponse(
        stored_path,
        media_type=media_type,
        filename=filename,
        headers={"Cache-Control": "private, no-store"},
    )


@app.get(
    "/api/metrics/dashboard",
    response_model=BaseResponse,
    summary="第三周实验指标面板",
)
def metrics_dashboard():
    decisions = store.latest_decisions()
    _, _, stats = question_bank.list_questions(
        page=1,
        page_size=1,
        decisions=decisions,
        include_fallback=True,
    )
    total = len(question_bank.records)
    pending = sum(decision not in {"approve", "reject"} for decision in decisions.values())
    pending += total - len(decisions)
    review = store.review_summary()
    validation = store.validation_summary()
    quality = store.quality_summary()
    blind = BlindReviewSummaryData(**store.blind_review_summary())
    latest = store.list_papers(limit=1)
    latest_summary = None
    if latest:
        paper = latest[0]
        result = paper["result"]
        latest_summary = {
            "paper_id": paper["paper_id"],
            "title": paper["title"],
            "question_count": result["question_count_actual"],
            "total_score": result["total_score_actual"],
            "coverage_rate": result["coverage_rate"],
            "subject_distribution": result["actual_subject_distribution"],
            "type_distribution": result["actual_type_distribution"],
            "difficulty_distribution": (
                result.get("irt_difficulty_distribution")
                or dict(
                    Counter(
                        item.get("difficulty") or "uncalibrated"
                        for item in result["selected_items"]
                    )
                )
            ),
            "calibration_methods": result.get("calibration_methods", []),
            "personalization_weights": result.get("personalization_weights", {}),
            "created_at": paper["created_at"],
        }
    data = MetricsDashboardData(
        question_total=total,
        seed_question_total=len(question_bank.seed_by_id),
        misconception_tag_total=len(question_bank.misconception_by_id),
        blueprint_total=len(blueprint_service.blueprints),
        pending_review_total=pending,
        reviewed_total=review["reviewed_total"],
        approval_rate=review["approval_rate"],
        validation_run_total=(
            quality["quality_validation_total"]
            or validation["validation_run_total"]
        ),
        validation_pass_rate=(
            quality["quality_validation_pass_rate"]
            if quality["quality_validation_total"]
            else validation["validation_pass_rate"]
        ),
        generation_job_total=store.count_generation_jobs(),
        composed_paper_total=store.count_papers(),
        image_gap_total=stats["image_gap_total"],
        quality_report_total=quality["quality_report_total"],
        quality_status_distribution=quality["quality_status_distribution"],
        mean_combined_confidence=quality["mean_combined_confidence"],
        fail_category_distribution=quality["fail_category_distribution"],
        warning_count=quality["warning_count"],
        notice_count=quality["notice_count"],
        placeholder_count=sum(
            bool(record.get("is_placeholder"))
            for record in question_bank.records
        ),
        export_total=store.count_exports(),
        blind_review_total=blind.total,
        blind_review_summary=blind,
        latest_paper=latest_summary,
    )
    return ok(dump_model(data))


@app.get(
    "/api/metrics/questions/summary",
    response_model=BaseResponse,
    summary="第三周生成题库质量指标",
)
def generated_question_metrics():
    return ok(dump_model(question_metrics.summary()))


@app.get(
    "/api/metrics/experiment",
    response_model=BaseResponse,
    summary="统一批量实验指标",
)
def experiment_metrics():
    rows = [
        {
            "question_id": row["question_id"],
            "primary_kp_id": row.get("primary_kp_id"),
            "difficulty": row.get("difficulty_level") or row.get("difficulty"),
            "is_valid": row.get("validation_status") == "passed",
            "confidence_score": 1.0 if row.get("validation_status") == "passed" else 0.0,
            "fail_categories": {},
            "fail_reasons": [],
        }
        for row in generated_question_bank.records
    ]
    return ok(ExperimentMetrics.calculate_batch_metrics(rows))


@app.get(
    "/api/metrics/stage4.csv",
    summary="导出第四周阶段实验表",
)
def export_stage4_metrics():
    decisions = store.latest_decisions()
    _, _, stats = question_bank.list_questions(
        page=1,
        page_size=1,
        decisions=decisions,
        include_fallback=True,
    )
    question_total = len(question_bank.records)
    generated = question_metrics.summary()
    quality = store.quality_summary()
    review = store.review_summary()
    blind = store.blind_review_summary()
    latest = store.list_papers(limit=1)
    latest_result = latest[0]["result"] if latest else {}
    accept_count = blind["recommendation_distribution"].get("accept", 0)
    blind_accept_rate = accept_count / blind["total"] if blind["total"] else None
    validation_pass_rate = (
        quality["quality_validation_pass_rate"]
        if quality["quality_validation_total"]
        else generated.validation_pass_rate
    )

    def status_at_least(value, target):
        if value is None:
            return "pending"
        return "pass" if float(value) >= target else "review"

    rows = [
        ("DATA-01", "冻结题库总量", question_total, "", "recorded", "question_bank"),
        ("DATA-02", "生成题数量", generated.generated_questions, ">= 200", "pass" if generated.generated_questions >= 200 else "review", "v3 metrics"),
        ("DATA-03", "知识点覆盖", generated.knowledge_point_coverage, "110", "pass" if generated.knowledge_point_coverage >= 110 else "review", "v3 metrics"),
        ("QUAL-01", "自动验证通过率", validation_pass_rate, ">= 0.90", status_at_least(validation_pass_rate, 0.90), "quality pipeline"),
        ("QUAL-02", "生成请求成功率", generated.generation_request_success_rate, ">= 0.95", status_at_least(generated.generation_request_success_rate, 0.95), "v3 metrics"),
        ("QUAL-03", "教师题目批准率", review["approval_rate"], ">= 0.80", status_at_least(review["approval_rate"], 0.80), "review records"),
        ("QUAL-04", "含图题资源缺口", stats["image_gap_total"], "= 0", "pass" if stats["image_gap_total"] == 0 else "review", "question bank"),
        ("PAPER-01", "已生成试卷数", store.count_papers(), ">= 1", "pass" if store.count_papers() else "pending", "composed papers"),
        ("PAPER-02", "最近试卷知识点覆盖", latest_result.get("coverage_rate"), ">= 0.80", status_at_least(latest_result.get("coverage_rate"), 0.80), "latest paper"),
        ("PAPER-03", "实际导出次数", store.count_exports(), ">= 1", "pass" if store.count_exports() else "pending", "export artifacts"),
        ("HUMAN-01", "盲评样本数", blind["total"], ">= 3", "pass" if blind["total"] >= 3 else "pending", "blind reviews"),
        ("HUMAN-02", "整卷接受度均值", blind["mean_overall_acceptance"], ">= 4.0", status_at_least(blind["mean_overall_acceptance"], 4.0), "blind reviews"),
        ("HUMAN-03", "题意清晰度均值", blind["mean_clarity"], ">= 4.0", status_at_least(blind["mean_clarity"], 4.0), "blind reviews"),
        ("HUMAN-04", "难度适配均值", blind["mean_difficulty_fit"], ">= 4.0", status_at_least(blind["mean_difficulty_fit"], 4.0), "blind reviews"),
        ("HUMAN-05", "题目质量均值", blind["mean_item_quality"], ">= 4.0", status_at_least(blind["mean_item_quality"], 4.0), "blind reviews"),
        ("HUMAN-06", "结构相似度均值", blind["mean_structure_similarity"], ">= 4.0", status_at_least(blind["mean_structure_similarity"], 4.0), "blind reviews"),
        ("HUMAN-07", "建议直接接受比例", blind_accept_rate, ">= 0.70", status_at_least(blind_accept_rate, 0.70), "blind reviews"),
    ]
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        ["indicator_id", "indicator", "value", "target", "status", "source"]
    )
    for row in rows:
        value = "" if row[2] is None else row[2]
        writer.writerow((*row[:2], value, *row[3:]))
    return Response(
        content="\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                'attachment; filename="stage4-experiment-results.csv"'
            )
        },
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
    cache_payload = req.model_dump(mode="json", exclude={"use_cache"})
    cache_key = result_cache.make_key("question_validate", cache_payload)
    cached = result_cache.get(cache_key) if req.use_cache else None
    if cached is not None:
        return ValidateQuestionResponse(**cached)
    resp = _validate_agent.run(req)
    if resp.success and resp.data:
        store.record_validation(
            req.question.question_id or "temp",
            resp.data.model_dump(mode="json"),
        )
    response = agent_response(ValidateQuestionResponse, resp)
    if req.use_cache:
        result_cache.set(cache_key, response.model_dump(mode="json"))
    return response


@app.post("/api/question/calibrate", response_model=CalibrateDifficultyResponse, summary="IRT难度校准")
def calibrate_difficulty(req: CalibrateDifficultyRequest):
    cache_payload = req.model_dump(mode="json", exclude={"use_cache"})
    cache_key = result_cache.make_key("question_calibrate", cache_payload)
    cached = result_cache.get(cache_key) if req.use_cache else None
    if cached is not None:
        return CalibrateDifficultyResponse(**cached)
    response = agent_response(CalibrateDifficultyResponse, _calibrate_agent.run(req))
    if req.use_cache:
        result_cache.set(cache_key, response.model_dump(mode="json"))
    return response


@app.post("/api/paper/compose", response_model=ComposePaperResponse, summary="按蓝图约束组卷")
def compose_paper(req: ComposePaperRequest):
    return agent_response(ComposePaperResponse, _compose_agent.run(req))


# ========== 第三周新增：质量报告接口（验证 + 校准 + 审核标记） ==========
@app.post("/api/quality/report", response_model=BaseResponse, summary="单题质量报告")
def quality_report(req: QualityReportRequest):
    try:
        cache_payload = req.model_dump(mode="json", exclude={"use_cache"})
        cache_key = result_cache.make_key("quality_report", cache_payload)
        cached = result_cache.get(cache_key) if req.use_cache else None
        if cached is not None:
            return ok(cached, msg="质量评估完成（缓存命中）", confidence=cached["combined_confidence"])
        result = QualityPipeline.process_single_question(
            req.question, question_pool=req.question_pool or []
        )
        store.record_quality_report(result)
        if req.use_cache:
            result_cache.set(cache_key, result)
        return ok(result, msg="质量评估完成", confidence=result["combined_confidence"])
    except Exception as exc:
        logger.exception(f"[quality_report] 处理失败: {exc}")
        return fail(str(exc))


@app.post("/api/quality/report/batch", response_model=BaseResponse, summary="批量质量报告")
def batch_quality_report(req: BatchQualityReportRequest):
    try:
        cache_payload = req.model_dump(mode="json", exclude={"use_cache"})
        cache_key = result_cache.make_key("quality_report_batch", cache_payload)
        cached = result_cache.get(cache_key) if req.use_cache else None
        if cached is not None:
            return ok(cached, msg=f"批量评估完成 {len(cached)} 题（缓存命中）")
        results = QualityPipeline.batch_process(req.questions)
        for report in results:
            store.record_quality_report(report)
        if req.use_cache:
            result_cache.set(cache_key, results)
        return ok(results, msg=f"批量评估完成 {len(results)} 题")
    except Exception as exc:
        logger.exception(f"[batch_quality_report] 处理失败: {exc}")
        return fail(str(exc))
@app.post(
    "/api/cache/prewarm",
    response_model=BaseResponse,
    summary="预热演示题目验证与校准缓存",
)
def prewarm_cache(req: CachePrewarmRequest):
    decisions = store.latest_decisions()
    details = []
    if req.paper_id:
        paper = store.get_paper(req.paper_id)
        if not paper:
            return fail("试卷不存在")
        for item in (paper.get("result") or {}).get("selected_items", []):
            record = question_bank.get(item["question_id"])
            if record:
                question = detail_to_mc_question(record)
                if question:
                    details.append(question)
    else:
        for record in question_bank.records:
            if (
                record.get("source_type") == "kg_rag_deterministic_fallback"
                or record.get("is_placeholder")
            ):
                continue
            question = detail_to_mc_question(record)
            if question:
                details.append(question)
            if len(details) >= req.limit:
                break
    details = details[: req.limit]
    for question in details:
        validate_req = ValidateQuestionRequest(
            question=question,
            question_pool=[],
            use_cache=True,
        )
        validate_resp = _validate_agent.run(validate_req)
        validate_payload = validate_req.model_dump(
            mode="json",
            exclude={"use_cache"},
        )
        result_cache.set(
            result_cache.make_key("question_validate", validate_payload),
            agent_response(
                ValidateQuestionResponse,
                validate_resp,
            ).model_dump(mode="json"),
        )
        calibrate_req = CalibrateDifficultyRequest(
            questions=[question],
            use_cache=True,
        )
        calibrate_resp = _calibrate_agent.run(calibrate_req)
        calibrate_payload = calibrate_req.model_dump(
            mode="json",
            exclude={"use_cache"},
        )
        result_cache.set(
            result_cache.make_key("question_calibrate", calibrate_payload),
            agent_response(
                CalibrateDifficultyResponse,
                calibrate_resp,
            ).model_dump(mode="json"),
        )
    return ok(
        {
            "question_count": len(details),
            "question_ids": [question.question_id for question in details],
            "cache_size": len(result_cache),
        },
        msg=f"缓存预热完成：{len(details)} 题",
        confidence=1.0,
    )


WEB_DIR = ROOT_DIR / "cxj-frontend" / "web"
if WEB_DIR.exists():
    app.mount("/app", StaticFiles(directory=str(WEB_DIR), html=True), name="web")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/app/")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
