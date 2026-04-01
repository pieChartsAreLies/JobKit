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
