import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_JS = (ROOT / "cxj-frontend" / "web" / "app.js").read_text(encoding="utf-8")
INDEX_HTML = (ROOT / "cxj-frontend" / "web" / "index.html").read_text(
    encoding="utf-8"
)
FIXTURES = ROOT / "tests" / "fixtures" / "mvp_flow_v5"
WEB_FIXTURES = ROOT / "cxj-frontend" / "web" / "mock" / "mvp_flow_v5"


def _json(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_v5_flow_nav_order_and_analysis_page():
    labels = [
        "上传样例卷",
        "样卷分析",
        "AI 生成题目",
        "人工审核",
        "组卷与导出",
    ]
    positions = [INDEX_HTML.index(label) for label in labels]
    assert positions == sorted(positions)
    assert 'data-page="metrics"' not in INDEX_HTML
    assert 'data-page="blind"' not in INDEX_HTML
    assert 'data-page="questions"' not in INDEX_HTML
    assert 'data-page="generated-bank"' not in INDEX_HTML
    assert 'data-page="dashboard"' not in INDEX_HTML
    assert 'id="analysis"' in INDEX_HTML
    assert 'id="run-analysis"' in INDEX_HTML
    assert 'id="approve-all-review"' in INDEX_HTML
    assert 'approveAllPendingReviews' in APP_JS
    assert 'id="analysis-to-generate"' in INDEX_HTML
    assert 'id="gen-year-from"' not in INDEX_HTML
    assert 'id="gen-year-to"' not in INDEX_HTML
    assert 'id="flow-compose-form"' in INDEX_HTML


def test_v5_flow_state_and_endpoints_are_wired():
    for field_name in (
        "upload_id",
        "analysis_id",
        "selected_kp_ids",
        "job_id",
        "paper_id",
    ):
        assert field_name in APP_JS
    assert "FLOW_STORAGE_KEY" in APP_JS
    assert "/analyze" in APP_JS
    assert "/analysis" in APP_JS
    assert "/api/generation/${encodeURIComponent(jobId)}/review" in APP_JS
    assert "generation_job_ids: jobIds" in APP_JS
    assert "knowledge_points: knowledgeValues" in APP_JS
    assert "/api/papers/${encodeURIComponent(paperId)}/order" in APP_JS
    assert 'data-save-paper-order=' in APP_JS
    assert "only_approved: true" in APP_JS
    assert 'get("mockFlow") === "1"' in APP_JS
    assert "/api/reviews/pending" not in APP_JS


def test_v5_fixtures_and_mock_assets_match_demo_counts():
    analysis = _json("sample_analysis_success.json")["data"]
    assert analysis["analysis_id"]
    assert analysis["kp_candidates"]
    batch = _json("generation_batch_questions.json")
    assert len(batch["items"]) == 10
    assert all(item["question_type"] == "single_choice" for item in batch["items"])
    decisions = _json("review_decisions.json")["summary"]
    assert decisions == {"total": 10, "approved": 6, "rejected": 4}
    preview = _json("personalized_preview_success.json")["data"]
    assert len(preview["selected_items"]) == 6

    for source in FIXTURES.glob("*.json"):
        mirror = WEB_FIXTURES / source.name
        assert mirror.exists()
        assert json.loads(mirror.read_text(encoding="utf-8")) == json.loads(
            source.read_text(encoding="utf-8")
        )


def test_flow_question_meta_hides_internal_fields():
    start = APP_JS.index("function flowQuestionMeta")
    end = APP_JS.index("function questionDetailPath", start)
    block = APP_JS[start:end]
    for forbidden in (
        "source_type",
        "generation_status",
        "validation_status",
        "is_placeholder",
        "generation_trace",
        "year",
    ):
        assert forbidden not in block
