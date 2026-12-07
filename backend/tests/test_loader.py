"""Phase 1 tests: loading only the approved corpus, with retry and parsing."""
from __future__ import annotations

import json

import pytest

from app.config import CORPUS, CORPUS_URLS
from app.pipeline import loader


class FakeResponse:
    def __init__(self, text: str, status_code: int = 200) -> None:
        self.text = text
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(f"status {self.status_code}")


class FakeSession:
    """Records requested URLs and returns canned HTML per URL."""

    def __init__(self, html_by_url: dict[str, str], fail_urls: set[str] | None = None) -> None:
        self.html_by_url = html_by_url
        self.fail_urls = fail_urls or set()
        self.requested: list[str] = []

    def get(self, url: str, **_kwargs) -> FakeResponse:
        self.requested.append(url)
        if url in self.fail_urls:
            import requests

            raise requests.ConnectionError("boom")
        return FakeResponse(self.html_by_url.get(url, "<html><body>empty</body></html>"))


SAMPLE_HTML = """
<html><head>
  <title>HDFC ELSS Tax Saver Fund Direct Plan Growth - Groww</title>
  <meta property="og:title" content="HDFC ELSS Tax Saver Fund Direct Plan Growth - Groww" />
</head><body>
  <nav>Home Funds</nav>
  <main>
    <h1>HDFC ELSS Tax Saver Fund</h1>
    <h2>Lock-in</h2>
    <p>The lock-in period is 3 years.</p>
    <script>console.log('noise')</script>
  </main>
  <footer>copyright</footer>
</body></html>
"""


def test_extract_title_strips_groww_suffix() -> None:
    title = loader._extract_title(SAMPLE_HTML, fallback="x")
    assert title == "HDFC ELSS Tax Saver Fund Direct Plan Growth"


def test_extract_text_drops_nav_footer_script() -> None:
    text = loader.extract_text(SAMPLE_HTML)
    assert "lock-in period is 3 years" in text.lower()
    assert "console.log" not in text
    assert "copyright" not in text.lower()


def test_load_corpus_requests_only_approved_urls() -> None:
    html_by_url = {url: SAMPLE_HTML for url in CORPUS_URLS}
    session = FakeSession(html_by_url)

    documents, failures = loader.load_corpus(session=session)

    assert failures == []
    assert len(documents) == 5
    assert session.requested == list(CORPUS_URLS)
    assert set(session.requested) <= set(CORPUS_URLS)
    for document in documents:
        assert document.text.strip()
        assert document.title
        assert document.url in CORPUS_URLS
        assert document.fetched_at


def test_load_corpus_reports_failures_explicitly() -> None:
    html_by_url = {url: SAMPLE_HTML for url in CORPUS_URLS}
    failing = {CORPUS_URLS[0]}
    session = FakeSession(html_by_url, fail_urls=failing)

    documents, failures = loader.load_corpus(session=session)

    assert len(documents) == 4
    assert len(failures) == 1
    assert failures[0][0] == CORPUS_URLS[0]


def test_fetch_page_retries_then_raises(monkeypatch) -> None:
    session = FakeSession({}, fail_urls={CORPUS_URLS[0]})
    monkeypatch.setattr(loader.time, "sleep", lambda _seconds: None)

    with pytest.raises(RuntimeError):
        loader.fetch_page(CORPUS_URLS[0], session=session, attempts=3)

    # 3 attempts, no extra URLs.
    assert session.requested == [CORPUS_URLS[0]] * 3


def test_corpus_matches_config() -> None:
    assert len(CORPUS) == 5
    assert [str(page["url"]) for page in CORPUS] == list(CORPUS_URLS)


NEXT_DATA = {
    "props": {
        "pageProps": {
            "mfServerSideData": {
                "scheme_name": "HDFC Large Cap Fund Direct Growth",
                "expense_ratio": 1.0,
                "exit_load": "Exit load of 1% if redeemed within 1 year",
                "min_sip_investment": 100,
                "min_investment_amount": 100,
                "lock_in": {"years": None, "months": None, "days": None},
                "nfo_risk": "Moderately High Riskometer",
                "benchmark_name": "NIFTY 100 Total Return Index",
            }
        }
    }
}

NEXT_DATA_HTML = (
    "<html><head><title>HDFC Large Cap Fund Direct Growth - Groww</title></head><body>"
    f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(NEXT_DATA)}</script>'
    "<main><p>Some visible fund text.</p></main>"
    "</body></html>"
)

ELSS_NEXT_DATA = {
    "props": {
        "pageProps": {
            "mfServerSideData": {
                "scheme_name": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
                "lock_in": {"years": 3, "months": 0, "days": 0},
            }
        }
    }
}


def test_extract_structured_facts_from_next_data() -> None:
    facts = loader.extract_structured_facts(NEXT_DATA_HTML)
    assert "Expense ratio: 1.0%" in facts
    assert "Exit load: Exit load of 1% if redeemed within 1 year" in facts
    assert "Minimum SIP: INR 100" in facts
    assert "Lock-in: Not applicable" in facts
    assert "Riskometer: Moderately High Riskometer" in facts
    assert "Benchmark: NIFTY 100 Total Return Index" in facts


def test_extract_structured_facts_formats_elss_lock_in() -> None:
    html = f'<html><body><script id="__NEXT_DATA__">{json.dumps(ELSS_NEXT_DATA)}</script></body></html>'
    facts = loader.extract_structured_facts(html)
    assert "Lock-in: 3 years" in facts


def test_extract_structured_facts_empty_without_next_data() -> None:
    assert loader.extract_structured_facts("<html><body>plain</body></html>") == ""


def test_parse_document_combines_facts_and_visible_text() -> None:
    title, text = loader.parse_document(NEXT_DATA_HTML, CORPUS_URLS[1])
    assert title == "HDFC Large Cap Fund Direct Growth"
    assert "Expense ratio: 1.0%" in text
    assert "visible fund text" in text.lower()


SECTION_HTML = """
<html><body>
  <nav>Menu links</nav>
  <main>
    <h1>HDFC Fund Direct Growth</h1>
    <p>Intro text.</p>
    <h3>Exit Load</h3>
    <p>Exit load of 1% if redeemed within 1 year.</p>
    <h3>Lock-in</h3>
    <ul><li>Lock-in of 3 years.</li></ul>
  </main>
  <footer>copyright footer</footer>
</body></html>
"""


def test_extract_sections_groups_text_by_heading() -> None:
    sections = loader.extract_sections(SECTION_HTML)
    by_heading = {section.heading: section.text for section in sections}
    assert by_heading["HDFC Fund Direct Growth"] == "Intro text."
    assert "Exit load of 1%" in by_heading["Exit Load"]
    assert by_heading["Lock-in"] == "Lock-in of 3 years."
    joined = " ".join(section.text for section in sections).lower()
    assert "menu links" not in joined
    assert "copyright" not in joined


def test_load_corpus_attaches_key_facts_section() -> None:
    html_by_url = {url: NEXT_DATA_HTML for url in CORPUS_URLS}
    session = FakeSession(html_by_url)

    documents, _ = loader.load_corpus(session=session)
    document = documents[0]

    assert document.sections
    assert document.sections[0].heading == "Key facts"
    assert "Expense ratio: 1.0%" in document.sections[0].text


def test_extract_sections_captures_leaf_div_text() -> None:
    html = (
        "<html><body><main>"
        "<h4>Exit load</h4>"
        "<div>Exit load of 1% if redeemed within 1 year</div>"
        "<h4>Lock-in</h4>"
        "<div>Lock-in of 3 years</div>"
        "</main></body></html>"
    )
    sections = loader.extract_sections(html)
    by_heading = {section.heading: section.text for section in sections}
    assert by_heading["Exit load"] == "Exit load of 1% if redeemed within 1 year"
    assert by_heading["Lock-in"] == "Lock-in of 3 years"
