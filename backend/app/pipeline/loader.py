"""Stage 1 — Loading.

Fetches and parses **only** the five approved pages in ``config.CORPUS``.
The loader never follows links: the only URLs it ever requests are the exact
corpus URLs (PRD section 5.1).

Groww renders most scheme facts from the page's embedded ``__NEXT_DATA__``
JSON (expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark).
That JSON is part of the public page HTML, so we parse it alongside the
visible text. No other pages or internal links are fetched.

CLI (run from ``backend/``)::

    python -m app.pipeline.loader
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

import requests
from bs4 import BeautifulSoup

from ..config import CORPUS

try:  # trafilatura is preferred; BeautifulSoup is the fallback.
    import trafilatura
except Exception:  # pragma: no cover - import guard
    trafilatura = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
REQUEST_TIMEOUT = 20  # seconds
MAX_ATTEMPTS = 3
BACKOFF_BASE = 1.5  # seconds; delay = BACKOFF_BASE ** attempt

# Text-bearing tags attributed to the current heading. A ``div`` is only used
# when it is a leaf text container (no structural block children).
_TEXT_CONTAINER_TAGS = {"p", "li", "td", "th", "dd", "dt", "blockquote", "figcaption", "div"}
_STRUCTURAL_CHILD_TAGS = {
    "p", "li", "td", "th", "dd", "dt", "blockquote", "figcaption",
    "div", "ul", "ol", "table", "section", "article",
    "h1", "h2", "h3", "h4",
}
_NOISE_TAGS = ["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg", "iframe"]


@dataclass
class Section:
    """A heading plus the text that follows it (h1–h4 scope)."""

    heading: str
    level: int
    text: str


@dataclass
class Document:
    """A loaded source page (architecture.md section 7.1)."""

    url: str
    title: str
    fetched_at: str
    text: str
    scheme: str = ""
    category: str = ""
    sections: list[Section] = field(default_factory=list)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _headers() -> dict[str, str]:
    return {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
    }


def fetch_page(
    url: str,
    *,
    session: requests.Session | None = None,
    attempts: int = MAX_ATTEMPTS,
    timeout: int = REQUEST_TIMEOUT,
) -> str:
    """Fetch a single URL with retry + exponential backoff.

    Only the caller-provided ``url`` is ever requested. This function does not
    parse or follow any links.
    """
    sess = session or requests.Session()
    last_error: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            response = sess.get(url, headers=_headers(), timeout=timeout)
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            last_error = exc
            if attempt < attempts:
                delay = BACKOFF_BASE ** attempt
                logger.warning(
                    "fetch failed (%d/%d) for %s: %s; retrying in %.1fs",
                    attempt,
                    attempts,
                    url,
                    exc,
                    delay,
                )
                time.sleep(delay)

    raise RuntimeError(f"failed to fetch {url} after {attempts} attempts: {last_error}")


def _clean_text(raw: str) -> str:
    """Normalize whitespace while keeping line breaks between blocks."""
    lines = [" ".join(line.split()) for line in raw.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _extract_title(html: str, fallback: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    og = soup.find("meta", attrs={"property": "og:title"})
    if og and og.get("content"):
        title = str(og["content"])
    elif soup.title and soup.title.string:
        title = soup.title.string
    else:
        h1 = soup.find("h1")
        title = h1.get_text(" ", strip=True) if h1 else ""

    title = " ".join(title.split())
    for suffix in (" - Groww", " | Groww", " – Groww"):
        if title.endswith(suffix):
            title = title[: -len(suffix)].strip()
    return title or fallback


def _beautifulsoup_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(
        ["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg", "iframe"]
    ):
        tag.decompose()

    main = soup.find("main") or soup.find("article") or soup.body or soup
    return _clean_text(main.get_text("\n"))


def extract_text(html: str) -> str:
    """Extract the main visible text, preferring trafilatura."""
    if trafilatura is not None:
        try:
            extracted = trafilatura.extract(
                html,
                include_comments=False,
                include_tables=True,
                include_links=False,
                favor_precision=True,
            )
            if extracted and extracted.strip():
                return _clean_text(extracted)
        except Exception as exc:  # pragma: no cover - defensive
            logger.debug("trafilatura extraction failed, falling back: %s", exc)

    return _beautifulsoup_text(html)


def extract_next_data(html: str) -> dict[str, Any] | None:
    """Return the page's embedded ``__NEXT_DATA__`` JSON, if present."""
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.find("script", id="__NEXT_DATA__")
    if not tag or not tag.string:
        return None
    try:
        data = json.loads(tag.string)
    except json.JSONDecodeError as exc:  # pragma: no cover - defensive
        logger.debug("could not parse __NEXT_DATA__: %s", exc)
        return None
    return data if isinstance(data, dict) else None


def _format_lock_in(lock_in: Any) -> str:
    if not isinstance(lock_in, dict):
        return ""
    parts: list[str] = []
    years = lock_in.get("years") or 0
    months = lock_in.get("months") or 0
    days = lock_in.get("days") or 0
    if years:
        parts.append(f"{years} year{'s' if years != 1 else ''}")
    if months:
        parts.append(f"{months} month{'s' if months != 1 else ''}")
    if days:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    return " ".join(parts) if parts else "Not applicable"


def _format_rupees(value: Any) -> str:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return str(value)
    if amount.is_integer():
        amount = int(amount)
    return f"INR {amount}"


def extract_structured_facts(html: str) -> str:
    """Build a readable "Key facts" block from the page's embedded JSON.

    Only scheme pages expose ``mfServerSideData``; other pages return an empty
    string and rely on visible text.
    """
    data = extract_next_data(html)
    if not data:
        return ""

    props = data.get("props", {}).get("pageProps", {})
    mf = props.get("mfServerSideData") if isinstance(props, dict) else None
    if not isinstance(mf, dict):
        return ""

    lines: list[str] = []
    if mf.get("scheme_name"):
        lines.append(f"Scheme: {mf['scheme_name']}")
    if mf.get("expense_ratio") not in (None, ""):
        lines.append(f"Expense ratio: {mf['expense_ratio']}%")
    if mf.get("exit_load"):
        lines.append(f"Exit load: {str(mf['exit_load']).strip()}")
    if mf.get("min_sip_investment") not in (None, ""):
        lines.append(f"Minimum SIP: {_format_rupees(mf['min_sip_investment'])}")
    if mf.get("min_investment_amount") not in (None, ""):
        lines.append(f"Minimum investment: {_format_rupees(mf['min_investment_amount'])}")
    lock_in = _format_lock_in(mf.get("lock_in"))
    if lock_in:
        lines.append(f"Lock-in: {lock_in}")
    if mf.get("nfo_risk"):
        lines.append(f"Riskometer: {mf['nfo_risk']}")
    benchmark = mf.get("benchmark_name") or mf.get("benchmark")
    if benchmark:
        lines.append(f"Benchmark: {benchmark}")

    if not lines:
        return ""
    return "Key facts\n" + "\n".join(lines)


def parse_document(html: str, url: str) -> tuple[str, str]:
    """Return ``(title, text)`` where text combines key facts + visible text."""
    title = _extract_title(html, fallback=url)
    visible = extract_text(html)
    facts = extract_structured_facts(html)
    text = f"{facts}\n\n{visible}".strip() if facts else visible
    return title, text


def extract_sections(html: str, *, title: str = "") -> list[Section]:
    """Split a page into heading-scoped sections (h1–h4).

    Text is attributed to the most recent heading. Navigation, footer, scripts
    and other chrome are removed first.
    """
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_NOISE_TAGS):
        tag.decompose()

    root = soup.find("main") or soup.find("article") or soup.body or soup

    sections: list[Section] = []
    heading = title or "Overview"
    level = 0
    parts: list[str] = []
    seen_parts: set[str] = set()

    def flush() -> None:
        nonlocal parts, seen_parts
        text = _clean_text("\n".join(parts))
        if text:
            sections.append(Section(heading=heading, level=level, text=text))
        parts = []
        seen_parts = set()

    for element in root.descendants:
        name = getattr(element, "name", None)
        if name in {"h1", "h2", "h3", "h4"}:
            new_heading = " ".join(element.get_text(" ", strip=True).split())
            if new_heading:
                flush()
                heading = new_heading
                level = int(name[1])
        elif name in _TEXT_CONTAINER_TAGS:
            # Only leaf text containers: skip wrappers that hold other blocks.
            if any(
                getattr(child, "name", None) in _STRUCTURAL_CHILD_TAGS
                for child in element.children
            ):
                continue
            text = " ".join(element.get_text(" ", strip=True).split())
            # Avoid duplicate text from nested containers.
            if text and text not in seen_parts:
                parts.append(text)
                seen_parts.add(text)

    flush()
    return sections


def _facts_body(facts: str) -> str:
    """Strip the leading ``Key facts`` label from a facts block."""
    if "\n" in facts:
        return facts.split("\n", 1)[1].strip()
    return ""


def load_corpus(
    pages: Iterable[dict[str, Any]] | None = None,
    *,
    session: requests.Session | None = None,
) -> tuple[list[Document], list[tuple[str, str]]]:
    """Load every approved page.

    Returns ``(documents, failures)`` where failures are ``(url, reason)``
    tuples. Never requests anything outside ``pages`` (defaults to CORPUS).
    """
    pages = list(pages if pages is not None else CORPUS)
    sess = session or requests.Session()

    documents: list[Document] = []
    failures: list[tuple[str, str]] = []

    for page in pages:
        url = str(page["url"])
        try:
            html = fetch_page(url, session=sess)
            title, text = parse_document(html, url)
            if not text.strip():
                raise ValueError("no extractable text")

            sections = extract_sections(html, title=title)
            facts = extract_structured_facts(html)
            if facts:
                body = _facts_body(facts)
                if body:
                    sections.insert(0, Section(heading="Key facts", level=1, text=body))

            documents.append(
                Document(
                    url=url,
                    title=title,
                    fetched_at=_utc_now_iso(),
                    text=text,
                    scheme=str(page.get("scheme", "")),
                    category=str(page.get("category", "")),
                    sections=sections,
                )
            )
            # Log status only; never dump full page text.
            logger.info("loaded ok: %s (%d chars)", url, len(text))
        except Exception as exc:
            failures.append((url, str(exc)))
            logger.error("loaded failed: %s: %s", url, exc)

    logger.info("loading summary: %d ok, %d failed", len(documents), len(failures))
    return documents, failures


def load_documents(
    pages: Iterable[dict[str, Any]] | None = None,
    *,
    session: requests.Session | None = None,
) -> list[Document]:
    """Load the approved corpus and return the successfully loaded documents."""
    documents, _ = load_corpus(pages, session=session)
    return documents


def _main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    documents, failures = load_corpus()

    print(f"Loaded {len(documents)}/{len(CORPUS)} documents")
    for document in documents:
        print(f"- {document.title} ({len(document.text)} chars) -> {document.url}")

    if failures:
        print("Failures:")
        for url, reason in failures:
            print(f"- {url}: {reason}")


if __name__ == "__main__":
    _main()
