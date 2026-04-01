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

INDEED_PAGE_WITH_HTML_ONLY = """
<html><head><title>Job Posting</title></head><body>
<div id="jobDescriptionText">
<p>Manage data governance and analytics for global operations.</p>
<ul><li>10+ years experience</li><li>SQL, Python, Tableau</li></ul>
</div>
</body></html>
"""

INDEED_PAGE_NO_DESCRIPTION = """
<html><head><title>Job</title></head><body>
<div>No description here</div>
</body></html>
"""

CAPTCHA_PAGE = """
<html><head><title>Just a moment...</title></head><body>
<div>Please verify you are human</div>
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


def _mock_httpx_client(mock_httpx, mock_response):
    """Helper to set up httpx.Client mock."""
    mock_client = MagicMock()
    mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
    mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
    mock_httpx.Timeout = httpx.Timeout
    mock_httpx.HTTPError = httpx.HTTPError
    mock_httpx.TimeoutException = httpx.TimeoutException
    mock_client.get.return_value = mock_response
    return mock_client


def _make_response(status_code=200, text=""):
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = status_code
    mock_response.text = text
    return mock_response


# Task 2: JSON extraction
def test_json_extraction_fills_empty_description():
    job = make_indeed_job(description="")
    mock_response = _make_response(200, INDEED_PAGE_WITH_JSON)

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        _mock_httpx_client(mock_httpx, mock_response)
        result = enrich_descriptions([job])

    assert result.enriched == 1
    assert result.failed == 0
    assert result.skipped == 0
    assert "enterprise data platform" in job.description.lower()


# Task 3: HTML fallback
def test_html_fallback_when_json_missing():
    job = make_indeed_job(description="")
    mock_response = _make_response(200, INDEED_PAGE_WITH_HTML_ONLY)

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        _mock_httpx_client(mock_httpx, mock_response)
        result = enrich_descriptions([job])

    assert result.enriched == 1
    assert "data governance" in job.description.lower()


# Task 4: Failure paths
def test_both_strategies_fail_job_unchanged():
    job = make_indeed_job(description="")
    mock_response = _make_response(200, INDEED_PAGE_NO_DESCRIPTION)

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        _mock_httpx_client(mock_httpx, mock_response)
        result = enrich_descriptions([job])

    assert result.enriched == 0
    assert result.failed == 1
    assert job.description == ""


def test_http_error_graceful_failure():
    job = make_indeed_job(description="")

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        mock_client = MagicMock()
        mock_httpx.Client.return_value.__enter__ = MagicMock(return_value=mock_client)
        mock_httpx.Client.return_value.__exit__ = MagicMock(return_value=False)
        mock_httpx.Timeout = httpx.Timeout
        mock_httpx.HTTPError = httpx.HTTPError
        mock_httpx.TimeoutException = httpx.TimeoutException
        mock_client.get.side_effect = httpx.TimeoutException("timeout")

        result = enrich_descriptions([job])

    assert result.enriched == 0
    assert result.failed == 1
    assert job.description == ""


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


def test_indeed_job_with_description_skipped():
    job = make_indeed_job(description="Already has a description")
    result = enrich_descriptions([job])
    assert result.skipped == 1
    assert result.enriched == 0
    assert job.description == "Already has a description"


# Task 5: Bot detection
def test_403_counted_as_failure():
    job = make_indeed_job(description="")
    mock_response = _make_response(403, "<html><head><title>Access Denied</title></head></html>")

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        _mock_httpx_client(mock_httpx, mock_response)
        result = enrich_descriptions([job])

    assert result.failed == 1
    assert result.enriched == 0
    assert job.description == ""


def test_captcha_page_counted_as_failure():
    job = make_indeed_job(description="")
    mock_response = _make_response(200, CAPTCHA_PAGE)

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        _mock_httpx_client(mock_httpx, mock_response)
        result = enrich_descriptions([job])

    assert result.failed == 1
    assert job.description == ""


# Task 6: Failure threshold warning
def test_failure_threshold_warning(capsys):
    jobs = [make_indeed_job(description="") for _ in range(4)]
    mock_response = _make_response(403, "<html><head><title>Blocked</title></head></html>")

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        _mock_httpx_client(mock_httpx, mock_response)
        with patch("src.pipeline.enricher.time"):
            result = enrich_descriptions(jobs)

    assert result.failed == 4
    captured = capsys.readouterr()
    assert "WARNING" in captured.err
    assert "blocking" in captured.err.lower()


# Task 7: Mixed batch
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

    mock_response = _make_response(200, INDEED_PAGE_WITH_JSON)

    with patch("src.pipeline.enricher.httpx") as mock_httpx:
        _mock_httpx_client(mock_httpx, mock_response)
        result = enrich_descriptions([indeed_empty, indeed_has_desc, linkedin_job])

    assert result.enriched == 1
    assert result.failed == 0
    assert result.skipped == 2
    assert "enterprise data platform" in indeed_empty.description.lower()
    assert indeed_has_desc.description == "Existing description"
    assert linkedin_job.description == ""
