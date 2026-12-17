from __future__ import annotations

import sys
import uuid
import csv
import json
import copy
from collections import Counter
from io import StringIO
from pathlib import Path
from typing import Any, Optional

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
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
from app.paper_order import order_items_by_ids, order_items_by_sample_structure, reorder_paper_result
from app.exam_analysis import extract_text_from_file
from app.generated_question_bank import generated_question_bank
from core.generation_fallback import generation_fallback
from core.knowledge_input import resolve_kp_values
from utils.cache import result_cache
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
    ExamAnalysisData,
    ExportRequest,
    ExportReservation,
    GenerationConstraints,
    GenerationResult,
    GenerationReviewRequest,
    MetricsDashboardData,
    PaperOrderRequest,
    PersonalizedPracticeRequest,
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
    request_id = request.headers.get("X-Request-ID") or new_request_id("api")
    request.state.request_id = request_id
    with request_context(request_id):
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


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    request_id = (
        request.headers.get("X-Request-ID")
        or getattr(request.state, "request_id", "-")
    )
    logger.exception(f"[api] 未处理异常: {exc}")
    response = JSONResponse(
        status_code=200,
        content={
            "success": False,
            "data": None,
            "msg": f"服务内部错误：{exc}（request_id={request_id}）",
            "confidence": None,
        },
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


def detail_to_mc_question(
    record: dict, decisions: dict[str, str] | None = None
) -> MCQuestion | None:
    detail = question_bank.to_detail(
        record, decisions if decisions is not None else store.latest_decisions()
    )
    if not detail.options:
        return None
    return MCQuestion(
        question_id=detail.question_id,
        question_type=QuestionType.SINGLE_CHOICE,
        stem=detail.stem_text,
        options={option.label: option.text for option in detail.options},
        answer=detail.answer,
        knowledge_point=(
            detail.primary_kp_name
            or (
                detail.knowledge_points[0].kp_name
                if detail.knowledge_points
                else "未标注知识点"
            )
        ),
        difficulty=detail.difficulty or "medium",
        bloom_level=detail.bloom_level or "understand",
        misconception_tag=(
            detail.misconception_tags[0].tag_name
            if detail.misconception_tags
            else None
        ),
        analysis=detail.explanation_text,
        source=detail.source_type or "frozen_408",
        primary_kp_id=detail.primary_kp_id or "",
        misconception_tag_id=(
            detail.misconception_tags[0].tag_id
            if detail.misconception_tags
            else None
        ),
        subject=detail.subject,
        year=detail.year,
        question_number=detail.question_number,
        generation_status=detail.generation_status or "passed",
        validation_status=detail.validation_status or "passed",
        source_type=detail.source_type or "",
        is_placeholder=detail.is_placeholder,
        placeholder_reason=(
            "kg_rag_deterministic_fallback"
            if detail.source_type == "kg_rag_deterministic_fallback"
            else None
        ),
    )


def available_question_pool(include_blind_test: bool = False) -> list[MCQuestion]:
    """构建 184 道可用题池，过滤占位题与规则回退题。"""
    questions: list[MCQuestion] = []
    decisions = store.latest_decisions()
    for record in question_bank.records:
        if record.get("is_placeholder"):
            continue
        if record.get("source_type") == "kg_rag_deterministic_fallback":
            continue
        if not include_blind_test and int(record.get("year") or 0) == 2026:
            continue
        if record.get("validation_status") not in {None, "passed"}:
            continue
        question = detail_to_mc_question(record, decisions)
        if question is not None and not question.is_placeholder:
            questions.append(question)
    return questions


def mc_question_to_export_detail(question: MCQuestion) -> dict:
    """把 MCQuestion 转换成导出/展示所需详情结构。"""
    stem = question.stem or ""
    options = [
        {"label": label, "text": text}
        for label, text in sorted((question.options or {}).items())
    ]
    type_label = {
        "single_choice": "单选题",
        "multiple_choice": "单选题",
        "short_answer": "综合应用题",
        "programming": "综合应用题",
    }.get(question.question_type.value, question.question_type.value)
    tags = (
        [
            {
                "tag_id": question.misconception_tag_id or "",
                "tag_name": question.misconception_tag or question.misconception_tag_id or "",
            }
        ]
        if (question.misconception_tag_id or question.misconception_tag)
        else []
    )
    return {
        "question_id": question.question_id or "",
        "year": question.year or 0,
        "question_number": question.question_number or 0,
        "question_type": type_label,
        "subject": question.subject or "",
        "stem_preview": stem if len(stem) <= 160 else f"{stem[:157]}...",
        "stem_text": stem,
        "options": options,
        "answer": question.answer,
        "explanation_text": question.analysis or "",
        "knowledge_points": [
            {
                "kp_id": question.primary_kp_id or "",
                "kp_name": question.knowledge_point or "",
            }
        ],
        "primary_kp_id": question.primary_kp_id or "",
        "primary_kp_name": question.knowledge_point or "",
        "difficulty": question.difficulty.value,
        "bloom_level": question.bloom_level.value,
        "source_type": question.source_type or question.source or "kg_rag_generated",
        "generation_status": question.generation_status or "passed",
        "validation_status": question.validation_status or "passed",
        "is_placeholder": bool(question.is_placeholder),
        "misconception_tags": tags,
        "images": [],
        "image_resources": [],
        "answer_available": True,
    }


def apply_irt_calibration_to_result(
    result, target_distribution=None, source_records: dict[str, dict] | None = None
):
    if not result.selected_items:
        return result
    questions = []
    skipped = 0
    for item in result.selected_items:
        record = question_bank.get(item.question_id)
        if not record and source_records:
            record = source_records.get(str(item.question_id))
        question = detail_to_mc_question(record) if record else None
        if question:
            questions.append(question)
        else:
            # 生成批次题目不在冻结题库中：直接由结果快照构造 MCQuestion 供校准 Agent 使用
            selected = item.model_dump() if hasattr(item, "model_dump") else dict(item)
            options = {
                str(option.get("label")): str(option.get("text") or "")
                for option in (selected.get("options") or [])
                if isinstance(option, dict) and option.get("label")
            }
            stem = str(selected.get("stem_text") or selected.get("stem_preview") or "")
            if len(options) >= 2 and stem:
                try:
                    questions.append(
                        MCQuestion(
                            question_id=str(selected.get("question_id") or ""),
                            question_type=QuestionType.SINGLE_CHOICE,
                            stem=stem,
                            options=options,
                            answer=str(selected.get("answer") or "A"),
                            knowledge_point=str(
                                selected.get("primary_kp_name")
                                or selected.get("knowledge_point")
                                or "未标注知识点"
                            ),
                            difficulty=selected.get("difficulty") or "medium",
                            bloom_level=selected.get("bloom_level") or "understand",
                            analysis=str(selected.get("explanation_text") or ""),
                            source=str(selected.get("source_type") or "generated"),
                            primary_kp_id=str(selected.get("primary_kp_id") or ""),
                            subject=str(selected.get("subject") or ""),
                            source_type=str(selected.get("source_type") or "kg_rag_generated"),
                            validation_status=str(selected.get("validation_status") or "passed"),
                        )
                    )
                    continue
                except Exception:
                    pass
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
        key: float(value)
        for key, value in (target_distribution or {}).items()
        if key in {"easy", "medium", "hard"}
        and value is not None
        and float(value) >= 0
    } or {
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
        message="文件已保存",
    )
    return ok(dump_model(result), msg="ok", confidence=1.0)


@app.post(
    "/api/exams/{upload_id}/analyze",
    response_model=BaseResponse,
    summary="分析已上传样例卷并持久化分析结果",
)
def analyze_exam(
    upload_id: str,
    payload: Optional[dict] = Body(default=None),
    force: bool = Query(default=False),
):
    upload = store.get_upload(upload_id)
    if not upload:
        return fail("上传记录不存在")
    raw_force = payload.get("force") if isinstance(payload, dict) else False
    body_force = raw_force is True or str(raw_force).strip().lower() in {"1", "true", "yes"}
    effective_force = bool(force or body_force)
    if not effective_force:
        existing = store.get_latest_exam_analysis(upload_id)
        if existing and existing.get("status") == "completed":
            try:
                return ok(
                    dump_model(ExamAnalysisData(**existing)),
                    msg="复用已有样卷分析结果",
                    confidence=0.9,
                )
            except Exception:
                pass
    stored_path = UPLOAD_DIR / str(upload.get("stored_name") or "")
    try:
        text = extract_text_from_file(stored_path)
        analysis = _parse_agent.analyze_text(
            text,
            upload.get("subject") or "408 计算机学科专业基础",
        )
    except Exception as exc:
        logger.warning(f"[exam_analyze] 样卷分析失败 upload_id={upload_id}: {exc}")
        store.update_upload_status(upload_id, "analysis_failed")
        return fail(f"样卷分析失败：{exc}")
    analysis_id = f"analysis-{uuid.uuid4().hex}"
    payload = {
        **analysis,
        "upload_id": upload_id,
        "analysis_id": analysis_id,
        "status": "completed",
    }
    try:
        saved = store.save_exam_analysis(
            analysis_id=analysis_id,
            upload_id=upload_id,
            status="completed",
            result=payload,
        )
        store.update_upload_status(upload_id, "analyzed")
    except Exception as exc:
        logger.exception(f"[exam_analyze] 分析结果落库失败: {exc}")
        return fail(f"样卷分析结果保存失败：{exc}")
    data = dump_model(ExamAnalysisData(**saved))
    return ok(data, msg="样卷分析完成", confidence=0.9)


@app.get(
    "/api/exams/{upload_id}/analysis",
    response_model=BaseResponse,
    summary="查询已上传样例卷的最新分析结果",
)
def get_exam_analysis(upload_id: str):
    upload = store.get_upload(upload_id)
    if not upload:
        return fail("上传记录不存在")
    analysis = store.get_latest_exam_analysis(upload_id)
    if not analysis:
        return fail("该样卷尚未完成分析，请先调用 /api/exams/{upload_id}/analyze")
    return ok(dump_model(ExamAnalysisData(**analysis)), msg="ok", confidence=0.9)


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
        context = store.find_generation_item(question_id)
        if not context:
            return fail("题目不存在")
        if mvp_only:
            return fail("题目不在 MVP 冻结题集中")
        _, detail = _generation_detail_and_record(
            context["job_id"], context["item"], context["index"]
        )
        return ok(dump_model(detail))
    if mvp_only and question_id not in question_bank.mvp_ids:
        return fail("题目不在 MVP 冻结题集中")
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
    # 兼容旧前端审核页：优先合并最近一次 AI 生成批次中尚未审核的题目，
    # 让 /api/reviews/pending -> /api/questions/{id}/review 真正审核当前批次。
    combined_items = []
    generated_pending_ids: set[str] = set()
    generated_review_count = 0
    latest_job = store.latest_generation_job()
    if latest_job:
        job_id = latest_job["job_id"]
        latest_reviews = store.latest_generation_reviews(job_id)
        generated_review_count = len(latest_reviews)
        batch_decisions = {
            str(qid): str(row.get("decision") or "")
            for qid, row in latest_reviews.items()
            if row.get("decision") in {"approve", "reject"}
        }
        normalized_type = question_bank._normalize_type_filter(question_type)
        for index, item in enumerate(latest_job["result"].get("items") or [], start=1):
            if not isinstance(item, dict) or item.get("is_placeholder"):
                continue
            question_id = str(item.get("question_id") or "")
            if not question_id:
                continue
            review = latest_reviews.get(question_id)
            if review and review.get("decision") in {"approve", "reject"}:
                continue
            record = _generation_item_to_record(item, index)
            record["review_status"] = "pending_review"
            record["review_decision"] = None
            if subject and record.get("subject") != subject:
                continue
            if normalized_type and question_bank._question_type(record) != normalized_type:
                continue
            generated_pending_ids.add(question_id)
            combined_items.append(
                question_bank.to_list_item(record, batch_decisions)
            )
    records = [
        record
        for record in question_bank.records
        if record["id"] not in generated_pending_ids
        and decisions.get(record["id"]) not in {"approve", "reject"}
        and (not subject or record["subject"] == subject)
        and (not question_type or record["question_type"] == question_type)
    ]
    records.sort(key=lambda record: (record["year"], record["question_number"]), reverse=True)
    combined_items.extend(
        question_bank.to_list_item(record, decisions) for record in records
    )
    total = len(combined_items)
    start = (page - 1) * page_size
    items = combined_items[start : start + page_size]
    data = QuestionPageData(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
        stats={
            "latest_reviews": len(decisions) + generated_review_count,
            "generation_pending": len(combined_items) - len(records),
        },
    )
    return ok(dump_model(data))


@app.post(
    "/api/questions/{question_id}/review",
    response_model=BaseResponse,
    summary="提交人工审核决定",
)
def review_question(question_id: str, req: ReviewCreateRequest):
    context = store.find_generation_item(question_id)
    if context:
        item = context["item"]
        if item.get("is_placeholder"):
            return fail("占位题不能进入人工审核")
        if req.decision.value in {"reject", "return"} and not (req.reason_code or req.comment):
            return fail("拒绝或退回时必须填写原因")
        # 新批次审核口径只保留 approve / reject；旧前端「退回修改」映射为 reject。
        batch_decision = "approve" if req.decision.value == "approve" else "reject"
        reason_code = req.reason_code or (
            "return_to_revision" if req.decision.value == "return" else None
        )
        stored = store.add_generation_review(
            job_id=context["job_id"],
            question_id=question_id,
            decision=batch_decision,
            reason_code=reason_code,
            comment=req.comment,
            reviewer=req.reviewer,
        )
        if question_bank.get(question_id):
            # 该题同时存在于冻结题库时，同步旧题库审核决策，避免旧前端待审队列重复出现。
            store.add_review(
                question_id=question_id,
                decision=req.decision.value,
                reason_code=reason_code,
                comment=req.comment,
                reviewer=req.reviewer,
            )
        question_ids = _generation_question_ids(context["job"]["result"])
        payload = {
            "review_id": stored["review_id"],
            "question_id": stored["question_id"],
            "decision": req.decision.value,
            "reason_code": stored.get("reason_code"),
            "comment": stored.get("comment"),
            "reviewer": stored["reviewer"],
            "created_at": stored["created_at"],
            "job_id": context["job_id"],
            "review_status": "approved" if batch_decision == "approve" else "rejected",
            "review_summary": store.generation_review_summary(
                context["job_id"], question_ids
            ),
        }
        return ok(payload, msg="审核结果已保存", confidence=1.0)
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
    context = store.find_generation_item(question_id)
    if context:
        rows = store.generation_review_history(context["job_id"], question_id)
        if rows:
            return ok(rows)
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
    if not req.knowledge_points and req.selected_kp_ids:
        req = req.model_copy(
            update={"knowledge_points": list(req.selected_kp_ids)}
        )
    type_aliases = {
        "single_choice": "单选题",
        "multiple_choice": "单选题",
        "short_answer": "综合应用题",
        "programming": "综合应用题",
    }
    normalized_types = [
        type_aliases.get(str(item), str(item)) for item in (req.question_types or [])
    ]
    if not normalized_types:
        normalized_types = ["单选题"]
    if normalized_types != req.question_types:
        req = req.model_copy(update={"question_types": normalized_types})
    if req.knowledge_points:
        resolved_points = resolve_kp_values(req.knowledge_points)
        req = req.model_copy(
            update={"knowledge_points": [item.kp_id for item in resolved_points]}
        )
    if req.question_type_counts:
        normalized_type_counts = {
            type_aliases.get(str(key), str(key)): int(value)
            for key, value in req.question_type_counts.items()
            if int(value) > 0
        }
        normalized_kp_by_type = {
            type_aliases.get(str(key), str(key)): [
                str(item) for item in values or [] if str(item)
            ]
            for key, values in (req.knowledge_points_by_type or {}).items()
            if type_aliases.get(str(key), str(key)) in normalized_type_counts
        }
        normalized_kp_by_type = {
            key: [item.kp_id for item in resolve_kp_values(values)]
            for key, values in normalized_kp_by_type.items()
        }
        req = req.model_copy(
            update={
                "question_types": [
                    key for key in normalized_types if key in normalized_type_counts
                ],
                "question_type_counts": normalized_type_counts,
                "knowledge_points_by_type": normalized_kp_by_type,
                "count": sum(normalized_type_counts.values()),
                "knowledge_points": sorted(
                    {
                        item
                        for values in normalized_kp_by_type.values()
                        for item in values
                    }
                )
                or req.knowledge_points,
            }
        )
    job_id = f"generation-{uuid.uuid4().hex}"
    try:
        decisions = store.latest_decisions()
    except Exception as exc:  # 运行时存储异常不应导致生成接口 500
        logger.warning(f"[generation] 读取审核决策失败，使用空决策：{exc}")
        decisions = {}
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
    try:
        retrieval_mode, _ = rag_search.search(
            retrieval_query,
            top=1,
            subject=req.subject,
            kp_ids=set(req.knowledge_points),
            difficulty=req.difficulty,
            misconception_tag_ids=set(req.misconception_tag_ids),
        )
    except Exception as exc:
        logger.warning(f"[generation] RAG 检索失败：{exc}")
        retrieval_mode = "none"

    # P5 三级兜底：LLM 实时生成 → 预生成缓存题 → 冻结题库。
    try:
        outcome = generation_fallback.generate(req, decisions, job_id=job_id)
        items = [item for item in outcome.items if not item.is_placeholder]
        items = items[: req.count]
        source = outcome.source if items else None
        mode = outcome.mode if items else "generation_failed"
        note = outcome.note
        if items and source:
            for item in items:
                if not item.source:
                    item.source = source  # type: ignore[attr-defined]
    except Exception as exc:
        logger.exception(f"[generation] 三级兜底调度异常：{exc}")
        items = []
        source = None
        mode = "generation_error"
        note = f"生成失败：{exc}"

    # 接口层最终防线：任何来源都不得返回占位题
    items = [item for item in items if not item.is_placeholder]
    for item in items:
        # v5 口径：validation_status=passed 仅代表自动校验，人工审核初始均为 pending
        item.review_status = "pending_review"
        item.review_decision = None
    if not items and not note:
        note = "生成失败：当前约束下没有可用题目，请放宽学科、知识点、难度或年份条件。"

    result = GenerationResult(
        job_id=job_id,
        status="completed" if items else "failed",
        mode=mode,
        requested=req,
        question_ids=[item.question_id for item in items],
        items=items,
        selected_count=len(items),
        retrieval_mode=retrieval_mode,
        retrieval_query=retrieval_query,
        note=note,
        created_at=utc_now(),
        source=source,
        upload_id=req.upload_id,
        analysis_id=req.analysis_id,
    )
    try:
        store.save_generation_job(
            job_id=result.job_id,
            status=result.status,
            mode=result.mode,
            request=dump_model(req),
            result=dump_model(result),
        )
    except Exception as exc:
        logger.warning(f"[generation] 生成任务落库失败：{exc}")
    if items:
        return ok(dump_model(result), msg=result.note, confidence=0.5)
    # 失败时仍返回可展示的 GenerationResult，同时以标准失败结构通知前端
    return BaseResponse(
        success=False,
        data=dump_model(result),
        msg=result.note,
        confidence=0.0,
    )


def _generation_question_ids(result: dict) -> list[str]:
    ids: list[str] = []
    for item in result.get("items") or []:
        if isinstance(item, dict):
            question_id = item.get("question_id")
            if question_id:
                ids.append(str(question_id))
    if not ids:
        ids = [str(item) for item in (result.get("question_ids") or []) if item]
    return ids


def _enrich_generation_result(job_id: str, result: dict) -> dict:
    enriched = copy.deepcopy(result)
    latest = store.latest_generation_reviews(job_id)
    for item in enriched.get("items") or []:
        if not isinstance(item, dict):
            continue
        question_id = str(item.get("question_id") or "")
        review = latest.get(question_id)
        if review:
            item["review_status"] = (
                "approved" if review.get("decision") == "approve" else "rejected"
            )
            item["review_decision"] = review.get("decision")
        else:
            item["review_status"] = "pending_review"
            item["review_decision"] = None
    enriched["review_summary"] = store.generation_review_summary(
        job_id,
        _generation_question_ids(enriched),
    )
    return enriched


@app.post(
    "/api/generation/{job_id}/review",
    response_model=BaseResponse,
    summary="审核当前生成批次题目",
)
def review_generation_question(job_id: str, req: GenerationReviewRequest):
    job = store.get_generation_job(job_id)
    if not job:
        return fail("生成任务不存在")
    result = job.get("result") or {}
    question_ids = _generation_question_ids(result)
    if req.question_id not in question_ids:
        return fail("题目不属于当前生成批次")
    target_item = next(
        (
            item
            for item in (result.get("items") or [])
            if isinstance(item, dict)
            and str(item.get("question_id") or "") == req.question_id
        ),
        None,
    )
    if target_item and target_item.get("is_placeholder"):
        return fail("占位题不能进入人工审核")
    decision = str(req.decision or "").strip().lower()
    if decision not in {"approve", "reject"}:
        return fail("decision 只允许 approve 或 reject")
    if decision == "reject" and not (
        (req.reason_code or "").strip() or (req.comment or "").strip()
    ):
        return fail("拒绝时必须填写 reason_code 或 comment")
    if not (req.reviewer or "").strip():
        return fail("reviewer 不能为空")
    record = store.add_generation_review(
        job_id=job_id,
        question_id=req.question_id,
        decision=decision,
        reason_code=req.reason_code,
        comment=req.comment,
        reviewer=req.reviewer,
    )
    summary = store.generation_review_summary(job_id, question_ids)
    data = {
        **record,
        "review_status": "approved" if decision == "approve" else "rejected",
        "review_summary": summary,
    }
    return ok(data, msg="审核结果已保存", confidence=1.0)


@app.get(
    "/api/generation/{job_id}",
    response_model=BaseResponse,
    summary="查询生成任务与结果",
)
def get_generation(job_id: str):
    job = store.get_generation_job(job_id)
    if not job:
        return fail("生成任务不存在")
    return ok(
        _enrich_generation_result(job_id, job["result"]),
        msg="ok",
        confidence=0.5,
    )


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
    decisions = store.latest_decisions()
    result = question_bank.compose(params, decisions)
    if params.use_irt_calibration:
        result = apply_irt_calibration_to_result(result, params.difficulty_distribution)
    result.selected_items = order_items_by_sample_structure(result.selected_items)
    result.notes.append("展示顺序已按样卷结构：单选题在前，综合题在后。")
    stored_result = dump_model(result)
    # P-08：保存预览时的题目快照，导出直接读取同一份快照，避免预览/导出不一致。
    stored_result["export_items"] = _selected_export_items(result, decisions)
    store.save_paper(
        paper_id=result.paper_id,
        title=result.paper_title,
        parameters=dump_model(params),
        result=stored_result,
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


def _selected_export_items(
    result,
    decisions: dict[str, str],
    source_items: dict[str, dict] | None = None,
) -> list[dict]:
    """按预览 selected_items 顺序生成导出明细快照（过滤占位题）。"""
    snapshots: list[dict] = []
    for selected in result.selected_items:
        question_id = str(selected.question_id)
        detail: dict | None = None
        if source_items and question_id in source_items:
            detail = copy.deepcopy(source_items[question_id])
        else:
            record = question_bank.get(question_id)
            if record and not record.get("is_placeholder"):
                detail = dump_model(question_bank.to_detail(record, decisions))
        if not detail or detail.get("is_placeholder"):
            continue
        snapshots.append(detail)
    return snapshots


def _generation_item_to_record(item: dict, index: int) -> dict:
    """把生成批次的 QuestionDetail 转成组卷可用的题库行字典。"""
    knowledge_points = item.get("knowledge_points") or []
    kp_ids = [
        str(kp.get("kp_id"))
        for kp in knowledge_points
        if isinstance(kp, dict) and kp.get("kp_id")
    ]
    primary_kp_id = str(item.get("primary_kp_id") or (kp_ids[0] if kp_ids else ""))
    primary_kp_name = str(
        item.get("primary_kp_name")
        or next(
            (
                kp.get("kp_name", "")
                for kp in knowledge_points
                if isinstance(kp, dict)
                and str(kp.get("kp_id") or "") == primary_kp_id
            ),
            "",
        )
    )
    if not knowledge_points and primary_kp_id:
        knowledge_points = [{"kp_id": primary_kp_id, "kp_name": primary_kp_name}]
    if not kp_ids and primary_kp_id:
        kp_ids = [primary_kp_id]
    question_id = str(item.get("question_id") or "")
    difficulty = item.get("difficulty") or item.get("difficulty_level")
    misconception_tags = item.get("misconception_tags") or []
    first_tag = misconception_tags[0] if misconception_tags and isinstance(misconception_tags[0], dict) else {}
    misconception_tag_id = item.get("misconception_tag_id") or first_tag.get("tag_id")
    misconception_tag = item.get("misconception_tag") or first_tag.get("tag_name")
    return {
        "id": question_id,
        "question_id": question_id,
        "year": int(item.get("year") or 0),
        "question_number": int(item.get("question_number") or index),
        "question_type": item.get("question_type") or "单选题",
        "subject": item.get("subject") or "408 计算机学科专业基础",
        "stem_text": item.get("stem_text") or item.get("stem_preview") or "",
        "options": item.get("options") or [],
        "answer": item.get("answer") or "",
        "explanation_text": item.get("explanation_text") or item.get("analysis") or "",
        "knowledge_points": knowledge_points,
        "knowledge_point_ids": kp_ids,
        "primary_kp_id": primary_kp_id,
        "primary_kp_name": primary_kp_name,
        "difficulty": difficulty,
        "difficulty_level": difficulty,
        "bloom_level": item.get("bloom_level") or "understand",
        "tags": item.get("tags") or [],
        "images": item.get("images") or [],
        "answer_available": item.get("answer_available", True),
        "is_placeholder": bool(item.get("is_placeholder")),
        "source_type": item.get("source_type") or "kg_rag_generated",
        "generation_status": item.get("generation_status") or "llm_cached",
        "validation_status": item.get("validation_status") or "passed",
        "review_status": "approved",
        "review_decision": "approve",
        "misconception_tag_id": misconception_tag_id,
        "misconception_tag": misconception_tag,
    }


def _generation_detail_and_record(
    job_id: str, item: dict, index: int
) -> tuple[dict, Any]:
    """把生成批次条目转成题库行与 QuestionDetail（供兼容审核/详情接口）。"""
    latest_reviews = store.latest_generation_reviews(job_id)
    decisions = {
        str(qid): str(row.get("decision") or "")
        for qid, row in latest_reviews.items()
        if row.get("decision") in {"approve", "reject"}
    }
    record = _generation_item_to_record(item, index)
    question_id = str(record["id"])
    review = latest_reviews.get(question_id)
    if review and review.get("decision") == "approve":
        record["review_status"] = "approved"
        record["review_decision"] = "approve"
    elif review and review.get("decision") == "reject":
        record["review_status"] = "rejected"
        record["review_decision"] = "reject"
    else:
        record["review_status"] = "pending_review"
        record["review_decision"] = None
    detail = question_bank.to_detail(record, decisions)
    return record, detail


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
    if req.generation_job_id or req.generation_job_ids:
        return _personalized_preview_from_generation_job(req, weights)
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
    decisions = store.latest_decisions()
    result = question_bank.compose(params, decisions)
    if params.use_irt_calibration:
        result = apply_irt_calibration_to_result(result, params.difficulty_distribution)
    stored_result = dump_model(result)
    stored_result["export_items"] = _selected_export_items(result, decisions)
    store.save_paper(
        paper_id=result.paper_id,
        title=result.paper_title,
        parameters=dump_model(params),
        result=stored_result,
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


def _personalized_preview_from_generation_job(
    req: PersonalizedPracticeRequest,
    weights: dict[str, float],
) -> BaseResponse:
    job_ids = [
        str(item)
        for item in (req.generation_job_ids or ([req.generation_job_id] if req.generation_job_id else []))
        if str(item or "").strip()
    ]
    if not job_ids:
        return fail("请提供 generation_job_ids")
    job_ids = list(dict.fromkeys(job_ids))
    jobs: list[dict] = []
    for job_id in job_ids:
        job = store.get_generation_job(job_id)
        if not job:
            return fail(f"生成任务不存在：{job_id}")
        jobs.append(job)
    approved_items: list[dict] = []
    source_by_id: dict[str, dict] = {}
    upload_id = ""
    analysis_id = ""
    for job_id, job in zip(job_ids, jobs):
        job_result = job.get("result") or {}
        latest_reviews = store.latest_generation_reviews(job_id)
        upload_id = upload_id or job_result.get("upload_id") or job.get("request", {}).get("upload_id")
        analysis_id = analysis_id or job_result.get("analysis_id") or job.get("request", {}).get("analysis_id")
        for item in job_result.get("items") or []:
            if not isinstance(item, dict):
                continue
            question_id = str(item.get("question_id") or "")
            review = latest_reviews.get(question_id)
            if not review or review.get("decision") != "approve":
                continue
            if item.get("is_placeholder") or question_id in source_by_id:
                continue
            snapshot = copy.deepcopy(item)
            snapshot["review_status"] = "approved"
            snapshot["review_decision"] = "approve"
            approved_items.append(snapshot)
            source_by_id[question_id] = snapshot
    if not approved_items:
        return BaseResponse(
            success=False,
            data=None,
            msg="当前审核批次没有 approved 题目，无法组卷",
            confidence=0.0,
        )
    if req.weak_knowledge_weights and not weights:
        return fail("请至少提供一个有效知识点 ID 和权重")
    batch_decisions = {
        str(item.get("question_id")): "approve" for item in approved_items
    }
    records = [
        _generation_item_to_record(item, index)
        for index, item in enumerate(approved_items, start=1)
    ]
    if req.subject:
        subject_ratios = {req.subject: 1.0}
    else:
        subject_ratios = {
            "数据结构": 0.25,
            "计算机组成原理": 0.25,
            "操作系统": 0.25,
            "计算机网络": 0.25,
        }
    normalized_scores = {"单选题": 2.0, "综合应用题": 10.0}
    for key, value in req.score_per_type.items():
        if key in normalized_scores and float(value) > 0:
            normalized_scores[key] = float(value)
    type_counter: Counter[str] = Counter()
    for item in approved_items:
        raw_type = str(item.get("question_type") or "")
        type_counter["综合应用题" if raw_type in {"short_answer", "综合应用题"} else "单选题"] += 1
    approved_total = max(1, len(approved_items))
    question_type_ratios = {
        key: value / approved_total
        for key, value in type_counter.items()
    }
    params = ComposeParameters(
        paper_title=req.paper_title,
        total_score=req.total_score,
        question_count=req.question_count,
        subject_ratios=subject_ratios,
        question_type_ratios=question_type_ratios,
        difficulty_distribution={"easy": 0.3, "medium": 0.5, "hard": 0.2},
        knowledge_point_ids=sorted(weights),
        year_from=2009,
        year_to=2025,
        ratio_basis="question_count",
        score_per_type=normalized_scores,
        time_limit=req.time_limit,
        include_blind_test=req.include_blind_test,
        include_fallback=req.include_fallback,
        personalization_weights=weights,
        only_approved=True,
        seed=req.seed,
    )
    result = question_bank.compose(
        params,
        batch_decisions,
        candidate_records=records,
    )
    if params.use_irt_calibration:
        result = apply_irt_calibration_to_result(
            result,
            params.difficulty_distribution,
            source_records={str(row["id"]): row for row in records},
        )
    result.constraint_report.append(
        ConstraintCheck(
            name="只使用 approved 题",
            expected=True,
            actual=True,
            passed=True,
            message="仅使用当前生成批次 approved 且非占位题组卷",
        )
    )
    result.generation_job_id = job_ids[0]
    result.generation_job_ids = job_ids
    result.upload_id = upload_id
    result.analysis_id = analysis_id
    for selected_item in result.selected_items:
        if selected_item.question_type in {"单选题", "multiple_choice"}:
            selected_item.question_type = "single_choice"
        elif selected_item.question_type in {"综合应用题", "programming"}:
            selected_item.question_type = "short_answer"
    result.selected_items = order_items_by_sample_structure(result.selected_items)
    result.notes.append("展示顺序已按样卷结构：单选题在前，综合题在后。")
    stored_result = dump_model(result)
    stored_result["export_items"] = _selected_export_items(
        result,
        batch_decisions,
        source_items=source_by_id,
    )
    parameters_payload = dump_model(params)
    parameters_payload["generation_job_id"] = job_ids[0]
    parameters_payload["generation_job_ids"] = job_ids
    store.save_paper(
        paper_id=result.paper_id,
        title=result.paper_title,
        parameters=parameters_payload,
        result=stored_result,
    )
    return BaseResponse(
        success=result.question_count_actual > 0,
        data=dump_model(result),
        msg=(
            f"已使用 {len(job_ids)} 个审核批次中的 {result.question_count_actual} 道 approved 题完成组卷"
            if result.question_count_actual
            else "当前批次没有可用 approved 题目"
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


@app.post(
    "/api/papers/{paper_id}/order",
    response_model=BaseResponse,
    summary="调整试卷题目展示与导出顺序",
)
def order_paper(paper_id: str, payload: PaperOrderRequest):
    paper = store.get_paper(paper_id)
    if not paper:
        return fail("试卷不存在")
    result = paper.get("result") or {}
    if not result.get("selected_items"):
        return fail("当前试卷没有可排序题目")
    try:
        ordered_result = reorder_paper_result(
            result,
            order_mode=payload.order_mode,
            question_order=payload.question_order,
        )
    except ValueError as exc:
        return fail(str(exc))

    ordered_parameters = dict(paper.get("parameters") or {})
    ordered_parameters["question_order_mode"] = payload.order_mode
    ordered_parameters["custom_question_order"] = (
        list(payload.question_order) if payload.order_mode == "custom" else []
    )
    store.save_paper(
        paper_id=paper_id,
        title=paper.get("title") or "",
        parameters=ordered_parameters,
        result=ordered_result,
    )
    updated_paper = store.get_paper(paper_id)
    return ok(
        updated_paper,
        msg="已按样卷结构排序" if payload.order_mode == "sample_structure" else "已保存自定义排序",
    )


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
    result_data = paper.get("result") or {}
    stored_export_items = result_data.get("export_items")
    if isinstance(stored_export_items, list) and stored_export_items:
        for item in stored_export_items:
            if not isinstance(item, dict):
                continue
            if item.get("is_placeholder"):
                continue
            details.append(item)
    else:
        for item in result_data.get("selected_items", []):
            record = question_bank.get(item.get("question_id"))
            if record and not record.get("is_placeholder"):
                details.append(
                    dump_model(question_bank.to_detail(record, decisions))
                )
            elif (
                isinstance(item, dict)
                and item.get("stem_text")
                and not item.get("is_placeholder")
            ):
                details.append(item)
    details = [item for item in details if not item.get("is_placeholder")]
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
    resp = _validate_agent.run(req)
    if resp.success and resp.data:
        store.record_validation(
            req.question.question_id or "temp",
            resp.data.model_dump(mode="json"),
        )
    return agent_response(ValidateQuestionResponse, resp)


@app.post("/api/question/calibrate", response_model=CalibrateDifficultyResponse, summary="IRT难度校准")
def calibrate_difficulty(req: CalibrateDifficultyRequest):
    return agent_response(CalibrateDifficultyResponse, _calibrate_agent.run(req))


@app.post("/api/paper/compose", response_model=ComposePaperResponse, summary="按蓝图约束组卷")
def compose_paper(req: ComposePaperRequest):
    try:
        if not req.question_pool:
            # 未显式提供题目池时，从 184 道可用冻结题库中选题（自动过滤占位题）
            req = req.model_copy(
                update={"question_pool": available_question_pool()}
            )
        resp = _compose_agent.run(req)
        if resp.success and resp.data is not None:
            paper = resp.data
            export_items = [
                mc_question_to_export_detail(question)
                for question in paper.questions
            ]
            paper_id = paper.paper_id or f"paper-{uuid.uuid4().hex}"
            paper.paper_id = paper_id
            result_payload = {
                "paper_id": paper_id,
                "paper_title": paper.paper_title,
                "question_count_requested": req.blueprint.total_question_count,
                "question_count_actual": paper.total_questions,
                "total_score_requested": req.blueprint.total_score,
                "total_score_actual": float(paper.total_score),
                "selected_items": export_items,
                "export_items": export_items,
                "actual_subject_distribution": dict(
                    Counter(q.subject for q in paper.questions if q.subject)
                ),
                "actual_type_distribution": dict(
                    Counter(q.question_type.value for q in paper.questions)
                ),
                "knowledge_coverage": paper.knowledge_coverage,
                "coverage_rate": paper.coverage_rate,
                "constraint_report": [],
                "notes": [],
                "created_at": utc_now(),
            }
            try:
                store.save_paper(
                    paper_id=paper_id,
                    title=paper.paper_title,
                    parameters=dump_model(req),
                    result=result_payload,
                )
            except Exception as exc:
                logger.warning(f"[compose] 试卷落库失败：{exc}")
        return agent_response(ComposePaperResponse, resp)
    except Exception as exc:
        logger.exception(f"[compose] 组卷异常：{exc}")
        return ComposePaperResponse(
            success=False,
            data=None,
            msg=f"组卷失败：{exc}",
            confidence=0.0,
        )


# ========== 第三周新增：质量报告接口（验证 + 校准 + 审核标记） ==========
@app.post("/api/quality/report", response_model=BaseResponse, summary="单题质量报告")
def quality_report(req: QualityReportRequest):
    try:
        result = QualityPipeline.process_single_question(
            req.question,
            question_pool=req.question_pool or [],
            use_cache=req.use_cache,
        )
        store.record_quality_report(result)
        return ok(result, msg="质量评估完成", confidence=result["combined_confidence"])
    except Exception as exc:
        logger.exception(f"[quality_report] 处理失败: {exc}")
        return fail(str(exc))


@app.post("/api/quality/report/batch", response_model=BaseResponse, summary="批量质量报告")
def batch_quality_report(req: BatchQualityReportRequest):
    try:
        results = QualityPipeline.batch_process(req.questions, use_cache=req.use_cache)
        for report in results:
            store.record_quality_report(report)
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
        _validate_agent.run(ValidateQuestionRequest(
            question=question,
            question_pool=[],
            use_cache=True,
        ))
        _calibrate_agent.run(CalibrateDifficultyRequest(
            questions=[question],
            use_cache=True,
        ))
    return ok(
        {
            "question_count": len(details),
            "question_ids": [question.question_id for question in details],
            "cache_size": result_cache.size(),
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
