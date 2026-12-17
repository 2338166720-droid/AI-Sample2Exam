from __future__ import annotations

import io
import json
import os
from pathlib import Path
from zipfile import ZipFile

import pytest

TEST_DB = Path("data/runtime/test_week2.sqlite3").resolve()
TEST_DB.parent.mkdir(parents=True, exist_ok=True)
TEST_DB.unlink(missing_ok=True)
os.environ["A2E_RUNTIME_DB"] = str(TEST_DB)

from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app


client = TestClient(app)


class _FakeQuestionLLM:
    def call(self, prompt, system_prompt="", model=None, temperature=None, json_mode=False):
        payload = {
            "stem": "关于该知识点的测试题干，下列说法正确的是（ ）。",
            "options": [
                {"label": "A", "text": "选项甲"},
                {"label": "B", "text": "选项乙"},
                {"label": "C", "text": "选项丙"},
                {"label": "D", "text": "选项丁"},
            ],
            "answer": "A",
            "analysis": "A 项正确；B、C、D 项错误。",
            "difficulty": 3,
        }
        return {
            "success": True,
            "content": json.dumps(payload, ensure_ascii=False),
            "input_tokens": 10,
            "output_tokens": 20,
            "msg": "ok",
        }


def test_health_and_dataset_counts():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["dataset_questions"] == 300
    assert payload["data"]["blind_test_total"] == 0
    assert payload["data"]["image_gap_total"] == 0


def test_request_id_is_propagated_and_generated():
    supplied = client.get(
        "/health",
        headers={"X-Request-ID": "cxj-test-request-id"},
    )
    assert supplied.headers["X-Request-ID"] == "cxj-test-request-id"
    generated = client.get("/health")
    assert generated.headers["X-Request-ID"].startswith("api-")
    failed = client.get(
        "/api/generated-questions/not-found",
        headers={"X-Request-ID": "cxj-failed-request"},
    )
    assert failed.headers["X-Request-ID"] == "cxj-failed-request"
    assert "request_id=cxj-failed-request" in failed.json()["msg"]


def test_question_list_hides_answers_and_supports_filters():
    response = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 20,
            "subject": "数据结构",
            "question_type": "单选题",
            "year_from": 2020,
            "year_to": 2025,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["page_size"] == 20
    assert payload["data"]["total"] > 0
    assert payload["data"]["items"]
    assert "answer" not in payload["data"]["items"][0]
    assert "source_url" not in payload["data"]["items"][0]


def test_main_question_bank_uses_300_baseline_contract():
    page = client.get(
        "/api/questions",
        params={"page": 1, "page_size": 1},
    ).json()["data"]
    assert page["total"] == 184
    full_page = client.get(
        "/api/questions",
        params={"page": 1, "page_size": 1, "include_fallback": "true"},
    ).json()["data"]
    assert full_page["total"] == 300
    placeholders = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 20,
            "is_placeholder": "true",
        },
    ).json()["data"]
    assert placeholders["total"] == 116
    assert all(item["is_placeholder"] is True for item in placeholders["items"])
    seed_page = client.get(
        "/api/questions",
        params={"page": 1, "page_size": 100, "search": "408-"},
    ).json()["data"]
    seeds = [item for item in seed_page["items"] if item["source_type"] == "seed"]
    assert seeds
    assert all(item["difficulty"] in {"easy", "medium", "hard"} for item in seeds)
    assert all(
        item["bloom_level"] in {"remember", "understand", "apply", "analyze", "evaluate", "create"}
        for item in seeds
    )
    item = page["items"][0]
    for field in (
        "question_id",
        "subject",
        "question_type",
        "primary_kp_id",
        "primary_kp_name",
        "source_type",
        "generation_status",
        "validation_status",
    ):
        assert field in item
    detail = client.get(f"/api/questions/{item['question_id']}").json()["data"]
    assert "generation_trace" in detail
    assert "answer" in detail


def test_mvp_question_subset_list_detail_and_filters():
    page = client.get(
        "/api/questions",
        params={"page": 1, "page_size": 100, "mvp_only": "true"},
    ).json()["data"]
    assert page["total"] == 60
    assert len(page["items"]) == 60
    assert not any(item["is_placeholder"] for item in page["items"])
    for item in page["items"]:
        assert item["question_id"]
        assert item["stem_preview"]
        assert item["options"]
        assert item["primary_kp_id"]
        assert item["primary_kp_name"]
        assert item["difficulty"] in {"easy", "medium", "hard"}
        assert item["bloom_level"] in {
            "remember",
            "understand",
            "apply",
            "analyze",
        }
        assert item["validation_status"] == "passed"
        assert "answer" not in item

    facets = client.get(
        "/api/questions/facets",
        params={"mvp_only": "true"},
    ).json()["data"]
    assert facets["subjects"] == {
        "操作系统": 15,
        "数据结构": 15,
        "计算机组成原理": 15,
        "计算机网络": 15,
    }
    assert facets["difficulty_levels"] == {
        "easy": 16,
        "medium": 32,
        "hard": 12,
    }
    assert facets["bloom_levels"] == {
        "remember": 2,
        "understand": 23,
        "apply": 25,
        "analyze": 10,
    }

    medium = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 100,
            "mvp_only": "true",
            "difficulty": "medium",
        },
    ).json()["data"]
    assert medium["total"] == 32
    assert all(item["difficulty"] == "medium" for item in medium["items"])

    combination = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 100,
            "mvp_only": "true",
            "subject": "数据结构",
            "bloom_level": "apply",
        },
    ).json()["data"]
    assert combination["total"] > 0
    assert all(
        item["subject"] == "数据结构"
        and item["bloom_level"] == "apply"
        for item in combination["items"]
    )

    empty = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 20,
            "mvp_only": "true",
            "search": "MVP-NOT-EXIST-QUESTION",
        },
    ).json()["data"]
    assert empty["total"] == 0
    assert empty["items"] == []

    first_id = page["items"][0]["question_id"]
    detail = client.get(f"/api/questions/{first_id}").json()["data"]
    assert detail["question_id"] == first_id
    assert detail["stem_text"]
    assert len(detail["options"]) == 4
    assert detail["answer"] in {"A", "B", "C", "D"}
    assert detail["explanation_text"]

    placeholder_id = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 1,
            "is_placeholder": "true",
        },
    ).json()["data"]["items"][0]["question_id"]
    rejected = client.get(
        f"/api/questions/{placeholder_id}",
        params={"mvp_only": "true"},
    ).json()
    assert rejected["success"] is False
    assert "MVP" in rejected["msg"]


def test_facets_and_teacher_detail():
    facets = client.get("/api/questions/facets").json()
    assert facets["success"] is True
    assert len(facets["data"]["knowledge_points"]) == 110
    assert len(facets["data"]["misconception_tags"]) == 110
    question_id = client.get("/api/questions?page=1&page_size=1").json()["data"]["items"][0][
        "question_id"
    ]
    detail = client.get(f"/api/questions/{question_id}").json()
    assert detail["success"] is True
    assert detail["data"]["answer"]
    assert detail["data"]["stem_text"]


def test_new_300_question_baseline_has_no_missing_image_references():
    page = client.get(
        "/api/questions",
        params={"page": 1, "page_size": 50, "has_images": "true"},
    ).json()
    assert page["data"]["total"] == 0
    health = client.get("/health").json()["data"]
    assert health["image_gap_total"] == 0


def test_upload_accepts_pdf_and_rejects_other_extensions():
    uploaded = client.post(
        "/api/exams/upload",
        data={"subject": "数据结构"},
        files={"file": ("sample.docx", b"fake-docx-content", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    ).json()
    assert uploaded["success"] is True
    assert uploaded["data"]["status"] == "parse_reserved"

    stored_name = uploaded["data"]["stored_name"]
    stored_path = Path("data/runtime/uploads") / stored_name
    stored_path.unlink(missing_ok=True)

    rejected = client.post(
        "/api/exams/upload",
        files={"file": ("sample.txt", b"bad", "text/plain")},
    ).json()
    assert rejected["success"] is False


def test_generation_review_and_history():
    generated = client.post(
        "/api/generation/request",
        json={
            "subject": "数据结构",
            "question_types": ["单选题"],
            "knowledge_points": [],
            "misconception_tag_ids": ["MIS-DS-006"],
            "year_from": 2009,
            "year_to": 2025,
            "count": 1,
            "include_blind_test": False,
            "seed": 7,
        },
    ).json()
    assert generated["success"] is True
    assert generated["data"]["selected_count"] == 1
    assert generated["data"]["retrieval_mode"] == "tfidf_seed_rag"
    assert all(
        item["misconception_tags"][0]["tag_id"] == "MIS-DS-006"
        for item in generated["data"]["items"]
    )
    assert all(
        item["source_type"] != "kg_rag_deterministic_fallback"
        for item in generated["data"]["items"]
    )
    question_id = generated["data"]["question_ids"][0]

    reviewed = client.post(
        f"/api/questions/{question_id}/review",
        json={
            "decision": "return",
            "reason_code": "stem_unclear",
            "comment": "测试退回",
            "reviewer": "tester",
        },
    ).json()
    assert reviewed["success"] is True
    assert reviewed["data"]["decision"] == "return"

    history = client.get(f"/api/questions/{question_id}/review-history").json()
    assert history["success"] is True
    assert history["data"][0]["question_id"] == question_id


def test_compose_preview_and_export_reservation():
    composed = client.post(
        "/api/paper/compose-preview",
        json={
            "paper_title": "测试卷",
            "total_score": 16,
            "question_count": 8,
            "subject_ratios": {
                "数据结构": 0.25,
                "计算机组成原理": 0.25,
                "操作系统": 0.25,
                "计算机网络": 0.25,
            },
            "question_type_ratios": {"单选题": 1.0},
            "difficulty_distribution": {"easy": 0.3, "medium": 0.5, "hard": 0.2},
            "knowledge_point_ids": [],
            "year_from": 2009,
            "year_to": 2025,
            "ratio_basis": "question_count",
            "score_per_type": {"单选题": 2},
            "time_limit": 30,
            "include_blind_test": False,
            "seed": 10,
        },
    ).json()
    assert composed["success"] is True
    assert composed["data"]["question_count_actual"] == 8
    assert composed["data"]["total_score_actual"] == 16
    assert all(
        item["source_type"] != "kg_rag_deterministic_fallback"
        for item in composed["data"]["selected_items"]
    )
    paper_id = composed["data"]["paper_id"]

    stored = client.get(f"/api/papers/{paper_id}").json()
    assert stored["success"] is True
    assert stored["data"]["paper_id"] == paper_id

    exported = client.post(
        "/api/papers/export",
        json={
            "paper_id": paper_id,
            "format": "pdf",
            "include_answers": False,
            "include_rubric": False,
        },
    ).json()
    assert exported["success"] is True
    assert exported["data"]["status"] == "reserved"


def test_compose_contract_supports_seed_and_paper_id():
    question_pool = [
        {
            "question_id": f"contract-{index}",
            "question_type": "single_choice",
            "stem": f"组卷契约测试题 {index}",
            "options": {"A": "选项A", "B": "选项B", "C": "选项C", "D": "选项D"},
            "answer": "A",
            "knowledge_point": f"知识点{index}",
            "difficulty": difficulty,
            "bloom_level": "understand",
            "analysis": "用于验证严格 ExamPaper 响应。",
            "source": "contract-test",
            "primary_kp_id": f"KP-{index:03d}",
            "source_type": "seed",
            "validation_status": "passed",
        }
        for index, difficulty in enumerate(
            ["easy", "easy", "medium", "medium", "hard", "hard"],
            start=1,
        )
    ]
    body = {
        "question_pool": question_pool,
        "blueprint": {
            "exam_title": "严格 ExamPaper 组卷测试",
            "total_score": 8,
            "total_question_count": 4,
            "question_type_ratio": {"single_choice": 1.0},
            "knowledge_scope": [f"知识点{index}" for index in range(1, 7)],
            "difficulty_distribution": {
                "easy": 0.25,
                "medium": 0.5,
                "hard": 0.25,
            },
            "bloom_distribution": {},
        },
        "seed": 2027,
        "paper_id": "paper-contract-fixed",
    }
    first = client.post("/api/paper/compose", json=body).json()
    second = client.post("/api/paper/compose", json=body).json()
    assert first["success"] is True
    assert second["success"] is True
    assert first["data"]["paper_id"] == "paper-contract-fixed"
    assert first["data"]["total_questions"] == 4
    assert set(first["data"]) == {
        "paper_id",
        "paper_title",
        "total_score",
        "total_questions",
        "average_difficulty",
        "questions",
        "knowledge_coverage",
        "coverage_rate",
        "generate_time",
    }
    assert [item["question_id"] for item in first["data"]["questions"]] == [
        item["question_id"] for item in second["data"]["questions"]
    ]


def _compose_export_test_paper(count: int = 5):
    return client.post(
        "/api/paper/compose-preview",
        json={
            "paper_title": "第四周导出测试卷",
            "total_score": count * 2,
            "question_count": count,
            "subject_ratios": {
                "数据结构": 0.25,
                "计算机组成原理": 0.25,
                "操作系统": 0.25,
                "计算机网络": 0.25,
            },
            "question_type_ratios": {"单选题": 1.0},
            "difficulty_distribution": {"easy": 0.3, "medium": 0.5, "hard": 0.2},
            "knowledge_point_ids": [],
            "year_from": 2009,
            "year_to": 2025,
            "ratio_basis": "question_count",
            "score_per_type": {"单选题": 2},
            "time_limit": 30,
            "include_blind_test": False,
            "seed": 2027,
        },
    ).json()


def test_real_paper_export_generates_docx_and_json():
    composed = _compose_export_test_paper()
    assert composed["success"] is True
    paper_id = composed["data"]["paper_id"]

    docx = client.get(
        f"/api/papers/{paper_id}/export",
        params={"format": "docx", "include_answers": "true", "include_rubric": "true"},
    )
    assert docx.status_code == 200
    assert docx.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument"
    )
    with ZipFile(io.BytesIO(docx.content)) as package:
        names = package.namelist()
        assert "word/document.xml" in names
        assert "word/styles.xml" in names
        assert "参考答案与解析" in package.read("word/document.xml").decode("utf-8")

    exported_json = client.get(
        f"/api/papers/{paper_id}/export",
        params={"format": "json", "include_answers": "true"},
    )
    assert exported_json.status_code == 200
    payload = json.loads(exported_json.content.decode("utf-8"))
    assert payload["paper"]["paper_id"] == paper_id
    assert len(payload["questions"]) == 5
    assert len(payload["answers"]) == 5
    assert "answer" not in payload["questions"][0]

    metrics = client.get("/api/metrics/dashboard").json()["data"]
    assert metrics["export_total"] >= 2


def test_strict_compose_uses_available_pool_and_exports_json():
    blueprint = {
        "exam_title": "严格组卷接口测试卷",
        "total_score": 8,
        "total_question_count": 4,
        "question_type_ratio": {"single_choice": 1.0},
        "knowledge_scope": [],
        "difficulty_distribution": {"easy": 0.25, "medium": 0.5, "hard": 0.25},
        "time_limit": 30,
    }
    composed = client.post(
        "/api/paper/compose",
        json={"blueprint": blueprint, "seed": 2028, "paper_id": "paper-strict-test"},
    ).json()
    assert composed["success"] is True
    paper = composed["data"]
    assert paper["paper_id"] == "paper-strict-test"
    assert paper["total_questions"] == 4
    assert paper["total_score"] == 8
    assert all(not q["is_placeholder"] for q in paper["questions"])

    exported = client.get(
        "/api/papers/paper-strict-test/export",
        params={"format": "json", "include_answers": "true"},
    )
    assert exported.status_code == 200
    payload = json.loads(exported.content.decode("utf-8"))
    assert payload["paper"]["paper_id"] == "paper-strict-test"
    assert len(payload["questions"]) == 4
    assert len(payload["answers"]) == 4
    assert "answer" not in payload["questions"][0]


def test_strict_compose_filters_placeholder_from_custom_pool():
    from app.main import detail_to_mc_question, question_bank

    placeholder = next(
        record
        for record in question_bank.records
        if record.get("is_placeholder")
    )
    question = detail_to_mc_question(placeholder).model_dump(mode="json")
    blueprint = {
        "exam_title": "占位题过滤测试卷",
        "total_score": 2,
        "total_question_count": 1,
        "question_type_ratio": {"single_choice": 1.0},
        "knowledge_scope": [],
        "difficulty_distribution": {"medium": 1.0},
        "time_limit": 30,
    }
    composed = client.post(
        "/api/paper/compose",
        json={"question_pool": [question], "blueprint": blueprint, "seed": 1},
    ).json()
    assert composed["success"] is True
    assert composed["data"]["total_questions"] == 0
    assert composed["data"]["questions"] == []


def test_blind_review_updates_dashboard_and_stage4_csv():
    composed = _compose_export_test_paper(count=5)
    paper_id = composed["data"]["paper_id"]
    reviewed = client.post(
        "/api/reviews/blind",
        json={
            "paper_id": paper_id,
            "reviewer_alias": "T-TEST",
            "familiarity": "familiar",
            "structure_similarity": 4,
            "clarity": 5,
            "difficulty_fit": 4,
            "item_quality": 4,
            "overall_acceptance": 5,
            "recommendation": "accept",
            "comment": "结构完整，可直接进入试评。",
        },
    ).json()
    assert reviewed["success"] is True
    assert reviewed["data"]["recommendation"] == "accept"

    summary = client.get(
        "/api/reviews/blind/summary",
        params={"paper_id": paper_id},
    ).json()
    assert summary["success"] is True
    assert summary["data"]["total"] >= 1
    assert summary["data"]["mean_clarity"] == 5.0
    assert summary["data"]["recommendation_distribution"]["accept"] >= 1

    dashboard = client.get("/api/metrics/dashboard").json()["data"]
    assert dashboard["blind_review_total"] >= 1
    assert dashboard["blind_review_summary"]["mean_overall_acceptance"] >= 4

    stage4 = client.get("/api/metrics/stage4.csv")
    assert stage4.status_code == 200
    assert "text/csv" in stage4.headers["content-type"]
    text = stage4.content.decode("utf-8-sig")
    assert "indicator_id,indicator,value,target,status,source" in text
    assert "HUMAN-01" in text


def test_blueprints_and_rag_search():
    blueprints = client.get("/api/blueprints").json()
    assert blueprints["success"] is True
    assert len(blueprints["data"]) == 89
    year_blueprint = next(
        row for row in blueprints["data"] if row["blueprint_id"] == "BP-overall-2024"
    )
    assert year_blueprint["question_count"] == 47

    rag = client.get(
        "/api/rag/search",
        params={"q": "栈的定义与操作", "top": 3, "subject": "数据结构"},
    ).json()
    assert rag["success"] is True
    assert rag["data"]["mode"] == "tfidf_seed_rag"
    assert len(rag["data"]["results"]) == 3
    assert rag["data"]["results"][0]["primary_kp_id"] == "KP-006"


def test_generated_question_metrics_contract():
    response = client.get("/api/metrics/questions/summary").json()
    assert response["success"] is True
    data = response["data"]
    assert data["source_dataset"] == (
        "data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl"
    )
    assert data["total_questions"] == 300
    assert data["generated_questions"] == 200
    assert data["seed_questions"] == 100
    assert data["validation_pass_rate"] == 1.0
    assert data["generation_request_success_rate"] == 1.0
    assert data["knowledge_point_coverage"] == 110
    assert list(data["difficulty_distribution"]) == ["easy", "medium", "hard"]
    assert data["difficulty_distribution"] == {
        "easy": 87,
        "medium": 135,
        "hard": 78,
    }
    assert data["answer_distribution"] == {"A": 148, "B": 68, "C": 50, "D": 34}
    assert data["bloom_distribution"] == {
        "remember": 4,
        "understand": 90,
        "apply": 166,
        "analyze": 40,
    }
    assert data["unclassified_counts"] == {"difficulty": 0, "bloom": 0}
    assert data["source_type_distribution"] == {
        "kg_rag_deterministic_fallback": 116,
        "seed": 100,
        "kg_rag_generated": 84,
    }
    assert data["question_type_distribution"] == {"single_choice": 300}
    assert len(data["knowledge_point_counts"]) == 110
    assert data["warning_count"] == 0
    assert data["notice_count"] == 100
    assert data["placeholder_count"] == 116


def test_experiment_metrics_contract():
    response = client.get("/api/metrics/experiment").json()
    assert response["success"] is True
    data = response["data"]
    assert data["overall"]["total"] == 300
    assert data["overall"]["passed"] == 300
    assert data["overall"]["pass_rate"] == 1.0
    assert set(data["failure_distribution"]) == {
        "schema_error",
        "answer_error",
        "knowledge_mismatch",
        "semantic_duplicate",
        "option_conflict",
        "code_run_error",
    }
    assert data["knowledge_coverage"]["covered"] == 110
    assert data["difficulty_distribution"]["medium"] == 135


def test_generated_question_bank_list_filters_and_detail():
    page = client.get(
        "/api/generated-questions",
        params={"page": 1, "page_size": 20},
    ).json()
    assert page["success"] is True
    assert page["data"]["total"] == 184
    assert len(page["data"]["items"]) == 20
    assert page["data"]["items"][0]["question_type_label"] == "单选题"

    filtered = client.get(
        "/api/generated-questions",
        params={"page": 1, "page_size": 100, "source_type": "kg_rag_generated"},
    ).json()
    assert filtered["data"]["total"] == 84
    assert all(
        item["source_type"] == "kg_rag_generated"
        for item in filtered["data"]["items"]
    )

    fallback = client.get(
        "/api/generated-questions",
        params={
            "page": 1,
            "page_size": 100,
            "source_type": "kg_rag_deterministic_fallback",
        },
    ).json()
    assert fallback["data"]["total"] == 116

    placeholders = client.get(
        "/api/generated-questions",
        params={
            "page": 1,
            "page_size": 20,
            "is_placeholder": "true",
        },
    ).json()
    assert placeholders["data"]["total"] == 116
    assert all(
        item["is_placeholder"] is True
        for item in placeholders["data"]["items"]
    )

    question_id = page["data"]["items"][0]["question_id"]
    detail = client.get(f"/api/generated-questions/{question_id}").json()
    assert detail["success"] is True
    assert detail["data"]["answer"]
    assert len(detail["data"]["options"]) == 4


def test_frozen_contract_generate_returns_mcquestion(monkeypatch):
    from agent.question_agent import QuestionAgent

    monkeypatch.setattr(
        main_module,
        "_question_agent",
        QuestionAgent(llm_client=_FakeQuestionLLM(), workers=1),
    )
    response = client.post(
        "/api/question/generate",
        json={
            "knowledge_points": [],
            "question_type": "multiple_choice",
            "difficulty": "medium",
            "count": 2,
        },
    ).json()
    assert response["success"] is True
    assert len(response["data"]) == 2
    assert response["data"][0]["question_type"] == "multiple_choice"
    assert set(response["data"][0]["options"]) == {"A", "B", "C", "D"}


def test_fixed_validate_endpoint_uses_agent_pipeline():
    response = client.post(
        "/api/question/validate",
        json={
            "question": {
                "question_id": "integration-validate-1",
                "question_type": "multiple_choice",
                "stem": "下列哪一种结构遵循先进先出原则？",
                "options": {
                    "A": "队列",
                    "B": "栈",
                    "C": "树",
                    "D": "图"
                },
                "answer": "A",
                "knowledge_point": "队列的定义与操作",
                "difficulty": "easy",
                "bloom_level": "understand",
                "misconception_tag": "MIS-DS-006",
                "analysis": "队列遵循先进先出原则。",
                "source": "test"
            }
        },
    ).json()
    assert response["success"] is True
    assert response["data"]["is_valid"] is True
    assert response["data"]["schema_valid"] is True
    assert response["data"]["answer_unique"] is True

    metrics = client.get("/api/metrics/dashboard").json()
    assert metrics["success"] is True
    assert metrics["data"]["validation_run_total"] >= 1
    assert metrics["data"]["validation_pass_rate"] == 1.0


def test_validate_cache_hit_and_bypass_updates_runtime_only_on_miss():
    question = {
        "question_id": "cache-integration-1",
        "question_type": "multiple_choice",
        "stem": "下列哪一种结构遵循先进先出原则？",
        "options": {"A": "队列", "B": "栈", "C": "树", "D": "图"},
        "answer": "A",
        "knowledge_point": "队列的定义与操作",
        "difficulty": "easy",
        "bloom_level": "understand",
        "misconception_tag": "MIS-DS-006",
        "analysis": "队列遵循先进先出原则。",
        "source": "test",
    }
    first = client.post(
        "/api/question/validate",
        json={"question": question, "use_cache": True},
    )
    second = client.post(
        "/api/question/validate",
        json={"question": question, "use_cache": True},
    )
    assert first.json()["data"] == second.json()["data"]
    third = client.post(
        "/api/question/validate",
        json={"question": question, "use_cache": False},
    )
    assert third.status_code == 200


def test_cache_prewarm_returns_question_ids():
    response = client.post(
        "/api/cache/prewarm",
        json={"limit": 3},
    ).json()
    assert response["success"] is True
    assert response["data"]["question_count"] == 3
    assert len(response["data"]["question_ids"]) == 3
    assert response["data"]["cache_size"] >= 3


def test_quality_pipeline_endpoint_records_unified_metrics():
    question = {
        "question_id": "quality-pipeline-integration-1",
        "question_type": "multiple_choice",
        "stem": "下列哪一种结构遵循先进先出原则？",
        "options": {
            "A": "队列",
            "B": "栈",
            "C": "树",
            "D": "图"
        },
        "answer": "A",
        "knowledge_point": "队列的定义与操作",
        "difficulty": "easy",
        "bloom_level": "understand",
        "misconception_tag": "MIS-DS-006",
        "analysis": "队列遵循先进先出原则。",
        "source": "integration-test"
    }
    response = client.post(
        "/api/quality/report",
        json={"question": question, "question_pool": []},
    ).json()
    assert response["success"] is True
    data = response["data"]
    assert data["review_status"] in {"valid", "pending_review", "invalid"}
    assert data["confidence_level"] in {"high", "medium", "low"}
    assert 0 <= data["combined_confidence"] <= 1
    assert data["validation_report"]["is_valid"] is True
    assert data["pipeline_steps"] == ["validation", "calibration"]
    assert data["elapsed_time"] >= 0
    assert isinstance(data["warnings"], list)
    assert isinstance(data["notices"], list)

    metrics = client.get("/api/metrics/dashboard").json()["data"]
    assert metrics["quality_report_total"] >= 1
    assert metrics["quality_status_distribution"]
    assert metrics["mean_combined_confidence"] is not None
    assert isinstance(metrics["fail_category_distribution"], dict)


def test_personalized_practice_persists_and_uses_weights():
    response = client.post(
        "/api/papers/personalized-preview",
        json={
            "student_id": "student-test",
            "paper_title": "薄弱点测试卷",
            "question_count": 10,
            "total_score": 20,
            "time_limit": 30,
            "weak_knowledge_weights": {"KP-006": 0.9, "KP-019": 0.7},
            "subject": "数据结构",
            "only_approved": False,
            "include_blind_test": False,
            "seed": 9
        },
    ).json()
    assert response["success"] is True
    assert response["data"]["question_count_actual"] == 10
    assert response["data"]["total_score_actual"] == 20
    assert response["data"]["personalization_weights"] == {"KP-006": 0.9, "KP-019": 0.7}
    assert response["data"]["coverage_rate"] > 0

    papers = client.get("/api/papers").json()
    assert papers["success"] is True
    assert any(row["paper_id"] == response["data"]["paper_id"] for row in papers["data"])


def test_frontend_is_served():
    response = client.get("/app/")
    assert response.status_code == 200
    assert "408 智能测评工作台" in response.text
    for page_id in ("upload", "analysis", "generate", "review", "compose"):
        assert f'id="{page_id}"' in response.text
    assert 'id="blind"' not in response.text
    assert 'id="generated-bank"' not in response.text


def test_mvp_question_subset_list_detail_and_filters():
    page = client.get(
        "/api/questions",
        params={"page": 1, "page_size": 100, "mvp_only": "true"},
    ).json()["data"]
    assert page["total"] == 60
    assert len(page["items"]) == 60
    assert not any(item["is_placeholder"] for item in page["items"])
    for item in page["items"]:
        assert item["question_id"]
        assert item["stem_preview"]
        assert item["options"]
        assert item["primary_kp_id"]
        assert item["primary_kp_name"]
        assert item["difficulty"] in {"easy", "medium", "hard"}
        assert item["bloom_level"] in {
            "remember",
            "understand",
            "apply",
            "analyze",
        }
        assert item["validation_status"] == "passed"
        assert "answer" not in item

    facets = client.get(
        "/api/questions/facets",
        params={"mvp_only": "true"},
    ).json()["data"]
    assert facets["subjects"] == {
        "操作系统": 15,
        "数据结构": 15,
        "计算机组成原理": 15,
        "计算机网络": 15,
    }
    assert facets["difficulty_levels"] == {
        "easy": 16,
        "medium": 32,
        "hard": 12,
    }
    assert facets["bloom_levels"] == {
        "remember": 2,
        "understand": 23,
        "apply": 25,
        "analyze": 10,
    }

    medium = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 100,
            "mvp_only": "true",
            "difficulty": "medium",
        },
    ).json()["data"]
    assert medium["total"] == 32
    assert all(item["difficulty"] == "medium" for item in medium["items"])

    combination = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 100,
            "mvp_only": "true",
            "subject": "数据结构",
            "bloom_level": "apply",
        },
    ).json()["data"]
    assert combination["total"] > 0
    assert all(
        item["subject"] == "数据结构"
        and item["bloom_level"] == "apply"
        for item in combination["items"]
    )

    empty = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 20,
            "mvp_only": "true",
            "search": "MVP-NOT-EXIST-QUESTION",
        },
    ).json()["data"]
    assert empty["total"] == 0
    assert empty["items"] == []

    first_id = page["items"][0]["question_id"]
    detail = client.get(f"/api/questions/{first_id}").json()["data"]
    assert detail["question_id"] == first_id
    assert detail["stem_text"]
    assert len(detail["options"]) == 4
    assert detail["answer"] in {"A", "B", "C", "D"}
    assert detail["explanation_text"]

    placeholder_id = client.get(
        "/api/questions",
        params={
            "page": 1,
            "page_size": 1,
            "is_placeholder": "true",
        },
    ).json()["data"]["items"][0]["question_id"]
    rejected = client.get(
        f"/api/questions/{placeholder_id}",
        params={"mvp_only": "true"},
    ).json()
    assert rejected["success"] is False
    assert "MVP" in rejected["msg"]


def test_mvp_generation_request_returns_detail_contract():
    payload = {
        "subject": None,
        "question_types": ["单选题"],
        "knowledge_points": ["KP-001"],
        "difficulty": "medium",
        "misconception_tag_ids": [],
        "year_from": 2009,
        "year_to": 2025,
        "count": 5,
        "include_blind_test": False,
        "include_fallback": False,
        "seed": 42,
    }
    response = client.post("/api/generation/request", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["status"] == "completed"
    assert data["selected_count"] == 5
    assert len(data["items"]) == 5
    for item in data["items"]:
        assert isinstance(item["options"], list)
        assert len(item["options"]) == 4
        assert item["is_placeholder"] is False
        assert item["validation_status"] == "passed"
        assert item["stem_text"]
        assert item["explanation_text"]
        assert item["primary_kp_id"]
        assert item["primary_kp_name"]


def test_compose_preview_allocates_mvp_subject_and_type_ratios():
    response = client.post(
        "/api/paper/compose-preview",
        json={
            "paper_title": "P7 E2E 默认组卷卷",
            "total_score": 20,
            "question_count": 10,
            "subject_ratios": {
                "数据结构": 0.25,
                "计算机组成原理": 0.25,
                "操作系统": 0.25,
                "计算机网络": 0.25,
            },
            "question_type_ratios": {"单选题": 1.0, "综合应用题": 0.0},
            "difficulty_distribution": {"easy": 0.2, "medium": 0.6, "hard": 0.2},
            "knowledge_point_ids": [],
            "year_from": 2009,
            "year_to": 2025,
            "ratio_basis": "question_count",
            "score_per_type": {"单选题": 2},
            "time_limit": 30,
            "include_blind_test": False,
            "include_fallback": False,
            "seed": 2026,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["question_count_requested"] == 10
    assert data["question_count_actual"] == 10
    assert data["total_score_requested"] == 20
    assert data["total_score_actual"] == 20.0
    assert data["actual_type_distribution"] == {"单选题": 10}
    assert data["actual_subject_distribution"] == {
        "数据结构": 3,
        "计算机组成原理": 2,
        "操作系统": 3,
        "计算机网络": 2,
    }
    checks = {item["name"]: item for item in data["constraint_report"]}
    for name in ("题量", "总分", "四科分布", "题型分布"):
        assert checks[name]["passed"] is True
    assert checks["四科分布"]["expected"] == data["actual_subject_distribution"]
    assert checks["IRT难度分布"]["expected"] == {
        "easy": 0.2,
        "medium": 0.6,
        "hard": 0.2,
    }
    assert all(not item["is_placeholder"] for item in data["selected_items"])


def _build_v5_sample_docx() -> bytes:
    from docx import Document

    document = Document()
    document.add_paragraph("408 计算机学科专业基础模拟试卷")
    document.add_paragraph("满分：100分 考试时间：120分钟")
    rows = [
        ("1. 关于滑动窗口协议的说法，正确的是（ ）。", "简单"),
        ("2. 滑动窗口协议中发送窗口与接收窗口的关系分析，正确的是（ ）。", "中等"),
        ("3. 滑动窗口协议流量控制机制，正确的是（ ）。", "困难"),
        ("4. 以下关于滑动窗口协议的描述，正确的是（ ）。", "简单"),
        ("5. 滑动窗口协议序号空间问题，正确的是（ ）。", "中等"),
        ("6. 下列哪项属于排序算法比较的内容（ ）。", "简单"),
        ("7. 关于排序算法比较的时间复杂度分析，正确的是（ ）。", "中等"),
        ("8. 下列排序算法比较中稳定性描述，正确的是（ ）。", "困难"),
        ("9. 排序算法比较的最坏情况分析，正确的是（ ）。", "中等"),
        ("10. 排序算法比较的空间复杂度，正确的是（ ）。", "中等"),
    ]
    for stem, difficulty in rows:
        document.add_paragraph(stem)
        for label in "ABCD":
            document.add_paragraph(f"{label}. 选项 {label}")
        document.add_paragraph(f"难度：{difficulty}")
    document.add_paragraph("参考答案与解析")
    document.add_paragraph("1.A 2.B 3.C 4.D 5.A 6.B 7.C 8.D 9.A 10.B")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _upload_and_analyze_v5_sample() -> tuple[str, str, dict]:
    uploaded = client.post(
        "/api/exams/upload",
        data={"subject": "408 计算机学科专业基础"},
        files={
            "file": (
                "v5_sample.docx",
                _build_v5_sample_docx(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    ).json()
    assert uploaded["success"] is True
    upload_id = uploaded["data"]["upload_id"]
    analyzed = client.post(f"/api/exams/{upload_id}/analyze").json()
    assert analyzed["success"] is True
    return upload_id, analyzed["data"]["analysis_id"], analyzed["data"]


def test_v5_analyze_persists_real_analysis_and_valid_kp_candidates():
    from core.knowledge_points import KP_BY_ID

    upload_id, analysis_id, analysis = _upload_and_analyze_v5_sample()
    assert analysis_id.startswith("analysis-")
    assert analysis["upload_id"] == upload_id
    assert analysis["analysis_id"] == analysis_id
    assert analysis["status"] == "completed"
    assert analysis["question_count"] == 10
    assert analysis["question_type_distribution"] == {"single_choice": 10}
    assert sum(analysis["difficulty_distribution"].values()) == 10
    assert set(analysis["difficulty_distribution"]) == {"easy", "medium", "hard"}
    assert analysis["style_summary"]
    assert analysis["kp_candidates"]
    assert {row["kp_id"] for row in analysis["kp_candidates"]} == {
        "KP-026",
        "KP-087",
    }
    assert all(row["kp_id"] in KP_BY_ID for row in analysis["kp_candidates"])
    assert sum(row["question_count"] for row in analysis["kp_candidates"]) == 10
    assert all(row["ratio"] > 0 for row in analysis["kp_candidates"])

    restored = client.get(f"/api/exams/{upload_id}/analysis").json()
    assert restored["success"] is True
    assert restored["data"]["analysis_id"] == analysis_id
    assert restored["data"]["question_count"] == 10
    assert restored["data"]["kp_candidates"] == analysis["kp_candidates"]

    bad_upload = client.post(
        "/api/exams/upload",
        data={"subject": "数据结构"},
        files={
            "file": (
                "broken.docx",
                b"not-a-real-docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    ).json()
    bad_upload_id = bad_upload["data"]["upload_id"]
    broken = client.post(f"/api/exams/{bad_upload_id}/analyze")
    assert broken.status_code == 200
    assert broken.json()["success"] is False
    assert broken.json()["msg"]


def test_v5_parse_agent_uses_text_content_instead_of_fixed_blueprint():
    sample_text = (
        "模拟试卷\n满分：80分\n"
        "1. 关于二叉树遍历的描述，正确的是（ ）。\nA. 甲\nB. 乙\nC. 丙\nD. 丁\n难度：简单\n"
        "2. TCP拥塞控制机制分析，正确的是（ ）。\nA. 甲\nB. 乙\nC. 丙\nD. 丁\n难度：困难\n"
    )
    parsed = client.post(
        "/api/exam/parse",
        json={"exam_text": sample_text, "subject": "408 计算机学科专业基础"},
    ).json()
    assert parsed["success"] is True
    blueprint = parsed["data"]
    assert blueprint["total_score"] == 80
    assert blueprint["total_question_count"] == 2
    assert set(blueprint["knowledge_scope"]) == {"二叉树遍历", "TCP拥塞控制"}
    assert blueprint["difficulty_distribution"]["easy"] > 0
    assert blueprint["difficulty_distribution"]["hard"] > 0


def test_v5_generation_review_compose_export_full_flow():
    upload_id, analysis_id, analysis = _upload_and_analyze_v5_sample()
    kps = [row["kp_id"] for row in analysis["kp_candidates"]]
    generated = client.post(
        "/api/generation/request",
        json={
            "subject": None,
            "question_types": ["单选题"],
            "knowledge_points": kps,
            "difficulty": None,
            "misconception_tag_ids": [],
            "year_from": 2009,
            "year_to": 2025,
            "count": 10,
            "include_blind_test": False,
            "include_fallback": False,
            "seed": 2026,
            "upload_id": upload_id,
            "analysis_id": analysis_id,
        },
    ).json()
    assert generated["success"] is True
    data = generated["data"]
    assert data["job_id"].startswith("generation-")
    assert data["selected_count"] == 10
    assert data["upload_id"] == upload_id
    assert data["analysis_id"] == analysis_id
    assert all(item["question_type"] == "single_choice" for item in data["items"])
    assert all(item["is_placeholder"] is False for item in data["items"])
    assert all(item["review_status"] == "pending_review" for item in data["items"])
    job_id = data["job_id"]
    question_ids = data["question_ids"]

    initial_job = client.get(f"/api/generation/{job_id}").json()["data"]
    assert initial_job["review_summary"]["pending"] == 10
    assert initial_job["review_summary"]["approved"] == 0
    assert initial_job["upload_id"] == upload_id
    assert initial_job["analysis_id"] == analysis_id

    # 归属校验、拒绝原因校验、decision 枚举校验
    rejected_other = client.post(
        f"/api/generation/{job_id}/review",
        json={"question_id": "not-in-batch", "decision": "approve"},
    ).json()
    assert rejected_other["success"] is False
    rejected_no_reason = client.post(
        f"/api/generation/{job_id}/review",
        json={"question_id": question_ids[-1], "decision": "reject", "reviewer": "tester"},
    ).json()
    assert rejected_no_reason["success"] is False
    invalid_decision = client.post(
        f"/api/generation/{job_id}/review",
        json={"question_id": question_ids[-1], "decision": "return"},
    ).json()
    assert invalid_decision["success"] is False
    missing_reviewer = client.post(
        f"/api/generation/{job_id}/review",
        json={"question_id": question_ids[0], "decision": "approve"},
    ).json()
    assert missing_reviewer["success"] is False
    assert client.get(f"/api/generation/{job_id}").json()["data"]["review_summary"][
        "pending"
    ] == 10

    approved_ids = question_ids[:6]
    rejected_ids = question_ids[6:]
    for question_id in approved_ids:
        response = client.post(
            f"/api/generation/{job_id}/review",
            json={
                "question_id": question_id,
                "decision": "approve",
                "comment": "题目清晰，答案正确。",
                "reviewer": "陈星洁",
            },
        ).json()
        assert response["success"] is True
        assert response["data"]["review_status"] == "approved"
    for question_id in rejected_ids:
        response = client.post(
            f"/api/generation/{job_id}/review",
            json={
                "question_id": question_id,
                "decision": "reject",
                "reason_code": "stem_unclear",
                "comment": "题干表述不清",
                "reviewer": "陈星洁",
            },
        ).json()
        assert response["success"] is True
        assert response["data"]["review_status"] == "rejected"

    reviewed_job = client.get(f"/api/generation/{job_id}").json()["data"]
    assert reviewed_job["review_summary"]["approved"] == 6
    assert reviewed_job["review_summary"]["rejected"] == 4
    assert reviewed_job["review_summary"]["pending"] == 0
    statuses = {item["question_id"]: item["review_status"] for item in reviewed_job["items"]}
    assert all(statuses[qid] == "approved" for qid in approved_ids)
    assert all(statuses[qid] == "rejected" for qid in rejected_ids)

    # 同一题重复审核以最新一次为准
    changed = client.post(
        f"/api/generation/{job_id}/review",
        json={"question_id": rejected_ids[0], "decision": "approve", "reviewer": "tester"},
    ).json()
    assert changed["success"] is True
    assert client.get(f"/api/generation/{job_id}").json()["data"]["review_summary"][
        "approved"
    ] == 7
    restored_reject = client.post(
        f"/api/generation/{job_id}/review",
        json={
            "question_id": rejected_ids[0],
            "decision": "reject",
            "comment": "复核后仍拒绝",
            "reviewer": "tester",
        },
    ).json()
    assert restored_reject["success"] is True
    assert client.get(f"/api/generation/{job_id}").json()["data"]["review_summary"][
        "approved"
    ] == 6

    # 个性化组卷只读取当前批次 approved 题（即使调用方传 only_approved=false）
    paper_response = client.post(
        "/api/papers/personalized-preview",
        json={
            "paper_title": "v5 当前批次 approved 卷",
            "question_count": 10,
            "total_score": 20,
            "time_limit": 30,
            "weak_knowledge_weights": {kp_id: 0.5 for kp_id in kps},
            "only_approved": False,
            "seed": 2026,
            "generation_job_id": job_id,
        },
    ).json()
    assert paper_response["success"] is True
    paper = paper_response["data"]
    assert paper["generation_job_id"] == job_id
    assert paper["upload_id"] == upload_id
    assert paper["analysis_id"] == analysis_id
    selected_ids = [item["question_id"] for item in paper["selected_items"]]
    assert len(selected_ids) == 6
    assert set(selected_ids) == set(approved_ids)
    assert not (set(selected_ids) & set(rejected_ids))
    assert all(not item["is_placeholder"] for item in paper["selected_items"])
    paper_id = paper["paper_id"]
    stored_paper = client.get(f"/api/papers/{paper_id}").json()
    assert stored_paper["success"] is True

    # 导出内容与预览顺序/题目/答案一致
    exported_response = client.get(
        f"/api/papers/{paper_id}/export",
        params={"format": "json", "include_answers": "true"},
    )
    assert exported_response.status_code == 200
    exported = json.loads(exported_response.content.decode("utf-8"))
    assert [row["question_id"] for row in exported["questions"]] == selected_ids
    assert len(exported["answers"]) == len(selected_ids) == 6
    assert all(row["explanation"] for row in exported["answers"])
    assert not (set(row["question_id"] for row in exported["questions"]) & set(rejected_ids))
    assert all(not row.get("is_placeholder") for row in exported["questions"])
    for hidden_field in (
        "source_type",
        "generation_status",
        "validation_status",
        "is_placeholder",
        "generation_trace",
    ):
        assert all(hidden_field not in row for row in exported["questions"])


def test_v5_personalized_compose_filters_placeholder_candidates():
    from app.main import _generation_item_to_record
    from app.question_bank import question_bank
    from core.week2_models import ComposeParameters

    item = client.post(
        "/api/generation/request",
        json={
            "question_types": ["单选题"],
            "knowledge_points": ["KP-026"],
            "count": 1,
            "seed": 1,
        },
    ).json()["data"]["items"][0]
    placeholder = dict(item)
    placeholder["question_id"] = "GEN-PLACEHOLDER-V5"
    placeholder["is_placeholder"] = True
    approved = dict(item)
    approved["question_id"] = "GEN-APPROVED-V5"
    approved["is_placeholder"] = False
    records = [
        _generation_item_to_record(placeholder, 1),
        _generation_item_to_record(approved, 2),
    ]
    result = question_bank.compose(
        ComposeParameters(
            question_count=2,
            total_score=10,
            question_type_ratios={"单选题": 1.0},
            only_approved=True,
        ),
        {"GEN-PLACEHOLDER-V5": "approve", "GEN-APPROVED-V5": "approve"},
        candidate_records=records,
    )
    assert [row.question_id for row in result.selected_items] == ["GEN-APPROVED-V5"]


def test_personalized_preview_combines_single_and_comprehensive_jobs():
    single_job = client.post(
        "/api/generation/request",
        json={
            "question_types": ["单选题"],
            "knowledge_points": ["KP-026"],
            "count": 1,
            "seed": 7,
        },
    ).json()["data"]
    single_item = single_job["items"][0]
    assert single_item["question_type"] == "single_choice"
    main_module.store.add_generation_review(
        job_id=single_job["job_id"],
        question_id=single_item["question_id"],
        decision="approve",
        reason_code=None,
        comment=None,
        reviewer="tester",
    )
    comprehensive_item = dict(single_item)
    comprehensive_item.update(
        {
            "question_id": "GEN-MIXED-COMP-001",
            "question_type": "short_answer",
            "stem_text": "请说明冒泡排序的核心过程并推导最坏时间复杂度。",
            "options": [],
            "answer": "依次比较相邻元素并交换，最坏比较 n(n-1)/2 次，时间复杂度 O(n^2)。",
            "explanation_text": "评分要点：相邻比较、交换过程、最坏次数和复杂度。",
        }
    )
    comprehensive_job_id = "generation-test-mixed-comp"
    main_module.store.save_generation_job(
        job_id=comprehensive_job_id,
        status="completed",
        mode="llm_live_generation",
        request={"question_types": ["综合应用题"]},
        result={"items": [comprehensive_item]},
    )
    main_module.store.add_generation_review(
        job_id=comprehensive_job_id,
        question_id=comprehensive_item["question_id"],
        decision="approve",
        reason_code=None,
        comment=None,
        reviewer="tester",
    )
    response = client.post(
        "/api/papers/personalized-preview",
        json={
            "paper_title": "混合题型组卷",
            "question_count": 2,
            "total_score": 12,
            "time_limit": 20,
            "weak_knowledge_weights": {"KP-026": 1.0},
            "only_approved": True,
            "seed": 2026,
            "generation_job_id": single_job["job_id"],
            "generation_job_ids": [single_job["job_id"], comprehensive_job_id],
            "score_per_type": {"单选题": 2, "综合应用题": 10},
        },
    ).json()
    assert response["success"] is True
    paper = response["data"]
    assert paper["generation_job_ids"] == [single_job["job_id"], comprehensive_job_id]
    assert {item["question_type"] for item in paper["selected_items"]} == {
        "single_choice",
        "short_answer",
    }
    assert [item["question_type"] for item in paper["selected_items"]] == [
        "single_choice",
        "short_answer",
    ]
    selected_ids = [item["question_id"] for item in paper["selected_items"]]
    custom_order = list(reversed(selected_ids))
    order_response = client.post(
        f"/api/papers/{paper['paper_id']}/order",
        json={"order_mode": "custom", "question_order": custom_order},
    )
    assert order_response.status_code == 200
    order_payload = order_response.json()
    assert order_payload["success"] is True
    ordered_result = order_payload["data"]["result"]
    assert [item["question_id"] for item in ordered_result["selected_items"]] == custom_order
    assert [item["question_id"] for item in ordered_result["export_items"]] == custom_order
    assert order_payload["data"]["parameters"]["question_order_mode"] == "custom"
    assert order_payload["data"]["parameters"]["custom_question_order"] == custom_order

    export_response = client.get(
        f"/api/papers/{paper['paper_id']}/export",
        params={"format": "json", "include_answers": True},
    )
    assert export_response.status_code == 200
    export_payload = json.loads(export_response.content)
    assert [item["question_id"] for item in export_payload["questions"]] == custom_order
    assert [item["question_id"] for item in export_payload["answers"]] == custom_order

    invalid_order_response = client.post(
        f"/api/papers/{paper['paper_id']}/order",
        json={"order_mode": "custom", "question_order": ["not-in-paper"]},
    )
    assert invalid_order_response.status_code == 200
    assert invalid_order_response.json()["success"] is False
    assert paper["total_score_actual"] == 12
    score_check = next(item for item in paper["constraint_report"] if item["name"] == "总分")
    assert score_check["passed"] is True


def test_v5_compose_preview_export_matches_preview_order():
    response = client.post(
        "/api/paper/compose-preview",
        json={
            "paper_title": "v5 一致性测试卷",
            "total_score": 20,
            "question_count": 10,
            "subject_ratios": {
                "数据结构": 0.25,
                "计算机组成原理": 0.25,
                "操作系统": 0.25,
                "计算机网络": 0.25,
            },
            "question_type_ratios": {"单选题": 1.0},
            "difficulty_distribution": {"easy": 0.3, "medium": 0.5, "hard": 0.2},
            "score_per_type": {"单选题": 2},
            "seed": 2026,
        },
    ).json()
    assert response["success"] is True
    preview_ids = [item["question_id"] for item in response["data"]["selected_items"]]
    paper_id = response["data"]["paper_id"]
    exported = client.get(
        f"/api/papers/{paper_id}/export",
        params={"format": "json", "include_answers": "true"},
    )
    payload = json.loads(exported.content.decode("utf-8"))
    assert [row["question_id"] for row in payload["questions"]] == preview_ids
    assert len(payload["answers"]) == len(preview_ids)


def test_generation_request_live_tier_uses_question_agent(monkeypatch):
    """主生成接口第一级应真正走 QuestionAgent + ValidateAgent，而非本地题库。"""
    from agent.question_agent import QuestionAgent

    class _AgentFakeLLM:
        def call(self, prompt, system_prompt="", model=None, temperature=None, json_mode=False):
            payload = {
                "stem": "设算法执行次数为 n log n，其渐近时间复杂度是（ ）。",
                "options": [
                    {"label": "A", "text": "O(n log n)"},
                    {"label": "B", "text": "O(n)"},
                    {"label": "C", "text": "O(log n)"},
                    {"label": "D", "text": "O(n²)"},
                ],
                "answer": "A",
                "analysis": "A 项正确：最高阶项为 n log n；B、C、D 项均遗漏或误判阶数。",
                "difficulty": 3,
                "misconception_tag_id": "MIS-DS-001",
                "misconception_tag": "时间复杂度分析复杂度误判",
            }
            return {
                "success": True,
                "content": json.dumps(payload, ensure_ascii=False),
                "input_tokens": 12,
                "output_tokens": 34,
                "msg": "ok",
            }

    fake_llm = _AgentFakeLLM()
    fake_agent = QuestionAgent(llm_client=fake_llm, workers=1)
    monkeypatch.setattr(main_module.generation_fallback, "_llm_client", fake_llm)
    monkeypatch.setattr(main_module.generation_fallback, "_question_agent", fake_agent)

    response = client.post(
        "/api/generation/request",
        json={
            "question_types": ["单选题"],
            "knowledge_points": ["KP-001"],
            "difficulty": "medium",
            "count": 1,
            "seed": 99,
        },
    ).json()
    assert response["success"] is True
    data = response["data"]
    assert data["source"] == "llm"
    assert data["selected_count"] == 1
    item = data["items"][0]
    assert item["question_id"].startswith("GEN-408-LLM-")
    assert item["source"] == "llm"
    assert item["source_type"] == "kg_rag_generated"
    assert item["generation_status"] == "llm_cached"
    assert item["validation_status"] == "passed"
    trace = item["generation_trace"]
    assert trace["success"] is True
    assert trace["validation"]["is_valid"] is True
    assert trace["prompt"]["system"] and trace["prompt"]["user"]


def test_legacy_frontend_review_endpoints_bridge_generated_batch():
    """旧前端 /api/reviews/pending -> /api/questions/{id} -> /api/questions/{id}/review 应接通当前生成批次。"""
    generated = client.post(
        "/api/generation/request",
        json={
            "question_types": ["单选题"],
            "knowledge_points": ["KP-001"],
            "count": 2,
            "seed": 11,
        },
    ).json()
    assert generated["success"] is True
    job_id = generated["data"]["job_id"]
    question_ids = generated["data"]["question_ids"]
    assert len(question_ids) == 2

    pending = client.get("/api/reviews/pending?page=1&page_size=20").json()
    assert pending["success"] is True
    pending_ids = [item["question_id"] for item in pending["data"]["items"]]
    assert set(question_ids) <= set(pending_ids)

    detail = client.get(f"/api/questions/{question_ids[0]}").json()
    assert detail["success"] is True
    assert detail["data"]["stem_text"]
    assert len(detail["data"]["options"]) >= 2

    approved = client.post(
        f"/api/questions/{question_ids[0]}/review",
        json={
            "decision": "approve",
            "comment": "旧前端审核通过",
            "reviewer": "legacy-cxj",
        },
    ).json()
    assert approved["success"] is True
    assert approved["data"]["review_status"] == "approved"

    returned = client.post(
        f"/api/questions/{question_ids[1]}/review",
        json={
            "decision": "return",
            "reason_code": "stem_unclear",
            "comment": "旧前端退回",
            "reviewer": "legacy-cxj",
        },
    ).json()
    assert returned["success"] is True
    assert returned["data"]["review_status"] == "rejected"

    job = client.get(f"/api/generation/{job_id}").json()["data"]
    assert job["review_summary"]["approved"] == 1
    assert job["review_summary"]["rejected"] == 1
    assert job["review_summary"]["pending"] == 0

    pending_after = client.get("/api/reviews/pending?page=1&page_size=20").json()
    pending_after_ids = [item["question_id"] for item in pending_after["data"]["items"]]
    assert not (set(question_ids) & set(pending_after_ids))

    history = client.get(f"/api/questions/{question_ids[0]}/review-history").json()
    assert history["success"] is True
    assert history["data"][0]["decision"] == "approve"


def test_v5_analyze_reuses_existing_analysis_unless_force():
    upload_id, analysis_id, analysis = _upload_and_analyze_v5_sample()
    reused = client.post(f"/api/exams/{upload_id}/analyze").json()
    assert reused["success"] is True
    assert reused["data"]["analysis_id"] == analysis_id
    assert reused["data"]["upload_id"] == upload_id
    default_body = client.post(
        f"/api/exams/{upload_id}/analyze", json={"force": False}
    ).json()
    assert default_body["success"] is True
    assert default_body["data"]["analysis_id"] == analysis_id
    forced = client.post(
        f"/api/exams/{upload_id}/analyze", json={"force": True}
    ).json()
    assert forced["success"] is True
    assert forced["data"]["analysis_id"] != analysis_id
    assert forced["data"]["knowledge_point_distribution"] == analysis["knowledge_point_distribution"]
    restored = client.get(f"/api/exams/{upload_id}/analysis").json()
    assert restored["success"] is True
    assert restored["data"]["analysis_id"] == forced["data"]["analysis_id"]


def test_v5_generation_accepts_selected_kp_ids_alias():
    response = client.post(
        "/api/generation/request",
        json={
            "question_types": ["单选题"],
            "selected_kp_ids": ["KP-001"],
            "count": 1,
            "seed": 2026,
        },
    ).json()
    assert response["success"] is True
    data = response["data"]
    assert data["requested"]["knowledge_points"] == ["KP-001"]
    assert data["items"]
    assert all(item["primary_kp_id"] == "KP-001" for item in data["items"])


def _v5_fixture_dir() -> Path:
    root = Path(__file__).resolve().parents[1]
    for candidate in (
        root / "tests" / "fixtures" / "mvp_flow_v5",
        root / "mvp_flow_v5" / "tests" / "fixtures" / "mvp_flow_v5",
    ):
        if candidate.is_dir():
            return candidate
    pytest.skip("MVP v5 mock fixture directory not present")


def _v5_fixture(name: str) -> dict:
    return json.loads((_v5_fixture_dir() / name).read_text(encoding="utf-8"))


def test_v5_mock_fixtures_are_self_consistent():
    upload = _v5_fixture("upload_success.json")
    assert upload["success"] is True
    assert {
        "upload_id",
        "original_name",
        "stored_name",
        "size_bytes",
        "content_type",
        "subject",
        "status",
        "message",
    } <= set(upload["data"])

    analysis = _v5_fixture("sample_analysis_success.json")["data"]
    assert {
        "upload_id",
        "analysis_id",
        "status",
        "question_count",
        "question_type_distribution",
        "knowledge_point_distribution",
        "difficulty_distribution",
        "style_summary",
        "kp_candidates",
    } <= set(analysis)

    batch = _v5_fixture("generation_batch_questions.json")
    assert batch["status"] == "completed"
    assert len(batch["items"]) == 10
    required_item_fields = {
        "question_id",
        "question_type",
        "subject",
        "stem_text",
        "options",
        "answer",
        "explanation_text",
        "primary_kp_id",
        "primary_kp_name",
        "difficulty",
        "bloom_level",
        "review_status",
        "is_placeholder",
    }
    for item in batch["items"]:
        assert required_item_fields <= set(item)
        assert item["question_type"] == "single_choice"
        assert len(item["options"]) == 4
        assert item["answer"] in {"A", "B", "C", "D"}

    decisions = _v5_fixture("review_decisions.json")
    approved = [row for row in decisions["decisions"] if row["decision"] == "approve"]
    rejected = [row for row in decisions["decisions"] if row["decision"] == "reject"]
    assert len(decisions["decisions"]) == 10
    assert len(approved) == 6
    assert len(rejected) == 4
    assert all(row.get("reason_code") or row.get("comment") for row in rejected)
    assert decisions["summary"] == {"total": 10, "approved": 6, "rejected": 4}

    preview = _v5_fixture("personalized_preview_success.json")["data"]
    approved_ids = {row["question_id"] for row in approved}
    assert {row["question_id"] for row in preview["selected_items"]} == approved_ids
    assert preview["question_count_actual"] == 6
    assert preview["question_count_requested"] == 6


def test_v5_api_flow_matches_mock_fixture_contract():
    upload_fixture = _v5_fixture("upload_success.json")
    analysis_fixture = _v5_fixture("sample_analysis_success.json")["data"]
    generation_fixture = _v5_fixture("generation_request_success.json")["data"]
    batch_fixture = _v5_fixture("generation_batch_questions.json")
    decisions_fixture = _v5_fixture("review_decisions.json")
    preview_fixture = _v5_fixture("personalized_preview_success.json")["data"]

    # 1. upload：字段覆盖 mock fixture，且沿用 BaseResponse 约定
    uploaded = client.post(
        "/api/exams/upload",
        data={"subject": "408 计算机学科专业基础"},
        files={
            "file": (
                "v5-contract-sample.docx",
                _build_v5_sample_docx(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    ).json()
    assert uploaded["success"] is True
    assert set(upload_fixture["data"]) <= set(uploaded["data"])
    assert uploaded["msg"] == upload_fixture["msg"]
    upload_id = uploaded["data"]["upload_id"]

    # 2. analyze：force=false 复用已有结果，响应覆盖 fixture 字段
    analyzed = client.post(
        f"/api/exams/{upload_id}/analyze", json={"force": False}
    ).json()
    assert analyzed["success"] is True
    assert set(analysis_fixture) <= set(analyzed["data"])
    assert analyzed["data"]["analysis_id"].startswith("analysis-")
    kps = [row["kp_id"] for row in analyzed["data"]["kp_candidates"]]
    assert kps
    assert all(row["kp_id"].startswith("KP-") and row["kp_name"] for row in analyzed["data"]["kp_candidates"])

    # 3. generation：字段覆盖 fixture，单批 10 题
    generated = client.post(
        "/api/generation/request",
        json={
            "question_types": ["单选题"],
            "knowledge_points": kps,
            "count": 10,
            "seed": 2026,
            "upload_id": upload_id,
            "analysis_id": analyzed["data"]["analysis_id"],
        },
    ).json()
    assert generated["success"] is True
    data = generated["data"]
    assert set(generation_fixture) <= set(data)
    assert data["selected_count"] == 10
    assert len(data["question_ids"]) == 10
    fixture_item_fields = set(batch_fixture["items"][0])
    for item in data["items"]:
        assert fixture_item_fields <= set(item)
        assert item["question_type"] == "single_choice"
        assert len(item["options"]) == 4
        assert item["answer"] in {"A", "B", "C", "D"}
        assert item["review_status"] == "pending_review"
        assert item["is_placeholder"] is False

    # 4. review：用 fixture 的 6 approve + 4 reject 驱动实际批次审核
    job_id = data["job_id"]
    question_ids = data["question_ids"]
    for question_id, decision in zip(question_ids, decisions_fixture["decisions"]):
        payload = {
            "question_id": question_id,
            "decision": decision["decision"],
            "reason_code": decision.get("reason_code"),
            "comment": decision.get("comment"),
            "reviewer": decision.get("reviewer", "tester"),
        }
        reviewed = client.post(
            f"/api/generation/{job_id}/review", json=payload
        ).json()
        assert reviewed["success"] is True
        assert {
            "review_id",
            "job_id",
            "question_id",
            "decision",
            "reviewer",
        } <= set(reviewed["data"])
        assert reviewed["data"]["decision"] == decision["decision"]

    job = client.get(f"/api/generation/{job_id}").json()["data"]
    assert job["review_summary"]["approved"] == decisions_fixture["summary"]["approved"]
    assert job["review_summary"]["rejected"] == decisions_fixture["summary"]["rejected"]
    assert job["review_summary"]["pending"] == 0
    approved_ids = {
        question_id
        for question_id, decision in zip(question_ids, decisions_fixture["decisions"])
        if decision["decision"] == "approve"
    }
    rejected_ids = set(question_ids) - approved_ids

    # 5. personalized-preview：只读取 approved 题，响应覆盖 fixture 字段
    preview = client.post(
        "/api/papers/personalized-preview",
        json={
            "student_id": "demo-student",
            "paper_title": preview_fixture["paper_title"],
            "question_count": preview_fixture["question_count_requested"],
            "total_score": preview_fixture["total_score_requested"],
            "time_limit": 30,
            "weak_knowledge_weights": {"KP-036": 1.0, "KP-057": 1.0},
            "subject": None,
            "only_approved": True,
            "generation_job_id": job_id,
            "include_blind_test": False,
            "include_fallback": False,
            "seed": 2026,
        },
    ).json()
    assert preview["success"] is True
    preview_data = preview["data"]
    assert set(preview_fixture) <= set(preview_data)
    selected_ids = [item["question_id"] for item in preview_data["selected_items"]]
    assert len(selected_ids) == 6
    assert set(selected_ids) == approved_ids
    assert not (set(selected_ids) & rejected_ids)
    assert all(
        item["question_type"] == "single_choice"
        for item in preview_data["selected_items"]
    )
    constraint_names = {row["name"] for row in preview_data["constraint_report"]}
    assert {"题量", "总分", "只使用 approved 题"} <= constraint_names

    # 6. export：预览与导出一致，且导出不暴露内部字段
    exported = client.get(
        f"/api/papers/{preview_data['paper_id']}/export",
        params={"format": "json", "include_answers": "true"},
    )
    assert exported.status_code == 200
    exported_payload = json.loads(exported.content.decode("utf-8"))
    assert [row["question_id"] for row in exported_payload["questions"]] == selected_ids
    assert exported_payload["paper"]["generation_job_id"] == job_id
    assert exported_payload["paper"]["upload_id"] == upload_id
    assert exported_payload["paper"]["analysis_id"] == analyzed["data"]["analysis_id"]
    assert all(
        row["question_type"] == "single_choice"
        for row in exported_payload["questions"]
    )
    assert len(exported_payload["answers"]) == 6
    for hidden_field in (
        "answer",
        "explanation_text",
        "source",
        "source_type",
        "generation_status",
        "validation_status",
        "is_placeholder",
        "generation_trace",
        "review_status",
        "review_decision",
        "seed_priority",
        "difficulty_source",
        "bloom_level_source",
    ):
        assert all(hidden_field not in row for row in exported_payload["questions"])

    # 7. DOCX：可打开，题目/答案与预览一致
    from docx import Document

    docx_response = client.get(
        f"/api/papers/{preview_data['paper_id']}/export",
        params={"format": "docx", "include_answers": "true"},
    )
    assert docx_response.status_code == 200
    assert "wordprocessingml.document" in docx_response.headers["content-type"]
    exported_doc = Document(io.BytesIO(docx_response.content))
    docx_text = "\n".join(paragraph.text for paragraph in exported_doc.paragraphs)
    for row in exported_payload["questions"]:
        assert row["stem_text"] in docx_text
    assert "参考答案与解析" in docx_text
    for row in exported_payload["answers"]:
        assert f"答案：{row['answer']}" in docx_text


def test_v5_generation_accepts_single_choice_type_alias():
    response = client.post(
        "/api/generation/request",
        json={
            "question_types": ["single_choice"],
            "knowledge_points": ["KP-001"],
            "count": 1,
            "seed": 2026,
        },
    ).json()
    assert response["success"] is True
    data = response["data"]
    assert data["requested"]["question_types"] == ["单选题"]
    assert data["items"][0]["question_type"] == "single_choice"


def test_v5_failure_fixture_contract_matches_failed_generation():
    failure_fixture = _v5_fixture("generation_request_failed.json")
    response = client.post(
        "/api/generation/request",
        json={
            "subject": "不存在学科",
            "question_types": ["单选题"],
            "count": 1,
            "seed": 2026,
        },
    ).json()
    assert response["success"] is False
    assert set(failure_fixture["data"]) <= set(response["data"])
    assert response["data"]["status"] == "failed"
    assert response["data"]["question_ids"] == []
    assert response["data"]["items"] == []
    assert response["data"]["selected_count"] == 0
    assert response["data"]["source"] is None
    assert response["data"]["mode"] == "generation_failed"
    assert response["data"]["note"]
