from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INDEX_HTML = (ROOT / "cxj-frontend" / "web" / "index.html").read_text(
    encoding="utf-8"
)
APP_JS = (ROOT / "cxj-frontend" / "web" / "app.js").read_text(encoding="utf-8")


def test_compose_page_defaults_match_mvp_single_choice_pool():
    assert 'id="paper-score" type="number" value="20"' in INDEX_HTML
    assert 'id="paper-count" type="number" value="10"' in INDEX_HTML
    assert 'id="type-single" type="number" step="0.01" value="1.00"' in INDEX_HTML
    assert (
        'id="type-comprehensive" type="number" step="0.01" value="0.00"'
        in INDEX_HTML
    )


def test_generation_failure_message_keeps_request_id():
    assert "request_id=[^）)]+" in APP_JS
    assert "requestIdMatch[0]" in APP_JS
