from __future__ import annotations

import os
from pathlib import Path

TEST_DB = Path("data/runtime/test_week2.sqlite3").resolve()
TEST_DB.parent.mkdir(parents=True, exist_ok=True)
TEST_DB.unlink(missing_ok=True)
os.environ["A2E_RUNTIME_DB"] = str(TEST_DB)

from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app


client = TestClient(app)


class _FakeLLM:
    """API 测试用假 LLM：避免真实网络请求，返回结构合规的单选题。"""

    def call(self, prompt, system_prompt="", model=None, temperature=None, json_mode=False):
        content = (
            '{"stem": "设某算法的时间复杂度为 O(n log n)，当 n 增大时其增长量级为（ ）。",'
            '"options": [{"label":"A","text":"O(n log n)"},{"label":"B","text":"O(n)"},'
            '{"label":"C","text":"O(log n)"},{"label":"D","text":"O(n²)"}],'
            '"answer":"A",'
            '"analysis":"A 项正确：最高阶项为 n log n；B 项错误：漏掉 log 因子；'
            'C 项错误：少乘 n；D 项错误：把算法误判为平方级。",'
            '"difficulty":3,"misconception_tag_id":"MIS-DS-001",'
            '"misconception_tag":"时间复杂度分析复杂度误判"}'
        )
        return {"success": True, "content": content, "input_tokens": 10, "output_tokens": 20, "msg": "ok"}


def test_health_and_dataset_counts():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["dataset_questions"] == 300
    assert payload["data"]["blind_test_total"] == 0
    assert payload["data"]["image_gap_total"] == 0


def test_question_bank_default_184_and_fallback_filters():
    default = client.get("/api/questions", params={"page": 1, "page_size": 1}).json()["data"]
    assert default["total"] == 184
    full = client.get(
        "/api/questions", params={"page": 1, "page_size": 1, "include_fallback": "true"}
    ).json()["data"]
    assert full["total"] == 300
    placeholders = client.get(
        "/api/questions", params={"page": 1, "page_size": 20, "is_placeholder": "true"}
    ).json()["data"]
    assert placeholders["total"] == 116
    assert all(item["is_placeholder"] is True for item in placeholders["items"])


def test_seed_questions_expose_difficulty_and_bloom_labels():
    page = client.get(
        "/api/questions", params={"page": 1, "page_size": 100, "search": "408-"}
    ).json()["data"]
    seeds = [item for item in page["items"] if item["source_type"] == "seed"]
    assert seeds
    assert all(item["difficulty"] in {"easy", "medium", "hard"} for item in seeds)
    assert all(
        item["bloom_level"]
        in {"remember", "understand", "apply", "analyze", "evaluate", "create"}
        for item in seeds
    )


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


def test_generated_question_bank_filters():
    default = client.get(
        "/api/generated-questions", params={"page": 1, "page_size": 1}
    ).json()["data"]
    assert default["total"] == 184
    full = client.get(
        "/api/generated-questions",
        params={"page": 1, "page_size": 1, "include_fallback": "true"},
    ).json()["data"]
    assert full["total"] == 300
    fallback = client.get(
        "/api/generated-questions",
        params={
            "page": 1,
            "page_size": 20,
            "source_type": "kg_rag_deterministic_fallback",
        },
    ).json()["data"]
    assert fallback["total"] == 116
    assert all(item["is_placeholder"] is True for item in fallback["items"])


def test_experiment_metrics_and_question_summary():
    metrics = client.get("/api/metrics/experiment").json()["data"]
    assert metrics["overall"]["total"] == 300
    assert metrics["overall"]["passed"] == 300
    assert metrics["overall"]["pass_rate"] == 1.0
    summary = client.get("/api/metrics/questions/summary").json()["data"]
    assert summary["total_questions"] == 300
    assert summary["seed_questions"] == 100
    assert summary["generated_questions"] == 200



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


def test_frozen_contract_generate_returns_mcquestion(monkeypatch):
    # 出题 Agent 已接入真实 LLM：用假客户端隔离网络，保持契约测试可复现
    monkeypatch.setattr(main_module._question_agent, "_llm_client", _FakeLLM())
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


def test_frontend_is_served():
    response = client.get("/app/")
    assert response.status_code == 200
    assert "408 智能测评工作台" in response.text


def test_dashboard_and_stage4_metrics_endpoints():
    dashboard = client.get("/api/metrics/dashboard")
    assert dashboard.status_code == 200
    data = dashboard.json()["data"]
    assert data["question_total"] == 300
    assert data["seed_question_total"] == 100
    assert data["placeholder_count"] == 116
    assert data["validation_pass_rate"] == 1.0
    assert data["blind_review_summary"]["total"] == 0

    stage4 = client.get("/api/metrics/stage4.csv")
    assert stage4.status_code == 200
    assert "text/csv" in stage4.headers["content-type"]
    text = stage4.text.lstrip("﻿")
    assert "indicator_id,indicator,value,target,status,source" in text
    assert "DATA-01,冻结题库总量,300" in text
    assert "DATA-03,知识点覆盖,110" in text


def test_paper_compose_endpoint_returns_exam_paper():
    def question(index: int, kp: str, difficulty: str) -> dict:
        return {
            "question_id": f"API-COMPOSE-{index}",
            "question_type": "single_choice",
            "stem": f"第 {index} 题：关于{kp}的说法，正确的是？",
            "options": {
                "A": f"{kp} 选项 A",
                "B": f"{kp} 选项 B",
                "C": f"{kp} 选项 C",
                "D": f"{kp} 选项 D",
            },
            "answer": "A",
            "knowledge_point": kp,
            "difficulty": difficulty,
            "analysis": "A 正确，B/C/D 错误。",
        }

    pool = [
        question(index, kp, difficulty)
        for index, (kp, difficulty) in enumerate(
            [
                ("队列的定义与操作", "easy"),
                ("队列的定义与操作", "medium"),
                ("栈的定义与操作", "medium"),
                ("栈的定义与操作", "hard"),
            ],
            start=1,
        )
    ]
    payload = {
        "question_pool": pool,
        "blueprint": {
            "exam_title": "API 组卷测试卷",
            "total_score": 8,
            "total_question_count": 4,
            "question_type_ratio": {"single_choice": 1.0},
            "knowledge_scope": ["队列的定义与操作", "栈的定义与操作"],
            "difficulty_distribution": {"easy": 0.25, "medium": 0.5, "hard": 0.25},
        },
        "seed": 2024,
        "paper_id": "PAPER-API-COMPOSE",
    }
    response = client.post("/api/paper/compose", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["paper_id"] == "PAPER-API-COMPOSE"
    assert data["paper_title"] == "API 组卷测试卷"
    assert data["total_questions"] == 4
    assert data["total_score"] == 8
    assert len(data["questions"]) == 4
    assert data["coverage_rate"] == 1.0

    dashboard = client.get("/api/metrics/dashboard").json()["data"]
    assert dashboard["composed_paper_total"] >= 1
    assert dashboard["latest_paper"]["paper_id"] == "PAPER-API-COMPOSE"
    assert dashboard["latest_paper"]["total_questions"] == 4


def test_quality_report_persists_to_dashboard_metrics():
    question = {
        "question_id": "API-QUALITY-001",
        "question_type": "single_choice",
        "stem": "以下哪种数据结构是先进先出？",
        "options": {"A": "栈", "B": "队列", "C": "链表", "D": "树"},
        "answer": "B",
        "knowledge_point": "队列的定义与操作",
        "difficulty": "medium",
        "analysis": "队列先进先出；栈后进先出。",
    }
    before = client.get("/api/metrics/dashboard").json()["data"]
    response = client.post(
        "/api/quality/report", json={"question": question, "use_cache": False}
    )
    assert response.status_code == 200
    assert response.json()["success"] is True

    after = client.get("/api/metrics/dashboard").json()["data"]
    assert after["quality_report_total"] == before["quality_report_total"] + 1
    assert after["validation_run_total"] == after["quality_report_total"]
    assert after["quality_status_distribution"].get("valid", 0) + after[
        "quality_status_distribution"
    ].get("pending_review", 0) >= 1
    assert after["mean_combined_confidence"] is not None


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
