from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_JS = (ROOT / "cxj-frontend" / "web" / "app.js").read_text(encoding="utf-8")
INDEX_HTML = (ROOT / "cxj-frontend" / "web" / "index.html").read_text(
    encoding="utf-8"
)


def test_generation_page_uses_v5_endpoint_and_failure_contract():
    assert "/api/generation/request" in APP_JS
    assert "/api/question/generate" not in APP_JS
    assert "const statusParts" in APP_JS
    assert "request_id=" in APP_JS
    assert "Array.isArray(item.options)" in APP_JS


def test_compose_and_export_keep_p5_contract():
    assert "/api/paper/compose-preview" in APP_JS
    assert "/api/papers/export" not in APP_JS
    assert "/export?${params}" in APP_JS
    assert "constraint_report" in APP_JS
    assert "irt_difficulty_distribution" in APP_JS
    assert "question_count_requested" in APP_JS
    assert "total_score_requested" in APP_JS
    assert "allowFailure: true" in APP_JS


def test_frontend_filters_placeholders_as_secondary_guard():
    assert "function visibleQuestions" in APP_JS
    assert "item.is_placeholder !== true" in APP_JS
    assert APP_JS.count("visibleQuestions(") >= 6


def test_p7_compose_defaults_match_mvp_single_choice_pool():
    assert 'id="flow-paper-count" type="number" min="1" max="20" value="6"' in INDEX_HTML
    assert 'id="flow-paper-score" type="number" min="1" value="12"' in INDEX_HTML
    assert 'id="flow-paper-time" type="number" min="5" value="30"' in INDEX_HTML


def test_p7_generation_ui_offers_single_and_comprehensive_and_has_favicon():
    assert '<option value="单选题">单选题</option>' in INDEX_HTML
    assert '<select id="gen-type" multiple size="2">' in INDEX_HTML
    assert '<option value="综合应用题">综合应用题</option>' in INDEX_HTML
    assert 'rel="icon" href="data:,"' in INDEX_HTML
