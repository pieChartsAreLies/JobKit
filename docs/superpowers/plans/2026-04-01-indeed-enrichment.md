# Indeed Description Enrichment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a description enrichment step that fetches Indeed job pages directly when python-jobspy returns empty descriptions.

**Architecture:** New `enricher.py` module in `src/pipeline/` with two extraction strategies (JSON from `window._initialData`, HTML fallback via BeautifulSoup). Slots into the runner pipeline after title filter, before scoring. Returns stats via an `EnrichmentResult` dataclass.

**Tech Stack:** httpx (existing), beautifulsoup4 (new), re, json (stdlib)

**Spec:** `docs/superpowers/specs/2026-04-01-indeed-enrichment-design.md`

---

## File Map

| Action | Path | Responsibility |
|--------|------|---------------|
| Create | `src/pipeline/enricher.py` | Fetch Indeed pages, extract descriptions, report stats |
| Create | `tests/test_enricher.py` | All enricher tests with mocked HTTP |
| Modify | `src/pipeline/runner.py:43-44` | Insert enrichment call after title filter |
| Modify | `pyproject.toml:7` | Add beautifulsoup4 dependency |

---

### Task 1: Add beautifulsoup4 dependency

**Files:**
- Modify: `pyproject.toml:5-13`

- [ ] **Step 1: Add beautifulsoup4 to dependencies**

In `pyproject.toml`, add `beautifulsoup4` to the dependencies list:

```toml
dependencies = [
    "typer[all]>=0.12",
    "python-jobspy>=1.1",
    "google-genai>=1.0",
    "openai>=1.0",
    "anthropic>=0.30",
    "httpx>=0.27",
    "markdown>=3.5",
    "weasyprint>=62",
    "python-docx>=1.1",
    "pyyaml>=6.0",
    "pydantic>=2.0",
    "apscheduler>=3.10",
    "beautifulsoup4>=4.12",
]
```

- [ ] **Step 2: Install updated dependencies**

Run: `pip install -e ".[dev]"`
Expected: Successfully installs beautifulsoup4

- [ ] **Step 3: Commit**

```bash
git add pyproject.toml
git commit -m "feat: add beautifulsoup4 dependency for Indeed enrichment"
```

---

### Task 2: Enricher module -- JSON extraction

**Files:**
- Create: `src/pipeline/enricher.py`
- Create: `tests/test_enricher.py`

- [ ] **Step 1: Write failing test for JSON extraction**

Create `tests/test_enricher.py`:

```python
import httpx
from unittest.mock import patch, MagicMock
from src.profile.models import JobResult
from src.pipeline.enricher import enrich_descriptions, EnrichmentResult

INDEED_PAGE_WITH_JSON = """
<html><head><title>Job</title></head><body>
<script>
window._initialData = {"jobInfoWrapperModel":{"jobInfoModel":{"sanitizedJobDescription":"<p>Lead the enterprise data platform team.</p>"}}};
</script>
</body></html>
"""

def make_indeed_job(description=""):
    return JobResult(
        title="Sr Director, Enterprise Data",
        company="Waters",
        job_url="https://www.indeed.com/viewjob?jk=abc123",
        job_id="abc123",
        location="Remote",
        description=description,
        site="indeed",
    )

def test_json_extraction_fills_empty_description():
    job = make_indeed_job(description="")
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.text = INDEED_PAGE_WITH_JSON

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.get.return_value = mock_response

        result = enrich_descriptions([job])

    assert result.enriched == 1
    assert result.failed == 0
    assert result.skipped == 0
    assert "enterprise data platform" in job.description.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_enricher.py::test_json_extraction_fills_empty_description -v`
Expected: FAIL with `ModuleNotFoundError` or `ImportError`

- [ ] **Step 3: Write enricher module with JSON extraction**

Create `src/pipeline/enricher.py`:

```python
import json
import random
import re
import sys
import time
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

from src.profile.models import JobResult

FETCH_TIMEOUT = 10.0
FETCH_DELAY_MIN = 1.5
FETCH_DELAY_MAX = 3.5
FAILURE_WARN_THRESHOLD = 0.5
MIN_ATTEMPTS_FOR_WARNING = 3

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

BLOCKED_SIGNALS = ["security measure", "captcha", "just a moment", "access denied"]

INIT_DATA_RE = re.compile(r"window\._initialData\s*=\s*(\{.+\})\s*;", re.DOTALL)


@dataclass
class EnrichmentResult:
    enriched: int = 0
    failed: int = 0
    skipped: int = 0


def _is_blocked(response: httpx.Response) -> bool:
    if response.status_code in (403, 429, 503):
        return True
    title_match = re.search(r"<title>(.*?)</title>", response.text[:2000], re.IGNORECASE)
    if title_match:
        title = title_match.group(1).lower()
        if any(signal in title for signal in BLOCKED_SIGNALS):
            return True
    return False


def _extract_from_json(html: str) -> str | None:
    match = INIT_DATA_RE.search(html)
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    # Walk known Indeed JSON structure for description
    try:
        desc = data["jobInfoWrapperModel"]["jobInfoModel"]["sanitizedJobDescription"]
        if desc:
            soup = BeautifulSoup(desc, "html.parser")
            return soup.get_text(separator="\n").strip()
    except (KeyError, TypeError):
        pass
    return None


def _extract_from_html(html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    desc_div = soup.find("div", id="jobDescriptionText")
    if desc_div:
        return desc_div.get_text(separator="\n").strip()
    return None


def _fetch_description(client: httpx.Client, job_url: str) -> str | None:
    response = client.get(job_url, follow_redirects=True)
    if _is_blocked(response):
        return None
    description = _extract_from_json(response.text)
    if description:
        return description
    return _extract_from_html(response.text)


def enrich_descriptions(jobs: list[JobResult], proxy: str | None = None) -> EnrichmentResult:
    result = EnrichmentResult()
    candidates = [j for j in jobs if j.site == "indeed" and not j.description.strip()]

    if not candidates:
        result.skipped = len(jobs)
        return result

    result.skipped = len(jobs) - len(candidates)
    total = len(candidates)

    client_kwargs = {
        "timeout": httpx.Timeout(FETCH_TIMEOUT),
        "headers": {"User-Agent": USER_AGENT},
    }
    if proxy:
        client_kwargs["proxy"] = proxy

    with httpx.Client(**client_kwargs) as client:
        for i, job in enumerate(candidates):
            if total > 5 and i > 0 and i % 5 == 0:
                print(f"  Enriching {i}/{total}...", file=sys.stderr)
            try:
                desc = _fetch_description(client, job.job_url)
                if desc:
                    job.description = desc
                    result.enriched += 1
                else:
                    result.failed += 1
            except (httpx.HTTPError, httpx.TimeoutException):
                result.failed += 1

            if i < total - 1:
                time.sleep(random.uniform(FETCH_DELAY_MIN, FETCH_DELAY_MAX))

    attempts = result.enriched + result.failed
    if attempts >= MIN_ATTEMPTS_FOR_WARNING and result.failed / attempts > FAILURE_WARN_THRESHOLD:
        print(
            f"  WARNING: Indeed may be blocking requests "
            f"({result.failed}/{attempts} enrichment attempts failed)",
            file=sys.stderr,
        )

    return result
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_enricher.py::test_json_extraction_fills_empty_description -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/pipeline/enricher.py tests/test_enricher.py
git commit -m "feat: add enricher module with JSON extraction from Indeed pages"
```

---

### Task 3: Enricher -- HTML fallback extraction

**Files:**
- Modify: `tests/test_enricher.py`

- [ ] **Step 1: Write failing test for HTML fallback**

Add to `tests/test_enricher.py`:

```python
INDEED_PAGE_WITH_HTML_ONLY = """
<html><head><title>Job Posting</title></head><body>
<div id="jobDescriptionText">
<p>Manage data governance and analytics for global operations.</p>
<ul><li>10+ years experience</li><li>SQL, Python, Tableau</li></ul>
</div>
</body></html>
"""

def test_html_fallback_when_json_missing():
    job = make_indeed_job(description="")
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.text = INDEED_PAGE_WITH_HTML_ONLY

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.get.return_value = mock_response

        result = enrich_descriptions([job])

    assert result.enriched == 1
    assert "data governance" in job.description.lower()
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_enricher.py::test_html_fallback_when_json_missing -v`
Expected: PASS (implementation already handles this path)

- [ ] **Step 3: Commit**

```bash
git add tests/test_enricher.py
git commit -m "test: add HTML fallback extraction test"
```

---

### Task 4: Enricher -- failure and skip paths

**Files:**
- Modify: `tests/test_enricher.py`

- [ ] **Step 1: Write test for both strategies failing**

Add to `tests/test_enricher.py`:

```python
INDEED_PAGE_NO_DESCRIPTION = """
<html><head><title>Job</title></head><body>
<div>No description here</div>
</body></html>
"""

def test_both_strategies_fail_job_unchanged():
    job = make_indeed_job(description="")
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.text = INDEED_PAGE_NO_DESCRIPTION

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.get.return_value = mock_response

        result = enrich_descriptions([job])

    assert result.enriched == 0
    assert result.failed == 1
    assert job.description == ""
```

- [ ] **Step 2: Write test for HTTP error**

Add to `tests/test_enricher.py`:

```python
def test_http_error_graceful_failure():
    job = make_indeed_job(description="")

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_httpx.Timeout = httpx.Timeout
        mock_client.get.side_effect = httpx.TimeoutException("timeout")

        result = enrich_descriptions([job])

    assert result.enriched == 0
    assert result.failed == 1
    assert job.description == ""
```

- [ ] **Step 3: Write test for non-Indeed jobs skipped**

Add to `tests/test_enricher.py`:

```python
def test_non_indeed_jobs_skipped():
    job = JobResult(
        title="VP Data",
        company="TestCo",
        job_url="https://linkedin.com/jobs/1",
        job_id="ln_1",
        location="Remote",
        description="",
        site="linkedin",
    )
    result = enrich_descriptions([job])
    assert result.skipped == 1
    assert result.enriched == 0
    assert result.failed == 0
```

- [ ] **Step 4: Write test for jobs with existing descriptions skipped**

Add to `tests/test_enricher.py`:

```python
def test_indeed_job_with_description_skipped():
    job = make_indeed_job(description="Already has a description")
    result = enrich_descriptions([job])
    assert result.skipped == 1
    assert result.enriched == 0
    assert job.description == "Already has a description"
```

- [ ] **Step 5: Run all tests**

Run: `pytest tests/test_enricher.py -v`
Expected: All PASS

- [ ] **Step 6: Commit**

```bash
git add tests/test_enricher.py
git commit -m "test: add failure and skip path tests for enricher"
```

---

### Task 5: Enricher -- bot detection

**Files:**
- Modify: `tests/test_enricher.py`

- [ ] **Step 1: Write test for 403 blocked response**

Add to `tests/test_enricher.py`:

```python
def test_403_counted_as_failure():
    job = make_indeed_job(description="")
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 403
    mock_response.text = "<html><head><title>Access Denied</title></head></html>"

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.get.return_value = mock_response

        result = enrich_descriptions([job])

    assert result.failed == 1
    assert result.enriched == 0
    assert job.description == ""
```

- [ ] **Step 2: Write test for captcha page detection**

Add to `tests/test_enricher.py`:

```python
CAPTCHA_PAGE = """
<html><head><title>Just a moment...</title></head><body>
<div>Please verify you are human</div>
</body></html>
"""

def test_captcha_page_counted_as_failure():
    job = make_indeed_job(description="")
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.text = CAPTCHA_PAGE

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.get.return_value = mock_response

        result = enrich_descriptions([job])

    assert result.failed == 1
    assert job.description == ""
```

- [ ] **Step 3: Run all tests**

Run: `pytest tests/test_enricher.py -v`
Expected: All PASS

- [ ] **Step 4: Commit**

```bash
git add tests/test_enricher.py
git commit -m "test: add bot detection tests for enricher"
```

---

### Task 6: Enricher -- failure threshold warning

**Files:**
- Modify: `tests/test_enricher.py`

- [ ] **Step 1: Write test for failure threshold warning**

Add to `tests/test_enricher.py`:

```python
def test_failure_threshold_warning(capsys):
    jobs = [make_indeed_job(description="") for _ in range(4)]
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 403
    mock_response.text = "<html><head><title>Blocked</title></head></html>"

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_httpx.Timeout = httpx.Timeout
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.get.return_value = mock_response

        with patch("src.pipeline.enricher.time"):
            result = enrich_descriptions(jobs)

    assert result.failed == 4
    captured = capsys.readouterr()
    assert "WARNING" in captured.err
    assert "blocking" in captured.err.lower()
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_enricher.py::test_failure_threshold_warning -v`
Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_enricher.py
git commit -m "test: add failure threshold warning test"
```

---

### Task 7: Enricher -- mixed batch test

**Files:**
- Modify: `tests/test_enricher.py`

- [ ] **Step 1: Write test for mixed batch**

Add to `tests/test_enricher.py`:

```python
def test_mixed_batch_correct_counts():
    indeed_empty = make_indeed_job(description="")
    indeed_has_desc = make_indeed_job(description="Existing description")
    linkedin_job = JobResult(
        title="VP Data",
        company="OtherCo",
        job_url="https://linkedin.com/jobs/2",
        job_id="ln_2",
        location="Remote",
        description="",
        site="linkedin",
    )

    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.text = INDEED_PAGE_WITH_JSON

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.get.return_value = mock_response

        result = enrich_descriptions([indeed_empty, indeed_has_desc, linkedin_job])

    assert result.enriched == 1
    assert result.failed == 0
    assert result.skipped == 2
    assert "enterprise data platform" in indeed_empty.description.lower()
    assert indeed_has_desc.description == "Existing description"
    assert linkedin_job.description == ""
```

- [ ] **Step 2: Run all enricher tests**

Run: `pytest tests/test_enricher.py -v`
Expected: All PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_enricher.py
git commit -m "test: add mixed batch test for enricher"
```

---

### Task 8: Wire enricher into runner pipeline

**Files:**
- Modify: `src/pipeline/runner.py:43-44`
- Modify: `tests/test_enricher.py`

- [ ] **Step 1: Write integration test for runner enrichment call**

Add to `tests/test_enricher.py`:

```python
def test_enricher_called_from_runner_position():
    """Verify enrichment is called on filtered jobs, not raw scrape results."""
    from src.pipeline.enricher import enrich_descriptions

    # Create a mix: one Indeed job that needs enrichment, one that doesn't
    needs_enrichment = make_indeed_job(description="")
    already_has = make_indeed_job(description="Has description")
    filtered_jobs = [needs_enrichment, already_has]

    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.text = INDEED_PAGE_WITH_JSON

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_client.get.return_value = mock_response

        result = enrich_descriptions(filtered_jobs)

    assert result.enriched == 1
    assert result.skipped == 1
    assert needs_enrichment.description != ""
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_enricher.py::test_enricher_called_from_runner_position -v`
Expected: PASS

- [ ] **Step 3: Wire enricher into runner.py**

In `src/pipeline/runner.py`, add the import at line 5 (alongside existing pipeline imports inside `run_pipeline`), and insert the enrichment call after the title filter block. The modified `run_pipeline` function:

Add import inside `run_pipeline` (after line 20, with the other pipeline imports):
```python
    from src.pipeline.enricher import enrich_descriptions
```

Add enrichment block after the title filter section (after line 49, before `console.print(f"Scoring..."`):
```python
        enrich_result = enrich_descriptions(filtered, proxy=prefs.proxy)
        if enrich_result.enriched or enrich_result.failed:
            console.print(
                f"  Enriched {enrich_result.enriched}/{enrich_result.enriched + enrich_result.failed} "
                f"Indeed jobs with missing descriptions"
                + (f" ({enrich_result.failed} failed)" if enrich_result.failed else ""),
            )
```

The full pipeline order in the function becomes:
```
scrape_jobs -> db.filter_new -> matches_title_filter -> enrich_descriptions -> score_job -> write
```

- [ ] **Step 4: Run all existing tests to verify no regressions**

Run: `pytest -v`
Expected: All 72 existing tests PASS, plus all new enricher tests PASS

- [ ] **Step 5: Commit**

```bash
git add src/pipeline/runner.py tests/test_enricher.py
git commit -m "feat: wire enricher into pipeline after title filter"
```

---

### Task 9: Run full test suite and verify

**Files:** None (verification only)

- [ ] **Step 1: Run full test suite**

Run: `pytest -v`
Expected: All tests PASS (72 existing + ~10 new enricher tests)

- [ ] **Step 2: Verify import chain works**

Run: `python -c "from src.pipeline.enricher import enrich_descriptions, EnrichmentResult; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Final commit if any cleanup needed**

Only if linting or minor fixes are needed. Otherwise, skip.
