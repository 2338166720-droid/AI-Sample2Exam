from __future__ import annotations

import os
from pathlib import Path

TEST_DB = Path("data/runtime/test_week2.sqlite3").resolve()
TEST_DB.parent.mkdir(parents=True, exist_ok=True)
TEST_DB.unlink(missing_ok=True)
os.environ["A2E_RUNTIME_DB"] = str(TEST_DB)

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_and_dataset_counts():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["dataset_questions"] == 846
    assert payload["data"]["blind_test_total"] == 47
    assert payload["data"]["image_gap_total"] == 0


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


def test_image_resources_are_question_scoped_and_served():
    page = client.get(
        "/api/questions",
        params={"page": 1, "page_size": 50, "has_images": "true"},
    ).json()
    question_id = page["data"]["items"][0]["question_id"]
    detail = client.get(f"/api/questions/{question_id}").json()
    assert detail["data"]["image_resources"]
    resource = detail["data"]["image_resources"][0]
    assert resource["available"] is True

    image = client.get(resource["url"])
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/")

    solution = client.get("/api/questions/408-2025-003/images/0")
    assert solution.status_code == 404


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
    assert data["total_questions"] == 300
    assert data["generated_questions"] == 200
    assert data["seed_questions"] == 100
    assert data["validation_pass_rate"] == 1.0
    assert data["generation_request_success_rate"] == 1.0
    assert data["knowledge_point_coverage"] == 110
    assert list(data["difficulty_distribution"]) == ["easy", "medium", "hard"]
    assert data["difficulty_distribution"] == {"easy": 57, "medium": 93, "hard": 50}
    assert data["answer_distribution"] == {"A": 148, "B": 68, "C": 50, "D": 34}
    assert data["unclassified_counts"] == {"difficulty": 100, "bloom": 100}


def test_frozen_contract_generate_returns_mcquestion():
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
                "misconception_tag": "队列先进先出",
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
        "misconception_tag": "队列先进先出",
        "analysis": "队列遵循先进先出原则。",
        "source": "integration-test"
    }
    response = client.post(
        "/api/quality/report",
        json={"question": question, "question_pool": []},
    ).json()
    assert response["success"] is True
    data = response["data"]
    assert data["review_status"] in {"passed", "pending_review", "failed"}
    assert 0 <= data["combined_confidence"] <= 1
    assert data["validation_report"]["is_valid"] is True
    assert data["pipeline_steps"] == ["validation", "calibration"]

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
