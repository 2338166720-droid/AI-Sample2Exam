from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_JS = (ROOT / "cxj-frontend" / "web" / "app.js").read_text(encoding="utf-8")
INDEX_HTML = (ROOT / "cxj-frontend" / "web" / "index.html").read_text(
    encoding="utf-8"
)


def test_generation_page_uses_p5_endpoint_and_source_display():
    assert "/api/generation/request" in APP_JS
    assert "/api/question/generate" not in APP_JS
    assert "function generationSourceLabel" in APP_JS
    assert 'llm: "实时 LLM 生成"' in APP_JS
    assert 'cache: "LLM 缓存题"' in APP_JS
    assert 'frozen: "冻结题库"' in APP_JS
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
    assert "三级兜底" in INDEX_HTML


def test_p7_compose_defaults_match_mvp_single_choice_pool():
    assert 'id="paper-score" type="number" value="20"' in INDEX_HTML
    assert 'id="paper-count" type="number" value="10"' in INDEX_HTML
    assert 'id="type-single" type="number" step="0.01" value="1.00"' in INDEX_HTML
    assert 'id="type-comprehensive" type="number" step="0.01" value="0.00"' in INDEX_HTML


def test_p7_generation_ui_only_offers_single_choice_and_has_favicon():
    assert '<select id="gen-type"><option value="单选题">单选题（MVP）</option></select>' in INDEX_HTML
    assert 'rel="icon" href="data:,"' in INDEX_HTML
