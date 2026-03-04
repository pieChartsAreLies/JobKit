# jobkit Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a turnkey, Docker-packaged job search automation tool with CLI wizard onboarding, multi-board scraping, AI scoring, on-demand resume/cover letter generation with PDF output, and optional Obsidian integration.

**Architecture:** Single Docker container running a Python CLI app (Typer). SQLite (WAL mode) for state. LLM abstraction layer supporting Gemini (default), Ollama, OpenAI, Anthropic. JobSpy for scraping. WeasyPrint for PDF. Internal scheduling via APScheduler in a persistent background container.

**Tech Stack:** Python 3.11+, Typer, JobSpy, google-genai, openai, anthropic, httpx (Ollama), WeasyPrint, APScheduler, SQLite3, pytest, Docker

**Design Doc:** `docs/plans/2026-03-04-jobkit-design.md`

**Post-Review Revisions (Gemini adversarial review):**
- Docker-first development: Dockerfile is Task 1, all dev/testing inside container
- Persistent container with internal APScheduler replaces host-side launchd/cron
- SQLite uses WAL mode and timeout=15 for concurrent access safety
- Cover letters generate to markdown first; user reviews before PDF render
- All LLM tests use mocks (no real API calls in CI)

---

## Phase 1: Project Foundation

### Task 1: Project Scaffold, Dependencies, and Dockerfile

**Files:**
- Create: `pyproject.toml`
- Create: `Dockerfile`
- Create: `docker-compose.yml`
- Create: `src/__init__.py`
- Create: `src/config.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Create: `.gitignore`

**Step 1: Create pyproject.toml**

```toml
[project]
name = "jobkit"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "typer[all]>=0.12",
    "python-jobspy>=1.1",
    "google-genai>=1.0",
    "openai>=1.0",
    "anthropic>=0.30",
    "httpx>=0.27",
    "weasyprint>=62",
    "pyyaml>=6.0",
    "pydantic>=2.0",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23"]

[project.scripts]
jobkit = "src.cli.commands:app"
```

**Step 2: Create src/config.py**

```python
from pathlib import Path
import json

DEFAULT_DATA_DIR = Path("/data") if Path("/data").exists() else Path.home() / "jobkit-data"

class Config:
    def __init__(self, data_dir: Path | None = None):
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.profile_dir = self.data_dir / "profile"
        self.db_dir = self.data_dir / "db"
        self.output_dir = self.data_dir / "output"
        self.companies_dir = self.output_dir / "companies"
        self.resumes_dir = self.output_dir / "resumes"
        self.cover_letters_dir = self.output_dir / "cover_letters"

    def ensure_dirs(self):
        for d in [self.profile_dir, self.db_dir, self.companies_dir,
                  self.resumes_dir, self.cover_letters_dir]:
            d.mkdir(parents=True, exist_ok=True)

    @property
    def config_path(self) -> Path:
        return self.profile_dir / "config.json"

    def load_config(self) -> dict:
        if self.config_path.exists():
            return json.loads(self.config_path.read_text())
        return {}

    def save_config(self, data: dict):
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(data, indent=2))

    @property
    def is_setup_complete(self) -> bool:
        return (self.profile_dir / "cv.md").exists() and self.config_path.exists()
```

**Step 3: Create .gitignore**

```
__pycache__/
*.pyc
.venv/
*.egg-info/
dist/
data/
.env
```

**Step 4: Create empty __init__.py files and conftest.py**

```python
# tests/conftest.py
import pytest
from pathlib import Path
import tempfile
from src.config import Config

@pytest.fixture
def tmp_data_dir(tmp_path):
    return tmp_path / "jobkit-data"

@pytest.fixture
def config(tmp_data_dir):
    cfg = Config(data_dir=tmp_data_dir)
    cfg.ensure_dirs()
    return cfg
```

**Step 5: Run tests to verify scaffold**

Run: `cd /Users/llama/Development/jobkit && python -m pytest tests/ -v`
Expected: 0 tests collected, no import errors

**Step 6: Commit**

```bash
git add -A
git commit -m "feat: project scaffold with config and test fixtures"
```

---

### Task 2: Data Models (Pydantic)

**Files:**
- Create: `src/profile/__init__.py`
- Create: `src/profile/models.py`
- Create: `tests/test_models.py`

**Step 1: Write the failing tests**

```python
# tests/test_models.py
from src.profile.models import Preferences, Archetype, Rubric, ScoredJob, JobResult

def test_preferences_defaults():
    p = Preferences(target_titles=["Director of Data"])
    assert p.location_preference == "any"
    assert p.min_salary is None

def test_archetype_has_required_fields():
    a = Archetype(
        name="Data Strategy Leader",
        description="Leads broad data org",
        score_range=(7, 10),
        fit_assessment="Best fit",
    )
    assert a.score_range == (7, 10)

def test_rubric_serialization(tmp_path):
    r = Rubric(
        archetypes=[Archetype(
            name="Test", description="Test arch",
            score_range=(5, 8), fit_assessment="Good",
        )],
        penalties=[{"name": "Bad industry", "points": -1, "condition": "Manufacturing"}],
        boosts=[{"name": "Remote", "points": 1, "condition": "Remote listed"}],
        keywords=["data", "analytics"],
    )
    path = tmp_path / "rubric.json"
    path.write_text(r.model_dump_json(indent=2))
    loaded = Rubric.model_validate_json(path.read_text())
    assert loaded.archetypes[0].name == "Test"

def test_scored_job():
    sj = ScoredJob(
        score=8, archetype="Data Strategy Leader",
        recommendation="APPLY",
        summary="Strong match because...",
        salary_range="$200-250k", reports_to="CTO",
        team_size="15", tech_stack="Snowflake, dbt",
    )
    assert sj.score == 8

def test_job_result():
    jr = JobResult(
        title="Director of Data", company="Acme Corp",
        job_url="https://example.com/job/123", job_id="123",
        location="Remote", description="Lead data team...",
        site="linkedin",
    )
    assert jr.canonical_id == "123"

def test_job_result_canonical_id_fallback():
    jr = JobResult(
        title="Test", company="Test",
        job_url="https://example.com/job/123?trk=abc&ref=def",
        job_id=None, location="Remote", description="...", site="indeed",
    )
    # Should strip tracking params
    assert "trk" not in jr.canonical_id
    assert "ref" not in jr.canonical_id
```

**Step 2: Run tests to verify they fail**

Run: `cd /Users/llama/Development/jobkit && python -m pytest tests/test_models.py -v`
Expected: FAIL (ImportError)

**Step 3: Implement models**

```python
# src/profile/models.py
from pydantic import BaseModel, computed_field
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

TRACKING_PARAMS = {"trk", "ref", "refId", "trackingId", "utm_source", "utm_medium",
                   "utm_campaign", "utm_content", "utm_term", "fbclid", "gclid",
                   "currentJobId", "eBP", "position", "pageNum"}

class Preferences(BaseModel):
    target_titles: list[str]
    min_salary: int | None = None
    location_preference: str = "any"  # remote, hybrid, onsite, any
    geographic_preferences: list[str] = []
    industries_include: list[str] = []
    industries_exclude: list[str] = []
    deal_breakers: list[str] = []
    sites: list[str] = ["indeed", "linkedin", "glassdoor", "zip_recruiter"]
    hours_old: int = 24
    proxy: str | None = None

class Archetype(BaseModel):
    name: str
    description: str
    score_range: tuple[int, int]
    fit_assessment: str

class Rubric(BaseModel):
    archetypes: list[Archetype]
    penalties: list[dict]
    boosts: list[dict]
    keywords: list[str]
    title_include_pattern: str | None = None
    title_exclude_terms: list[str] = []

class ScoredJob(BaseModel):
    score: int
    archetype: str
    recommendation: str  # APPLY, CONSIDER, SKIP
    summary: str
    salary_range: str = ""
    reports_to: str = ""
    team_size: str = ""
    tech_stack: str = ""

class JobResult(BaseModel):
    title: str
    company: str
    job_url: str
    job_id: str | None = None
    location: str = ""
    description: str = ""
    site: str = ""

    @computed_field
    @property
    def canonical_id(self) -> str:
        if self.job_id:
            return self.job_id
        parsed = urlparse(self.job_url)
        params = parse_qs(parsed.query)
        cleaned = {k: v for k, v in params.items() if k not in TRACKING_PARAMS}
        clean_url = urlunparse(parsed._replace(query=urlencode(cleaned, doseq=True)))
        return clean_url
```

**Step 4: Run tests to verify they pass**

Run: `cd /Users/llama/Development/jobkit && python -m pytest tests/test_models.py -v`
Expected: All 6 PASS

**Step 5: Commit**

```bash
git add src/profile/ tests/test_models.py
git commit -m "feat: add Pydantic data models for profile, rubric, and jobs"
```

---

### Task 3: SQLite Database Layer

**Files:**
- Create: `src/pipeline/__init__.py`
- Create: `src/pipeline/dedup.py`
- Create: `tests/test_dedup.py`

**Step 1: Write the failing tests**

```python
# tests/test_dedup.py
from src.pipeline.dedup import JobDB
from src.profile.models import JobResult, ScoredJob

def test_init_creates_tables(config):
    db = JobDB(config.db_dir / "jobkit.db")
    # Should not raise
    db.close()

def test_is_seen_returns_false_for_new(config):
    db = JobDB(config.db_dir / "jobkit.db")
    assert db.is_seen("https://example.com/job/1") is False
    db.close()

def test_mark_seen_and_check(config):
    db = JobDB(config.db_dir / "jobkit.db")
    job = JobResult(title="Dir Data", company="Acme", job_url="https://example.com/1",
                    job_id="1", location="Remote", description="...", site="linkedin")
    scored = ScoredJob(score=7, archetype="Strategy", recommendation="APPLY", summary="Good")
    db.insert_job(job, scored)
    assert db.is_seen("1") is True
    db.close()

def test_bulk_filter_new(config):
    db = JobDB(config.db_dir / "jobkit.db")
    job1 = JobResult(title="A", company="A", job_url="https://a.com/1",
                     job_id="a1", location="", description="", site="indeed")
    db.insert_job(job1, ScoredJob(score=5, archetype="X", recommendation="SKIP", summary=""))

    candidates = [
        JobResult(title="A", company="A", job_url="https://a.com/1",
                  job_id="a1", location="", description="", site="indeed"),
        JobResult(title="B", company="B", job_url="https://b.com/2",
                  job_id="b2", location="", description="", site="indeed"),
    ]
    new_jobs = db.filter_new(candidates)
    assert len(new_jobs) == 1
    assert new_jobs[0].job_id == "b2"
    db.close()

def test_run_history(config):
    db = JobDB(config.db_dir / "jobkit.db")
    db.log_run(jobs_found=10, jobs_new=5, jobs_scored=5)
    last = db.last_run()
    assert last["jobs_found"] == 10
    db.close()

def test_score_distribution(config):
    db = JobDB(config.db_dir / "jobkit.db")
    for i, score in enumerate([3, 5, 7, 7, 8, 9]):
        job = JobResult(title=f"Job{i}", company="Co", job_url=f"https://x.com/{i}",
                        job_id=str(i), location="", description="", site="linkedin")
        db.insert_job(job, ScoredJob(score=score, archetype="X",
                      recommendation="APPLY" if score >= 7 else "SKIP", summary=""))
    dist = db.score_distribution()
    assert dist[7] == 2
    assert dist[8] == 1
    db.close()
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_dedup.py -v`
Expected: FAIL (ImportError)

**Step 3: Implement database layer**

```python
# src/pipeline/dedup.py
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from src.profile.models import JobResult, ScoredJob

class JobDB:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), timeout=15)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._init_tables()

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS seen_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canonical_id TEXT UNIQUE NOT NULL,
                job_url TEXT NOT NULL,
                job_id TEXT,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                score INTEGER,
                archetype TEXT,
                recommendation TEXT,
                summary TEXT,
                source TEXT,
                status TEXT DEFAULT 'new',
                salary_range TEXT,
                reports_to TEXT,
                team_size TEXT,
                tech_stack TEXT,
                output_path TEXT,
                date_seen TEXT NOT NULL,
                date_scored TEXT
            );
            CREATE TABLE IF NOT EXISTS run_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_date TEXT NOT NULL,
                jobs_found INTEGER,
                jobs_new INTEGER,
                jobs_scored INTEGER
            );
            CREATE TABLE IF NOT EXISTS llm_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                payload TEXT NOT NULL,
                task_type TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at TEXT NOT NULL,
                completed_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_canonical_id ON seen_jobs(canonical_id);
            CREATE INDEX IF NOT EXISTS idx_score ON seen_jobs(score);
        """)
        self.conn.commit()

    def is_seen(self, canonical_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM seen_jobs WHERE canonical_id = ?", (canonical_id,)
        ).fetchone()
        return row is not None

    def filter_new(self, jobs: list[JobResult]) -> list[JobResult]:
        if not jobs:
            return []
        ids = [j.canonical_id for j in jobs]
        placeholders = ",".join("?" * len(ids))
        rows = self.conn.execute(
            f"SELECT canonical_id FROM seen_jobs WHERE canonical_id IN ({placeholders})", ids
        ).fetchall()
        existing = {r["canonical_id"] for r in rows}
        return [j for j in jobs if j.canonical_id not in existing]

    def insert_job(self, job: JobResult, scored: ScoredJob, output_path: str | None = None):
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute("""
            INSERT OR IGNORE INTO seen_jobs
                (canonical_id, job_url, job_id, title, company, score, archetype,
                 recommendation, summary, source, status, salary_range, reports_to,
                 team_size, tech_stack, output_path, date_seen, date_scored)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (job.canonical_id, job.job_url, job.job_id, job.title, job.company,
              scored.score, scored.archetype, scored.recommendation, scored.summary,
              job.site, "active" if scored.score >= 7 else "skipped",
              scored.salary_range, scored.reports_to, scored.team_size,
              scored.tech_stack, output_path, now, now))
        self.conn.commit()

    def log_run(self, jobs_found: int, jobs_new: int, jobs_scored: int):
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            "INSERT INTO run_history (run_date, jobs_found, jobs_new, jobs_scored) VALUES (?, ?, ?, ?)",
            (now, jobs_found, jobs_new, jobs_scored))
        self.conn.commit()

    def last_run(self) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM run_history ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def score_distribution(self) -> dict[int, int]:
        rows = self.conn.execute(
            "SELECT score, COUNT(*) as cnt FROM seen_jobs WHERE score IS NOT NULL GROUP BY score"
        ).fetchall()
        return {r["score"]: r["cnt"] for r in rows}

    def close(self):
        self.conn.close()
```

**Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_dedup.py -v`
Expected: All 6 PASS

**Step 5: Commit**

```bash
git add src/pipeline/ tests/test_dedup.py
git commit -m "feat: SQLite database layer for job dedup and run history"
```

---

## Phase 2: LLM Abstraction Layer

### Task 4: LLM Base Interface and Gemini Provider

**Files:**
- Create: `src/llm/__init__.py`
- Create: `src/llm/base.py`
- Create: `src/llm/gemini.py`
- Create: `tests/test_llm.py`

**Step 1: Write the failing tests**

```python
# tests/test_llm.py
import json
import pytest
from src.llm.base import LLMProvider, get_provider
from src.llm.gemini import GeminiProvider

def test_base_interface_methods():
    """LLMProvider defines the required interface."""
    assert hasattr(LLMProvider, "complete")
    assert hasattr(LLMProvider, "validate_connection")

def test_get_provider_gemini():
    provider = get_provider("gemini", api_key="fake-key")
    assert isinstance(provider, GeminiProvider)

def test_get_provider_unknown():
    with pytest.raises(ValueError, match="Unknown provider"):
        get_provider("unknown_provider", api_key="x")

def test_gemini_parse_json_from_fenced():
    """Gemini often wraps JSON in code fences."""
    raw = '```json\n{"score": 8, "archetype": "Leader"}\n```'
    result = GeminiProvider._parse_json_response(raw)
    assert result["score"] == 8

def test_gemini_parse_json_plain():
    raw = '{"score": 5, "archetype": "Test"}'
    result = GeminiProvider._parse_json_response(raw)
    assert result["score"] == 5

def test_gemini_parse_json_with_surrounding_text():
    raw = 'Here is the result:\n{"score": 7, "archetype": "Builder"}\nDone.'
    result = GeminiProvider._parse_json_response(raw)
    assert result["score"] == 7

def test_gemini_parse_json_failure():
    raw = "This is not JSON at all"
    result = GeminiProvider._parse_json_response(raw)
    assert result == {}
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_llm.py -v`
Expected: FAIL (ImportError)

**Step 3: Implement base interface**

```python
# src/llm/base.py
from abc import ABC, abstractmethod

class LLMProvider(ABC):
    @abstractmethod
    def complete(self, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str:
        """Send a prompt and return the raw text response."""
        ...

    @abstractmethod
    def validate_connection(self) -> bool:
        """Test that the provider is reachable and the key/config is valid."""
        ...

    @staticmethod
    def _parse_json_response(raw: str) -> dict:
        """Extract JSON from a response that may contain code fences or extra text."""
        import re, json
        cleaned = re.sub(r"```json\s*", "", raw)
        cleaned = re.sub(r"```\s*", "", cleaned)
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if not match:
            return {}
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}


def get_provider(name: str, **kwargs) -> LLMProvider:
    if name == "gemini":
        from src.llm.gemini import GeminiProvider
        return GeminiProvider(**kwargs)
    elif name == "ollama":
        from src.llm.ollama import OllamaProvider
        return OllamaProvider(**kwargs)
    elif name == "openai":
        from src.llm.openai_provider import OpenAIProvider
        return OpenAIProvider(**kwargs)
    elif name == "anthropic":
        from src.llm.anthropic_provider import AnthropicProvider
        return AnthropicProvider(**kwargs)
    raise ValueError(f"Unknown provider: {name}")
```

**Step 4: Implement Gemini provider**

```python
# src/llm/gemini.py
from src.llm.base import LLMProvider

class GeminiProvider(LLMProvider):
    def __init__(self, api_key: str, scoring_model: str = "gemini-2.0-flash",
                 resume_model: str = "gemini-2.5-flash", **kwargs):
        self.api_key = api_key
        self.scoring_model = scoring_model
        self.resume_model = resume_model
        self._client = None

    def _get_client(self):
        if self._client is None:
            from google import genai
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def complete(self, system_prompt: str, user_prompt: str,
                 temperature: float = 0.3, model: str | None = None) -> str:
        client = self._get_client()
        use_model = model or self.scoring_model
        response = client.models.generate_content(
            model=use_model,
            contents=f"{system_prompt}\n\n{user_prompt}",
            config={"temperature": temperature},
        )
        return response.text

    def validate_connection(self) -> bool:
        try:
            client = self._get_client()
            response = client.models.generate_content(
                model=self.scoring_model,
                contents="Respond with exactly: OK",
                config={"temperature": 0, "max_output_tokens": 10},
            )
            return "OK" in response.text
        except Exception:
            return False

    @staticmethod
    def _parse_json_response(raw: str) -> dict:
        return LLMProvider._parse_json_response(raw)
```

**Step 5: Run tests**

Run: `python -m pytest tests/test_llm.py -v`
Expected: All 7 PASS

**Step 6: Commit**

```bash
git add src/llm/ tests/test_llm.py
git commit -m "feat: LLM abstraction layer with Gemini provider"
```

---

### Task 5: Rate-Limited Request Queue

**Files:**
- Create: `src/pipeline/queue.py`
- Create: `tests/test_queue.py`

**Step 1: Write the failing tests**

```python
# tests/test_queue.py
import time
from unittest.mock import MagicMock
from src.pipeline.queue import RateLimitedQueue

def test_queue_respects_rate_limit():
    """Queue should space requests to stay under RPM limit."""
    call_times = []
    def mock_fn(x):
        call_times.append(time.monotonic())
        return f"result-{x}"

    q = RateLimitedQueue(requests_per_minute=120)  # 2 per second
    results = q.process_batch([1, 2, 3], mock_fn)
    assert len(results) == 3
    assert results == ["result-1", "result-2", "result-3"]
    if len(call_times) >= 2:
        gap = call_times[1] - call_times[0]
        assert gap >= 0.4  # At least 0.5s apart (with tolerance)

def test_queue_handles_errors():
    """Queue should capture errors per item, not fail the batch."""
    def flaky_fn(x):
        if x == 2:
            raise ValueError("Boom")
        return f"ok-{x}"

    q = RateLimitedQueue(requests_per_minute=600)
    results = q.process_batch([1, 2, 3], flaky_fn)
    assert results[0] == "ok-1"
    assert results[1] is None  # Failed item
    assert results[2] == "ok-3"

def test_queue_empty_batch():
    q = RateLimitedQueue(requests_per_minute=60)
    results = q.process_batch([], lambda x: x)
    assert results == []
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_queue.py -v`
Expected: FAIL (ImportError)

**Step 3: Implement queue**

```python
# src/pipeline/queue.py
import time
import sys
from typing import TypeVar, Callable

T = TypeVar("T")
R = TypeVar("R")

class RateLimitedQueue:
    def __init__(self, requests_per_minute: int = 10):
        self.rpm = requests_per_minute
        self.min_interval = 60.0 / requests_per_minute if requests_per_minute > 0 else 0
        self._last_call = 0.0
        self._backoff_until = 0.0
        self._consecutive_errors = 0

    def _wait_if_needed(self):
        now = time.monotonic()
        # Respect backoff
        if now < self._backoff_until:
            wait = self._backoff_until - now
            time.sleep(wait)
        # Respect rate limit
        elapsed = time.monotonic() - self._last_call
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_call = time.monotonic()

    def _handle_rate_limit(self):
        self._consecutive_errors += 1
        backoff = min(2 ** self._consecutive_errors, 300)  # Cap at 5 minutes
        self._backoff_until = time.monotonic() + backoff
        print(f"Rate limited. Backing off {backoff}s...", file=sys.stderr)

    def process_batch(self, items: list[T], fn: Callable[[T], R],
                      progress: bool = False) -> list[R | None]:
        results: list[R | None] = []
        total = len(items)
        for i, item in enumerate(items):
            self._wait_if_needed()
            try:
                result = fn(item)
                results.append(result)
                self._consecutive_errors = 0
                if progress:
                    print(f"  [{i+1}/{total}] Done", file=sys.stderr)
            except Exception as e:
                if "429" in str(e) or "rate" in str(e).lower():
                    self._handle_rate_limit()
                    # Retry once after backoff
                    self._wait_if_needed()
                    try:
                        result = fn(item)
                        results.append(result)
                        self._consecutive_errors = 0
                        continue
                    except Exception:
                        pass
                results.append(None)
                if progress:
                    print(f"  [{i+1}/{total}] Error: {e}", file=sys.stderr)
        return results
```

**Step 4: Run tests**

Run: `python -m pytest tests/test_queue.py -v`
Expected: All 3 PASS

**Step 5: Commit**

```bash
git add src/pipeline/queue.py tests/test_queue.py
git commit -m "feat: rate-limited request queue with exponential backoff"
```

---

## Phase 3: Core Pipeline

### Task 6: JobSpy Scraper Wrapper

**Files:**
- Create: `src/pipeline/scraper.py`
- Create: `tests/test_scraper.py`

**Step 1: Write the failing tests**

```python
# tests/test_scraper.py
import pandas as pd
from unittest.mock import patch, MagicMock
from src.pipeline.scraper import scrape_jobs, build_search_configs
from src.profile.models import Preferences

def test_build_search_configs():
    prefs = Preferences(
        target_titles=["Director of Data", "VP Analytics"],
        location_preference="remote",
    )
    configs = build_search_configs(prefs)
    assert len(configs) >= 2
    assert all("search_term" in c for c in configs)
    assert all("location" in c for c in configs)

@patch("src.pipeline.scraper.jobspy_scrape")
def test_scrape_jobs_returns_job_results(mock_scrape):
    mock_scrape.return_value = pd.DataFrame([{
        "title": "Director of Data",
        "company": "Acme Corp",
        "job_url": "https://linkedin.com/jobs/1",
        "id": "ln_1",
        "location": "Remote",
        "description": "Lead data team...",
        "site": "linkedin",
    }])
    prefs = Preferences(target_titles=["Director of Data"])
    results = scrape_jobs(prefs)
    assert len(results) == 1
    assert results[0].company == "Acme Corp"
    assert results[0].site == "linkedin"

@patch("src.pipeline.scraper.jobspy_scrape")
def test_scrape_handles_nan_values(mock_scrape):
    mock_scrape.return_value = pd.DataFrame([{
        "title": "VP Data",
        "company": "Test Co",
        "job_url": "https://indeed.com/1",
        "id": float("nan"),
        "location": float("nan"),
        "description": "desc",
        "site": "indeed",
    }])
    prefs = Preferences(target_titles=["VP Data"])
    results = scrape_jobs(prefs)
    assert results[0].job_id is None
    assert results[0].location == ""

@patch("src.pipeline.scraper.jobspy_scrape")
def test_scrape_deduplicates_within_batch(mock_scrape):
    mock_scrape.return_value = pd.DataFrame([
        {"title": "Dir Data", "company": "Co", "job_url": "https://x.com/1",
         "id": "1", "location": "", "description": "d", "site": "linkedin"},
        {"title": "Dir Data", "company": "Co", "job_url": "https://x.com/1",
         "id": "1", "location": "", "description": "d", "site": "indeed"},
    ])
    prefs = Preferences(target_titles=["Dir Data"])
    results = scrape_jobs(prefs)
    assert len(results) == 1
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_scraper.py -v`
Expected: FAIL

**Step 3: Implement scraper**

```python
# src/pipeline/scraper.py
import math
import time
import sys
from jobspy import scrape_jobs as jobspy_scrape
from src.profile.models import Preferences, JobResult

def build_search_configs(prefs: Preferences) -> list[dict]:
    configs = []
    location = "United States" if prefs.location_preference in ("remote", "any") else ", ".join(prefs.geographic_preferences) or "United States"
    for title in prefs.target_titles:
        configs.append({
            "search_term": title,
            "location": location,
            "sites": prefs.sites,
        })
    return configs

def scrape_jobs(prefs: Preferences) -> list[JobResult]:
    configs = build_search_configs(prefs)
    all_results: list[JobResult] = []
    seen_ids: set[str] = set()

    for cfg in configs:
        try:
            kwargs = {
                "site_name": cfg["sites"],
                "search_term": cfg["search_term"],
                "location": cfg["location"],
                "job_type": "fulltime",
                "results_wanted": 25,
                "hours_old": prefs.hours_old,
                "country_indeed": "USA",
                "linkedin_fetch_description": True,
                "description_format": "markdown",
                "verbose": 0,
            }
            if prefs.proxy:
                kwargs["proxies"] = [prefs.proxy]

            df = jobspy_scrape(**kwargs)
            if df is None or df.empty:
                continue

            for _, row in df.iterrows():
                record = row.to_dict()
                # Clean NaN values
                for k, v in record.items():
                    if isinstance(v, float) and math.isnan(v):
                        record[k] = None

                job_url = record.get("job_url") or ""
                if not job_url:
                    continue

                job = JobResult(
                    title=record.get("title") or "",
                    company=record.get("company") or "",
                    job_url=job_url,
                    job_id=record.get("id"),
                    location=record.get("location") or "",
                    description=record.get("description") or "",
                    site=record.get("site") or "",
                )

                if job.canonical_id not in seen_ids:
                    seen_ids.add(job.canonical_id)
                    all_results.append(job)

        except Exception as e:
            print(f"Search failed for '{cfg['search_term']}': {e}", file=sys.stderr)
            continue

        time.sleep(2)  # Rate limit between searches

    return all_results
```

**Step 4: Run tests**

Run: `python -m pytest tests/test_scraper.py -v`
Expected: All 4 PASS

**Step 5: Commit**

```bash
git add src/pipeline/scraper.py tests/test_scraper.py
git commit -m "feat: JobSpy scraper wrapper with dedup and NaN handling"
```

---

### Task 7: Title Filter

**Files:**
- Create: `src/pipeline/filter.py`
- Create: `tests/test_filter.py`

**Step 1: Write the failing tests**

```python
# tests/test_filter.py
from src.pipeline.filter import matches_title_filter
from src.profile.models import Rubric, Archetype

def make_rubric(**overrides) -> Rubric:
    defaults = dict(
        archetypes=[Archetype(name="X", description="", score_range=(5,8), fit_assessment="")],
        penalties=[], boosts=[], keywords=["data", "analytics"],
        title_include_pattern=r"(VP|Director|Head).*(Data|Analytics|BI)",
        title_exclude_terms=["data scientist", "data analyst", "data engineer", "machine learning"],
    )
    defaults.update(overrides)
    return Rubric(**defaults)

def test_director_data_matches():
    assert matches_title_filter("Director of Data Analytics", make_rubric()) is True

def test_vp_analytics_matches():
    assert matches_title_filter("VP, Analytics and BI", make_rubric()) is True

def test_data_scientist_excluded():
    assert matches_title_filter("Senior Data Scientist", make_rubric()) is False

def test_data_engineer_excluded():
    assert matches_title_filter("Staff Data Engineer", make_rubric()) is False

def test_marketing_director_no_match():
    assert matches_title_filter("Director of Marketing", make_rubric()) is False

def test_head_of_data_matches():
    assert matches_title_filter("Head of Data", make_rubric()) is True

def test_no_rubric_pattern_allows_all():
    rubric = make_rubric(title_include_pattern=None, title_exclude_terms=[])
    assert matches_title_filter("Anything Goes", rubric) is True
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_filter.py -v`
Expected: FAIL

**Step 3: Implement filter**

```python
# src/pipeline/filter.py
import re
from src.profile.models import Rubric

def matches_title_filter(title: str, rubric: Rubric) -> bool:
    title_lower = title.lower()

    # Check exclusions first
    for term in rubric.title_exclude_terms:
        if term.lower() in title_lower:
            # Check if it also has a leadership keyword (override exclusion)
            leadership = ["director", "vp", "vice president", "head", "chief"]
            if not any(lk in title_lower for lk in leadership):
                return False

    # Check inclusion pattern
    if rubric.title_include_pattern:
        return bool(re.search(rubric.title_include_pattern, title, re.IGNORECASE))

    return True
```

**Step 4: Run tests**

Run: `python -m pytest tests/test_filter.py -v`
Expected: All 7 PASS

**Step 5: Commit**

```bash
git add src/pipeline/filter.py tests/test_filter.py
git commit -m "feat: title filter with rubric-driven include/exclude patterns"
```

---

### Task 8: AI Scorer

**Files:**
- Create: `src/pipeline/scorer.py`
- Create: `src/prompts/__init__.py`
- Create: `src/prompts/scoring.py`
- Create: `tests/test_scorer.py`

**Step 1: Write the failing tests**

```python
# tests/test_scorer.py
import json
from unittest.mock import MagicMock
from src.pipeline.scorer import score_job, build_scoring_prompt
from src.profile.models import JobResult, Rubric, Archetype, ScoredJob

def make_rubric():
    return Rubric(
        archetypes=[
            Archetype(name="Data Strategy Leader", description="Broad org leadership",
                      score_range=(7, 10), fit_assessment="Best fit"),
            Archetype(name="BI Leader", description="Analytics delivery",
                      score_range=(5, 8), fit_assessment="Good fit"),
        ],
        penalties=[
            {"name": "Wrong discipline", "points": -3, "condition": "Consumer research primary"},
            {"name": "Bad location", "points": -1, "condition": "Non-preferred hybrid"},
        ],
        boosts=[
            {"name": "Remote", "points": 1, "condition": "Remote option listed"},
            {"name": "Build from scratch", "points": 1, "condition": "Greenfield data org"},
        ],
        keywords=["data", "analytics", "governance"],
    )

def test_build_scoring_prompt_includes_archetypes():
    rubric = make_rubric()
    cv_summary = "15+ years data leadership"
    prompt = build_scoring_prompt(rubric, cv_summary)
    assert "Data Strategy Leader" in prompt
    assert "7-10" in prompt
    assert "Wrong discipline" in prompt
    assert "Remote" in prompt

def test_score_job_parses_response():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = json.dumps({
        "score": 8, "archetype": "Data Strategy Leader",
        "summary": "Strong match. Build from scratch mandate.",
        "recommendation": "APPLY",
        "salary_range": "$200-250k", "reports_to": "CTO",
        "team_size": "20", "tech_stack": "Snowflake, dbt",
    })
    job = JobResult(title="Director of Data", company="Acme",
                    job_url="https://x.com/1", description="Build a data org from scratch...")
    rubric = make_rubric()
    result = score_job(job, rubric, "15+ years experience", mock_llm)
    assert isinstance(result, ScoredJob)
    assert result.score == 8
    assert result.archetype == "Data Strategy Leader"

def test_score_job_handles_bad_response():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "This is not JSON"
    job = JobResult(title="Test", company="Test",
                    job_url="https://x.com/1", description="desc")
    result = score_job(job, make_rubric(), "cv", mock_llm)
    assert result.score == 0
    assert result.archetype == "parse_error"

def test_score_job_truncates_long_descriptions():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = '{"score": 5, "archetype": "X", "summary": "Ok", "recommendation": "CONSIDER"}'
    long_desc = "word " * 5000  # Way over 3000 words
    job = JobResult(title="Test", company="Test",
                    job_url="https://x.com/1", description=long_desc)
    score_job(job, make_rubric(), "cv", mock_llm)
    # Check that the prompt sent to LLM was truncated
    call_args = mock_llm.complete.call_args
    user_prompt = call_args[1].get("user_prompt") or call_args[0][1]
    word_count = len(user_prompt.split())
    assert word_count < 4000  # Truncated below 3000 words + overhead
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_scorer.py -v`
Expected: FAIL

**Step 3: Implement scoring prompt builder**

```python
# src/prompts/scoring.py

SCORING_SYSTEM_PROMPT_TEMPLATE = """You are a job fit evaluator. Your job is to be a skeptical, realistic filter. Most roles should NOT score above 7. A score of 8+ means "this is worth prioritizing and preparing for." Score inflation wastes the candidate's time.

**Distribution target:** In a batch of 20 random roles, expect roughly: 2-4 scores of 1-2 (disqualified), 6-8 scores of 3-5 (skip/consider), 6-8 scores of 6-7 (consider/apply), 2-4 scores of 8+ (prioritize). If you're scoring more than 25% of roles at 8+, you're being too generous.

Return ONLY valid JSON:
```json
{{
  "score": <number 1-10>,
  "archetype": "<role archetype>",
  "recommendation": "<APPLY|CONSIDER|SKIP>",
  "summary": "<4-5 sentence scoring rationale>",
  "salary_range": "<if mentioned, else empty string>",
  "reports_to": "<if mentioned, else empty string>",
  "team_size": "<if mentioned, else empty string>",
  "tech_stack": "<key technologies, else empty string>"
}}
```

---

## CANDIDATE PROFILE

{cv_summary}

---

## STEP 1: CLASSIFY THE ROLE ARCHETYPE

{archetype_table}

**Classification rules:**
- Read the FULL job description, not just the title.
- If a role spans multiple archetypes, classify based on where 60%+ of responsibilities fall.
- If evenly split, use the archetype with the LOWER ceiling (be conservative).
- Classify based on what the person will SPEND THEIR TIME DOING, not keywords.

---

## STEP 2: SET BASE SCORE

Start with the midpoint of the archetype's base score range. Adjust within the range based on alignment with candidate's specific experience, team size match, seniority match, and comp alignment.

---

## STEP 3: APPLY PENALTIES (reduce score, cannot go below 2)

{penalty_table}

---

## STEP 4: APPLY BOOSTS (increase score, cap at archetype ceiling, max +3 total)

{boost_table}

---

## STEP 5: FINAL SCORE INTERPRETATION

| Score | Meaning | Recommendation |
|-------|---------|---------------|
| 9-10 | Exceptional match | APPLY immediately |
| 7-8 | Strong fit, minor gaps | APPLY |
| 5-6 | Mixed, meaningful concerns | CONSIDER |
| 3-4 | Significant mismatches | SKIP |
| 1-2 | Disqualified | SKIP |
"""
```

**Step 4: Implement scorer**

```python
# src/pipeline/scorer.py
from src.llm.base import LLMProvider
from src.profile.models import JobResult, Rubric, ScoredJob
from src.prompts.scoring import SCORING_SYSTEM_PROMPT_TEMPLATE

MAX_DESCRIPTION_WORDS = 3000

def _truncate_description(desc: str) -> str:
    words = desc.split()
    if len(words) <= MAX_DESCRIPTION_WORDS:
        return desc
    return " ".join(words[:MAX_DESCRIPTION_WORDS]) + "\n\n[Description truncated]"

def build_scoring_prompt(rubric: Rubric, cv_summary: str) -> str:
    archetype_rows = []
    for a in rubric.archetypes:
        archetype_rows.append(
            f"| **{a.name}** | {a.description} | {a.score_range[0]}-{a.score_range[1]} | {a.fit_assessment} |"
        )
    archetype_table = "| Archetype | Description | Score Range | Fit |\n|---|---|---|---|\n" + "\n".join(archetype_rows)

    penalty_rows = []
    for p in rubric.penalties:
        penalty_rows.append(f"| {p['name']} | {p['points']} | {p['condition']} |")
    penalty_table = "| Penalty | Points | When to Apply |\n|---|---|---|\n" + "\n".join(penalty_rows)

    boost_rows = []
    for b in rubric.boosts:
        boost_rows.append(f"| {b['name']} | +{b['points']} | {b['condition']} |")
    boost_table = "| Boost | Points | When to Apply |\n|---|---|---|\n" + "\n".join(boost_rows)

    return SCORING_SYSTEM_PROMPT_TEMPLATE.format(
        cv_summary=cv_summary,
        archetype_table=archetype_table,
        penalty_table=penalty_table,
        boost_table=boost_table,
    )

def score_job(job: JobResult, rubric: Rubric, cv_summary: str,
              llm: LLMProvider) -> ScoredJob:
    system_prompt = build_scoring_prompt(rubric, cv_summary)
    user_prompt = (
        f"Evaluate this job posting:\n\n"
        f"Title: {job.title}\nCompany: {job.company}\nLocation: {job.location}\n\n"
        f"Full Job Description:\n{_truncate_description(job.description)}"
    )

    try:
        raw = llm.complete(system_prompt=system_prompt, user_prompt=user_prompt)
        parsed = LLMProvider._parse_json_response(raw)
        if not parsed or "score" not in parsed:
            return ScoredJob(score=0, archetype="parse_error",
                           recommendation="SKIP", summary="Failed to parse LLM response")

        score = parsed.get("score", 0)
        if not isinstance(score, (int, float)):
            score = 0

        return ScoredJob(
            score=int(score),
            archetype=parsed.get("archetype", ""),
            recommendation=parsed.get("recommendation", "SKIP"),
            summary=parsed.get("summary", ""),
            salary_range=parsed.get("salary_range", ""),
            reports_to=parsed.get("reports_to", ""),
            team_size=parsed.get("team_size", ""),
            tech_stack=parsed.get("tech_stack", ""),
        )
    except Exception as e:
        return ScoredJob(score=0, archetype="error",
                        recommendation="SKIP", summary=f"Scoring error: {e}")
```

**Step 5: Run tests**

Run: `python -m pytest tests/test_scorer.py -v`
Expected: All 4 PASS

**Step 6: Commit**

```bash
git add src/pipeline/scorer.py src/prompts/ tests/test_scorer.py
git commit -m "feat: AI scorer with rubric-driven prompt and JSON parsing"
```

---

### Task 9: Markdown Output Generation

**Files:**
- Create: `src/output/__init__.py`
- Create: `src/output/markdown.py`
- Create: `tests/test_markdown.py`

**Step 1: Write the failing tests**

```python
# tests/test_markdown.py
import yaml
from src.output.markdown import render_company_note, render_resume_markdown
from src.profile.models import JobResult, ScoredJob

def test_render_company_note_has_frontmatter():
    job = JobResult(title="Director of Data", company="Acme Corp",
                    job_url="https://example.com/1", location="Remote",
                    description="Lead data team...", site="linkedin")
    scored = ScoredJob(score=8, archetype="Data Strategy Leader",
                       recommendation="APPLY", summary="Strong match.",
                       salary_range="$200-250k", reports_to="CTO")
    note = render_company_note(job, scored)
    # Extract frontmatter
    parts = note.split("---")
    fm = yaml.safe_load(parts[1])
    assert fm["company"] == "Acme Corp"
    assert fm["score"] == 8
    assert fm["recommendation"] == "APPLY"
    assert fm["applied"] is False

def test_render_company_note_has_ai_summary():
    job = JobResult(title="VP Analytics", company="Test Co",
                    job_url="https://x.com/1", description="Build analytics...")
    scored = ScoredJob(score=6, archetype="BI Leader",
                       recommendation="CONSIDER", summary="Mixed fit.")
    note = render_company_note(job, scored)
    assert "##### AI Summary" in note
    assert "Mixed fit." in note
    assert "##### Job Description" in note

def test_render_company_note_filename():
    from src.output.markdown import company_note_filename
    assert company_note_filename("Acme Corp", "Director of Data") == "Acme Corp - Director of Data.md"

def test_render_company_note_filename_sanitizes():
    from src.output.markdown import company_note_filename
    name = company_note_filename('Bad/Co: "Test"', "VP<Data>")
    assert "/" not in name
    assert ":" not in name
    assert '"' not in name
```

**Step 2: Run tests, verify fail, then implement**

```python
# src/output/markdown.py
import re
from datetime import date
from src.profile.models import JobResult, ScoredJob

UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*]')

def company_note_filename(company: str, title: str) -> str:
    safe_company = UNSAFE_CHARS.sub("", company).strip()
    safe_title = UNSAFE_CHARS.sub("", title).strip()
    return f"{safe_company} - {safe_title}.md"

def render_company_note(job: JobResult, scored: ScoredJob) -> str:
    today = date.today().isoformat()
    return f"""---
company: "{job.company}"
type: Job Post
role: "{job.title}"
score: {scored.score}
recommendation: {scored.recommendation}
date_discovered: {today}
applied: false
date_applied:
rejection: false
declined: false
ghosted: false
joburl: {job.job_url}
location: "{job.location}"
salary_range: "{scored.salary_range}"
reports_to: "{scored.reports_to}"
team_size: "{scored.team_size}"
tech_stack: "{scored.tech_stack}"
---

##### AI Summary
Score: {scored.score}/10 | Archetype: {scored.archetype}

{scored.summary}

##### Job Description
{job.description}
"""

def render_resume_markdown(headline: str, summary: str, experience_sections: list[dict],
                           competency_groups: list[dict], contact: dict) -> str:
    lines = []
    lines.append(f"# {contact.get('name', '[Your Name]')}")
    lines.append(f"{contact.get('location', '')} | {contact.get('email', '')} | {contact.get('phone', '')}")
    lines.append("")
    lines.append(f"## {headline}")
    lines.append("")
    lines.append(summary)
    lines.append("")
    lines.append("## Core Competencies")
    for group in competency_groups:
        lines.append(f"**{group['label']}:** {' | '.join(group['items'])}")
    lines.append("")
    lines.append("## Experience")
    for section in experience_sections:
        lines.append(f"### {section['company']} | {section['title']}")
        lines.append(f"*{section.get('dates', '')}* | {section.get('location', '')}")
        lines.append("")
        for bullet in section.get("bullets", []):
            lines.append(f"- {bullet}")
        lines.append("")
    return "\n".join(lines)
```

**Step 3: Run tests**

Run: `python -m pytest tests/test_markdown.py -v`
Expected: All 4 PASS

**Step 4: Commit**

```bash
git add src/output/ tests/test_markdown.py
git commit -m "feat: markdown output generation for company notes and resumes"
```

---

## Phase 4: Profile and Rubric Generation

### Task 10: Rubric Builder (AI-Generated from CV + Ideal Jobs)

**Files:**
- Create: `src/profile/builder.py`
- Create: `src/prompts/rubric.py`
- Create: `tests/test_builder.py`

**Step 1: Write the failing tests**

```python
# tests/test_builder.py
import json
from unittest.mock import MagicMock
from src.profile.builder import generate_rubric
from src.profile.models import Preferences, Rubric

MOCK_RUBRIC_RESPONSE = json.dumps({
    "archetypes": [
        {"name": "Data Strategy Leader", "description": "Broad org leadership",
         "score_range": [7, 10], "fit_assessment": "Best fit"},
        {"name": "BI Leader", "description": "Analytics delivery",
         "score_range": [5, 8], "fit_assessment": "Good fit"},
    ],
    "penalties": [
        {"name": "Wrong discipline", "points": -3, "condition": "Consumer research primary"},
    ],
    "boosts": [
        {"name": "Remote", "points": 1, "condition": "Remote listed"},
    ],
    "keywords": ["data", "analytics", "governance"],
    "title_include_pattern": "(VP|Director|Head).*(Data|Analytics)",
    "title_exclude_terms": ["data scientist", "machine learning engineer"],
    "cv_summary": "15+ years data leadership across governance, analytics, BI, and platform strategy."
})

def test_generate_rubric_returns_rubric():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = MOCK_RUBRIC_RESPONSE
    prefs = Preferences(target_titles=["Director of Data"])
    rubric, cv_summary = generate_rubric("My detailed CV...", "Job desc 1\n---\nJob desc 2", prefs, mock_llm)
    assert isinstance(rubric, Rubric)
    assert len(rubric.archetypes) == 2
    assert len(rubric.penalties) >= 1
    assert cv_summary != ""

def test_generate_rubric_handles_bad_response():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Not valid JSON"
    prefs = Preferences(target_titles=["VP Data"])
    rubric, cv_summary = generate_rubric("CV", "Jobs", prefs, mock_llm)
    # Should return a sensible default rubric
    assert isinstance(rubric, Rubric)
    assert len(rubric.archetypes) > 0
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_builder.py -v`
Expected: FAIL

**Step 3: Implement rubric generation prompt**

```python
# src/prompts/rubric.py

RUBRIC_GENERATION_PROMPT = """You are a job search strategist. Given a candidate's CV and 2-3 ideal job descriptions they've selected, generate a personalized scoring rubric for evaluating new job opportunities.

Analyze the CV to understand:
- Years of experience and seniority level
- Core competencies and technical skills
- Industry background
- Leadership scope (team sizes, org structure)
- What the candidate CAN do vs. genuine gaps

Analyze the ideal job descriptions to understand:
- Target role types and titles
- Desired responsibilities and scope
- Seniority and comp expectations
- Industry and domain preferences

Then generate a complete scoring rubric as JSON with this exact structure:

```json
{{
  "archetypes": [
    {{
      "name": "<archetype name>",
      "description": "<what this type of role involves>",
      "score_range": [<min>, <max>],
      "fit_assessment": "<how well the candidate fits>"
    }}
  ],
  "penalties": [
    {{
      "name": "<penalty name>",
      "points": <negative number>,
      "condition": "<when to apply this penalty>"
    }}
  ],
  "boosts": [
    {{
      "name": "<boost name>",
      "points": <positive number>,
      "condition": "<when to apply this boost>"
    }}
  ],
  "keywords": ["<relevant search keywords>"],
  "title_include_pattern": "<regex pattern for target titles>",
  "title_exclude_terms": ["<titles to filter out>"],
  "cv_summary": "<3-5 sentence summary of the candidate's profile for use in scoring prompts>"
}}
```

Guidelines:
- Create 4-8 archetypes ranging from best fit (ceiling 10) to poor fit (ceiling 3-4)
- Include 5-10 penalties covering discipline mismatches, experience gaps, location issues
- Include 4-7 boosts for strong alignment signals
- Be specific about what the candidate CAN and CANNOT do based on their actual CV
- The cv_summary should be a concise profile paragraph for embedding in scoring prompts
- title_include_pattern should be a valid Python regex (re.IGNORECASE will be applied)

Respond with ONLY the JSON object. No explanation, no code fences."""
```

**Step 4: Implement builder**

```python
# src/profile/builder.py
from src.llm.base import LLMProvider
from src.profile.models import Preferences, Rubric, Archetype
from src.prompts.rubric import RUBRIC_GENERATION_PROMPT

DEFAULT_RUBRIC = Rubric(
    archetypes=[
        Archetype(name="Strong Match", description="Direct alignment with target roles",
                  score_range=(7, 10), fit_assessment="Best fit"),
        Archetype(name="Adjacent Match", description="Related but not core",
                  score_range=(4, 7), fit_assessment="Partial fit"),
        Archetype(name="Poor Match", description="Different discipline or level",
                  score_range=(1, 4), fit_assessment="Poor fit"),
    ],
    penalties=[
        {"name": "Wrong level", "points": -3, "condition": "Role is too junior or too senior"},
        {"name": "Wrong discipline", "points": -3, "condition": "Primary function doesn't match"},
    ],
    boosts=[
        {"name": "Remote", "points": 1, "condition": "Remote option listed"},
        {"name": "Build from scratch", "points": 1, "condition": "Greenfield mandate"},
    ],
    keywords=["director", "vp", "head of"],
)

def generate_rubric(cv_text: str, ideal_jobs_text: str, prefs: Preferences,
                    llm: LLMProvider) -> tuple[Rubric, str]:
    user_prompt = (
        f"## CANDIDATE CV\n\n{cv_text}\n\n"
        f"## IDEAL JOB DESCRIPTIONS\n\n{ideal_jobs_text}\n\n"
        f"## PREFERENCES\n\n"
        f"Target titles: {', '.join(prefs.target_titles)}\n"
        f"Min salary: {prefs.min_salary or 'Not specified'}\n"
        f"Location: {prefs.location_preference}\n"
        f"Geographic preferences: {', '.join(prefs.geographic_preferences) or 'None'}\n"
        f"Industries to include: {', '.join(prefs.industries_include) or 'Any'}\n"
        f"Industries to exclude: {', '.join(prefs.industries_exclude) or 'None'}\n"
        f"Deal-breakers: {', '.join(prefs.deal_breakers) or 'None'}\n"
    )

    try:
        raw = llm.complete(system_prompt=RUBRIC_GENERATION_PROMPT, user_prompt=user_prompt, temperature=0.4)
        parsed = LLMProvider._parse_json_response(raw)
        if not parsed or "archetypes" not in parsed:
            return DEFAULT_RUBRIC, ""

        archetypes = [
            Archetype(
                name=a["name"], description=a["description"],
                score_range=tuple(a["score_range"]), fit_assessment=a["fit_assessment"],
            )
            for a in parsed["archetypes"]
        ]
        rubric = Rubric(
            archetypes=archetypes,
            penalties=parsed.get("penalties", []),
            boosts=parsed.get("boosts", []),
            keywords=parsed.get("keywords", []),
            title_include_pattern=parsed.get("title_include_pattern"),
            title_exclude_terms=parsed.get("title_exclude_terms", []),
        )
        cv_summary = parsed.get("cv_summary", "")
        return rubric, cv_summary

    except Exception:
        return DEFAULT_RUBRIC, ""
```

**Step 5: Run tests**

Run: `python -m pytest tests/test_builder.py -v`
Expected: All 2 PASS

**Step 6: Commit**

```bash
git add src/profile/builder.py src/prompts/rubric.py tests/test_builder.py
git commit -m "feat: AI-powered rubric generation from CV and ideal jobs"
```

---

## Phase 5: CLI Application

### Task 11: Typer CLI Shell and Run Command

**Files:**
- Create: `src/cli/__init__.py`
- Create: `src/cli/commands.py`
- Create: `tests/test_cli.py`

**Step 1: Write the failing tests**

```python
# tests/test_cli.py
from typer.testing import CliRunner
from src.cli.commands import app

runner = CliRunner()

def test_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "jobkit" in result.stdout.lower() or "Usage" in result.stdout

def test_status_no_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBKIT_DATA_DIR", str(tmp_path / "empty"))
    result = runner.invoke(app, ["status"])
    assert "not set up" in result.stdout.lower() or "setup" in result.stdout.lower()

def test_run_requires_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBKIT_DATA_DIR", str(tmp_path / "empty"))
    result = runner.invoke(app, ["run"])
    assert result.exit_code != 0 or "setup" in result.stdout.lower()
```

**Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_cli.py -v`
Expected: FAIL

**Step 3: Implement CLI**

```python
# src/cli/commands.py
import os
import json
import typer
from pathlib import Path
from rich.console import Console
from rich.table import Table
from src.config import Config

app = typer.Typer(name="jobkit", help="Automated job search toolkit")
console = Console()

def get_config() -> Config:
    data_dir = os.environ.get("JOBKIT_DATA_DIR")
    return Config(data_dir=Path(data_dir) if data_dir else None)

@app.command()
def setup():
    """Interactive onboarding wizard."""
    from src.cli.setup_wizard import run_wizard
    cfg = get_config()
    cfg.ensure_dirs()
    run_wizard(cfg)

@app.command()
def run():
    """Run a one-time job scan: scrape, score, and output company notes."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[red]jobkit is not set up yet. Run 'jobkit setup' first.[/red]")
        raise typer.Exit(1)

    from src.pipeline.scraper import scrape_jobs
    from src.pipeline.dedup import JobDB
    from src.pipeline.filter import matches_title_filter
    from src.pipeline.scorer import score_job
    from src.pipeline.queue import RateLimitedQueue
    from src.output.markdown import render_company_note, company_note_filename
    from src.profile.models import Preferences, Rubric
    from src.llm.base import get_provider

    user_config = cfg.load_config()
    prefs = Preferences.model_validate_json((cfg.profile_dir / "preferences.json").read_text())
    rubric = Rubric.model_validate_json((cfg.profile_dir / "rubric.json").read_text())
    cv_summary = user_config.get("cv_summary", "")
    llm = get_provider(user_config["llm_provider"], api_key=user_config.get("api_key", ""),
                       **user_config.get("llm_options", {}))

    db = JobDB(cfg.db_dir / "jobkit.db")

    console.print("Scanning job boards...", style="bold")
    all_jobs = scrape_jobs(prefs)
    console.print(f"  Found {len(all_jobs)} total results")

    new_jobs = db.filter_new(all_jobs)
    console.print(f"  {len(new_jobs)} new (after dedup)")

    filtered = [j for j in new_jobs if matches_title_filter(j.title, rubric)]
    console.print(f"  {len(filtered)} match title filter")

    if not filtered:
        console.print("No new matching jobs found.", style="yellow")
        db.log_run(len(all_jobs), len(new_jobs), 0)
        db.close()
        return

    console.print(f"Scoring {len(filtered)} jobs...", style="bold")
    queue = RateLimitedQueue(requests_per_minute=user_config.get("rpm", 10))

    def score_fn(job):
        return (job, score_job(job, rubric, cv_summary, llm))

    results = queue.process_batch(filtered, score_fn, progress=True)

    scored_count = 0
    for item in results:
        if item is None:
            continue
        job, scored = item
        db.insert_job(job, scored)
        if scored.score >= 4:
            note = render_company_note(job, scored)
            filename = company_note_filename(job.company, job.title)
            (cfg.companies_dir / filename).write_text(note)
            scored_count += 1

    db.log_run(len(all_jobs), len(new_jobs), scored_count)
    db.close()

    console.print(f"\nDone! {scored_count} company notes written to {cfg.companies_dir}", style="bold green")

@app.command()
def status():
    """Show pipeline status and recent activity."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[yellow]jobkit is not set up yet. Run 'jobkit setup' first.[/yellow]")
        raise typer.Exit(0)

    from src.pipeline.dedup import JobDB
    db = JobDB(cfg.db_dir / "jobkit.db")

    last = db.last_run()
    if last:
        console.print(f"Last run: {last['run_date']}")
        console.print(f"  Jobs found: {last['jobs_found']} | New: {last['jobs_new']} | Scored: {last['jobs_scored']}")
    else:
        console.print("No runs yet. Use 'jobkit run' to start scanning.")

    dist = db.score_distribution()
    if dist:
        table = Table(title="Score Distribution")
        table.add_column("Score", style="cyan")
        table.add_column("Count", style="green")
        for score in sorted(dist.keys()):
            table.add_row(str(score), str(dist[score]))
        console.print(table)

    db.close()

@app.command()
def resume(company_role: str):
    """Generate a tailored resume for a specific role."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[red]Run 'jobkit setup' first.[/red]")
        raise typer.Exit(1)
    # Implementation in Task 13
    console.print(f"Resume generation for '{company_role}' - coming soon")

@app.command()
def cover_letter(company_role: str):
    """Generate an outreach email for a specific role."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[red]Run 'jobkit setup' first.[/red]")
        raise typer.Exit(1)
    # Implementation in Task 14
    console.print(f"Cover letter for '{company_role}' - coming soon")

@app.command()
def config():
    """View or edit configuration."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[yellow]Not set up yet.[/yellow]")
        return
    data = cfg.load_config()
    console.print_json(json.dumps({k: v for k, v in data.items() if k != "api_key"}, indent=2))

@app.command()
def reset():
    """Wipe profile and start over."""
    cfg = get_config()
    if typer.confirm("This will delete your profile, rubric, and all settings. Continue?"):
        import shutil
        if cfg.profile_dir.exists():
            shutil.rmtree(cfg.profile_dir)
        console.print("Profile reset. Run 'jobkit setup' to start over.", style="green")

if __name__ == "__main__":
    app()
```

**Step 4: Run tests**

Run: `python -m pytest tests/test_cli.py -v`
Expected: All 3 PASS

**Step 5: Commit**

```bash
git add src/cli/ tests/test_cli.py
git commit -m "feat: Typer CLI with run, status, config, and reset commands"
```

---

### Task 12: Setup Wizard

**Files:**
- Create: `src/cli/setup_wizard.py`
- Create: `src/cli/prompts.py`

This task is integration-heavy (interactive TTY). Write the implementation and test manually.

**Step 1: Implement prompt helpers**

```python
# src/cli/prompts.py
from rich.console import Console
from rich.panel import Panel

console = Console()

def guidance(title: str, text: str):
    console.print(Panel(text, title=title, border_style="blue"))

def wait_for_file(path, description: str):
    console.print(f"\n[bold]Open this file in any text editor:[/bold]")
    console.print(f"  [cyan]{path}[/cyan]")
    console.print(f"\n{description}")
    input("\nPress Enter when you're done editing... ")
    if not path.exists() or path.stat().st_size < 50:
        console.print("[yellow]Warning: File appears empty or very short. Better input = better results.[/yellow]")
        if input("Continue anyway? (y/n): ").lower() != "y":
            return False
    return True
```

**Step 2: Implement wizard**

```python
# src/cli/setup_wizard.py
import json
import typer
from pathlib import Path
from rich.console import Console
from rich.prompt import Prompt, Confirm
from src.config import Config
from src.cli.prompts import guidance, wait_for_file
from src.llm.base import get_provider

console = Console()

CV_TEMPLATE = """# Your Resume / CV

Paste your full resume below this line. Include as much detail as possible:
- Every role you've held with dates, company, and title
- Projects you've led with measurable outcomes
- Technologies and tools you've used
- Team sizes you've managed
- Industry context

The more detail you provide here, the better your tailored resumes will be.
A 5-page detailed CV works better than a 1-page polished resume for this step.

---

"""

IDEAL_JOBS_TEMPLATE = """# Ideal Job Descriptions

Paste 2-3 job descriptions below that represent roles where you'd be a strong,
excited fit. These teach the AI what a "good match" looks like for you.

Pick roles that match the seniority, scope, and type of work you're targeting.

## Job 1

[Paste first job description here]

## Job 2

[Paste second job description here]

## Job 3 (optional)

[Paste third job description here]
"""

def run_wizard(cfg: Config):
    console.print("\n[bold]Welcome to jobkit![/bold]")
    console.print("Let's set up your job search profile. This takes about 10 minutes.\n")

    # Step 1: CV
    guidance("Step 1: Your Career History",
        "We're going to use your resume as the foundation for understanding your experience. "
        "The more detail you include, the better your tailored resumes will be later. "
        "Don't worry about formatting or length. Include every project you've led, "
        "technologies you've worked with, team sizes, and measurable outcomes. "
        "A 5-page detailed CV is better than a 1-page polished resume for this step.")

    cv_path = cfg.profile_dir / "cv.md"
    if not cv_path.exists():
        cv_path.write_text(CV_TEMPLATE)
    if not wait_for_file(cv_path, "Paste your full resume/CV into this file."):
        raise typer.Abort()

    # Step 2: Ideal Jobs
    guidance("Step 2: Ideal Job Calibration",
        "These reference postings teach the AI what a good match looks like for you specifically. "
        "Pick 2-3 roles where you'd genuinely be excited and qualified. "
        "The AI will learn your sweet spot from these examples, including the right seniority level, "
        "industry fit, and responsibility scope.")

    ideal_path = cfg.profile_dir / "ideal_jobs.md"
    if not ideal_path.exists():
        ideal_path.write_text(IDEAL_JOBS_TEMPLATE)
    if not wait_for_file(ideal_path, "Paste 2-3 ideal job descriptions into this file."):
        raise typer.Abort()

    # Step 3: Preferences
    guidance("Step 3: Preferences",
        "Quick questions about what you're looking for. These help filter results "
        "and calibrate scoring.")

    titles = Prompt.ask("Target job titles (comma-separated)",
                        default="Director of Data, VP Analytics")
    titles_list = [t.strip() for t in titles.split(",") if t.strip()]

    salary = Prompt.ask("Minimum base salary (or 'skip')", default="skip")
    min_salary = int(salary.replace("k", "000").replace("K", "000").replace("$", "").replace(",", "")) if salary != "skip" else None

    location = Prompt.ask("Location preference",
                          choices=["remote", "hybrid", "onsite", "any"], default="any")

    geo = ""
    if location in ("hybrid", "onsite"):
        geo = Prompt.ask("Preferred cities/regions (comma-separated)", default="")

    industries_exclude = Prompt.ask("Industries to exclude (comma-separated, or 'none')", default="none")
    deal_breakers = Prompt.ask("Deal-breakers (comma-separated, or 'none')", default="none")

    from src.profile.models import Preferences
    prefs = Preferences(
        target_titles=titles_list,
        min_salary=min_salary,
        location_preference=location,
        geographic_preferences=[g.strip() for g in geo.split(",") if g.strip()],
        industries_exclude=[i.strip() for i in industries_exclude.split(",") if i.strip() and i != "none"],
        deal_breakers=[d.strip() for d in deal_breakers.split(",") if d.strip() and d != "none"],
    )
    (cfg.profile_dir / "preferences.json").write_text(prefs.model_dump_json(indent=2))

    # Step 4: LLM Setup
    guidance("Step 4: AI Provider Setup",
        "jobkit uses AI to score jobs and generate resumes. Choose your provider.")

    console.print("  [green]1. Gemini (recommended, free)[/green] - Google AI Studio, no credit card")
    console.print("  2. Ollama (local, private) - runs on your Mac, nothing leaves your machine")
    console.print("  3. OpenAI - requires API key, pay-per-use")
    console.print("  4. Anthropic - requires API key, pay-per-use")

    choice = Prompt.ask("Choose provider", choices=["1", "2", "3", "4"], default="1")
    provider_map = {"1": "gemini", "2": "ollama", "3": "openai", "4": "anthropic"}
    provider_name = provider_map[choice]

    api_key = ""
    llm_options = {}
    if provider_name == "gemini":
        console.print("\nGet a free API key at: [link]https://aistudio.google.com/apikey[/link]")
        api_key = Prompt.ask("Paste your Gemini API key")
    elif provider_name == "ollama":
        host = Prompt.ask("Ollama host", default="http://localhost:11434")
        model = Prompt.ask("Model name", default="gemma2")
        llm_options = {"host": host, "model": model}
    elif provider_name == "openai":
        api_key = Prompt.ask("Paste your OpenAI API key")
    elif provider_name == "anthropic":
        api_key = Prompt.ask("Paste your Anthropic API key")

    # Privacy notice
    if provider_name != "ollama":
        console.print(f"\n[yellow]Privacy notice:[/yellow] Your resume and job data will be sent to "
                      f"{provider_name.title()} for processing. Their free tier may use API data "
                      f"for model training. For maximum privacy, use Ollama (local processing).")

    # Validate connection
    console.print("\nValidating connection...", style="bold")
    llm = get_provider(provider_name, api_key=api_key, **llm_options)
    if llm.validate_connection():
        console.print("[green]Connection successful![/green]")
    else:
        console.print("[red]Connection failed. Check your API key or Ollama setup.[/red]")
        if not Confirm.ask("Continue anyway?"):
            raise typer.Abort()

    # Step 5: Generate Rubric
    guidance("Step 5: Building Your Scoring Rubric",
        "The AI is now analyzing your CV and ideal job descriptions to create a personalized "
        "scoring system. This determines how future job postings get evaluated.")

    cv_text = cv_path.read_text()
    ideal_text = ideal_path.read_text()

    from src.profile.builder import generate_rubric
    console.print("Generating rubric...", style="bold")
    rubric, cv_summary = generate_rubric(cv_text, ideal_text, prefs, llm)

    console.print("\n[bold]Your scoring rubric:[/bold]\n")
    for arch in rubric.archetypes:
        console.print(f"  {arch.name} (score {arch.score_range[0]}-{arch.score_range[1]}): {arch.fit_assessment}")
    console.print(f"\n  Penalties: {len(rubric.penalties)} rules")
    console.print(f"  Boosts: {len(rubric.boosts)} rules")

    if not Confirm.ask("\nDoes this rubric look right?", default=True):
        feedback = Prompt.ask("What should change?")
        # Re-generate with feedback appended
        rubric, cv_summary = generate_rubric(
            cv_text, ideal_text + f"\n\nUser feedback on rubric: {feedback}", prefs, llm
        )

    (cfg.profile_dir / "rubric.json").write_text(rubric.model_dump_json(indent=2))

    # Save config
    cfg.save_config({
        "llm_provider": provider_name,
        "api_key": api_key,
        "llm_options": llm_options,
        "cv_summary": cv_summary,
        "rpm": 10 if provider_name == "gemini" else 0,
        "score_threshold": 4,
        "resume_score_threshold": 7,
    })

    console.print("\n[bold green]Setup complete![/bold green]")
    console.print("\nNext steps:")
    console.print("  jobkit run          - scan job boards now")
    console.print("  jobkit schedule     - set up automatic daily scans")
    console.print("  jobkit status       - check pipeline stats")
```

**Step 3: Commit**

```bash
git add src/cli/setup_wizard.py src/cli/prompts.py
git commit -m "feat: interactive setup wizard with file-based input and rubric generation"
```

---

## Phase 6: Resume and Cover Letter Generation

### Task 13: On-Demand Resume Generation with Quality Check

**Files:**
- Create: `src/pipeline/resume_gen.py`
- Create: `src/prompts/resume.py`
- Create: `tests/test_resume_gen.py`

**Step 1: Write the failing tests**

```python
# tests/test_resume_gen.py
import json
from unittest.mock import MagicMock
from src.pipeline.resume_gen import generate_resume, quality_check_resume

def test_generate_resume_returns_markdown():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = json.dumps({
        "headline": "Director of Data Analytics",
        "summary": "Data leader with 15+ years experience.",
        "experience": [
            {"company": "Company A", "title": "Director of Data", "dates": "2020-2024",
             "location": "Remote", "bullets": ["Led team of 20", "Built data platform"]},
        ],
        "competency_groups": [
            {"label": "Platforms", "items": ["Snowflake", "dbt", "Airflow"]},
        ],
    })
    cv_text = "Experienced data leader..."
    job_desc = "We need a Director of Data..."
    result = generate_resume(cv_text, job_desc, mock_llm)
    assert "Director of Data Analytics" in result
    assert "Company A" in result

def test_quality_check_flags_banned_words():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = json.dumps({
        "issues": [
            {"type": "banned_word", "detail": "Contains 'leverage' in bullet 3", "source_mapped": True}
        ],
        "all_bullets_sourced": True,
        "corrected_resume": "Fixed version without banned words..."
    })
    result = quality_check_resume("resume with leverage in it", "original cv", mock_llm)
    assert len(result["issues"]) > 0

def test_quality_check_drops_unsourced_bullets():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = json.dumps({
        "issues": [
            {"type": "unsourced", "detail": "Bullet 'Led 500 person org' has no CV source", "source_mapped": False}
        ],
        "all_bullets_sourced": False,
        "corrected_resume": "Resume with unsourced bullet removed..."
    })
    result = quality_check_resume("resume text", "cv text", mock_llm)
    assert result["corrected_resume"] != ""
```

**Step 2: Run tests to verify they fail, then implement**

See `src/prompts/resume.py` for the resume generation prompt (anonymized from the user's existing template) and `src/pipeline/resume_gen.py` for the two-pass generation + quality check logic.

The resume prompt should follow the same structure as the existing `resume_prompt.md` but generalized:
- No hardcoded company names or bullet IDs
- Takes the full CV text instead of a bullet library
- Generates bullets from scratch based on CV content
- Same honesty guardrails (no fabrication, active voice, no banned words, source mapping)

**Step 3: Implement and update the `resume` CLI command in `commands.py` to call `generate_resume()`**

**Step 4: Commit**

```bash
git add src/pipeline/resume_gen.py src/prompts/resume.py tests/test_resume_gen.py
git commit -m "feat: on-demand resume generation with source-mapping quality check"
```

---

### Task 14: Cover Letter Generation (Markdown First, Human Review)

**Files:**
- Create: `src/pipeline/cover_letter_gen.py`
- Create: `src/prompts/cover_letter.py`
- Create: `tests/test_cover_letter.py`

Similar structure to Task 13. The cover letter prompt generates a short, specific outreach email referencing scoring analysis alignment points. No generic flattery. Concrete next step.

**Critical design point:** Cover letters generate to markdown ONLY. They land in `output/cover_letters/` as `.md` files. The user reviews and edits before rendering to PDF via `jobkit render <file>`. This prevents unreviewed AI cover letters from harming applications.

The `cover-letter` CLI command:
1. Generates markdown cover letter
2. Prints: "Cover letter saved to output/cover_letters/Acme Corp - Director.md"
3. Prints: "Review and edit it, then run: jobkit render 'Acme Corp - Director.md'"

The separate `jobkit render <file>` command converts any markdown file to PDF using WeasyPrint.

**Commit:** `git commit -m "feat: AI cover letter generation with human-review-before-PDF workflow"`

---

### Task 15: PDF Rendering (WeasyPrint)

**Files:**
- Create: `src/pipeline/pdf_renderer.py`
- Create: `templates/resume.css`
- Create: `templates/cover_letter.css`
- Create: `tests/test_pdf.py`

**Step 1: Write failing test**

```python
# tests/test_pdf.py
from src.pipeline.pdf_renderer import markdown_to_pdf

def test_markdown_to_pdf_creates_file(tmp_path):
    md = "# Test Resume\n\nThis is a test."
    output = tmp_path / "test.pdf"
    markdown_to_pdf(md, output, css_path=None)
    assert output.exists()
    assert output.stat().st_size > 100
```

**Step 2: Implement**

```python
# src/pipeline/pdf_renderer.py
from pathlib import Path
import markdown
from weasyprint import HTML

TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"

def markdown_to_pdf(md_text: str, output_path: Path,
                    css_path: Path | None = None):
    html_content = markdown.markdown(md_text, extensions=["tables"])
    full_html = f"<html><body>{html_content}</body></html>"
    stylesheets = []
    if css_path and css_path.exists():
        stylesheets.append(str(css_path))
    elif (TEMPLATES_DIR / "resume.css").exists():
        stylesheets.append(str(TEMPLATES_DIR / "resume.css"))
    HTML(string=full_html).write_pdf(str(output_path), stylesheets=stylesheets)
```

**Step 3: Create CSS templates (clean, professional styling)**

**Step 4: Wire into resume and cover-letter CLI commands**

**Step 5: Commit**

```bash
git add src/pipeline/pdf_renderer.py templates/ tests/test_pdf.py
git commit -m "feat: PDF rendering via WeasyPrint with professional CSS templates"
```

---

## Phase 7: Additional LLM Providers

### Task 16: Ollama Provider

**Files:**
- Create: `src/llm/ollama.py`
- Create: `tests/test_ollama.py`

```python
# src/llm/ollama.py
import httpx
from src.llm.base import LLMProvider

class OllamaProvider(LLMProvider):
    def __init__(self, host: str = "http://localhost:11434",
                 model: str = "gemma2", **kwargs):
        self.host = host.rstrip("/")
        self.model = model

    def complete(self, system_prompt: str, user_prompt: str,
                 temperature: float = 0.3, **kwargs) -> str:
        response = httpx.post(
            f"{self.host}/api/generate",
            json={"model": self.model, "prompt": f"{system_prompt}\n\n{user_prompt}",
                  "stream": False, "options": {"temperature": temperature}},
            timeout=120,
        )
        response.raise_for_status()
        return response.json()["response"]

    def validate_connection(self) -> bool:
        try:
            r = httpx.get(f"{self.host}/api/tags", timeout=5)
            return r.status_code == 200
        except Exception:
            return False
```

**Commit:** `git commit -m "feat: Ollama local LLM provider"`

### Task 17: OpenAI Provider

**Files:** `src/llm/openai_provider.py`, `tests/test_openai_provider.py`

Standard OpenAI SDK integration. `scoring_model="gpt-4o-mini"`, `resume_model="gpt-4o"`.

**Commit:** `git commit -m "feat: OpenAI LLM provider"`

### Task 18: Anthropic Provider

**Files:** `src/llm/anthropic_provider.py`, `tests/test_anthropic_provider.py`

Standard Anthropic SDK integration. `scoring_model="claude-haiku-4-5-20251001"`, `resume_model="claude-sonnet-4-6"`.

**Commit:** `git commit -m "feat: Anthropic LLM provider"`

---

## Phase 8: Obsidian Integration

### Task 19: Obsidian Vault Setup

**Files:**
- Create: `src/output/obsidian.py`
- Create: `obsidian-vault/Dashboard.md`
- Create: `obsidian-vault/.obsidian/plugins/dataview/data.json`
- Create: `obsidian-vault/Templates/`
- Create: `tests/test_obsidian.py`

Implement the `obsidian-setup` command that:
1. Creates a vault directory at the user-specified path
2. Copies the template `.obsidian/` config (Dataview plugin settings)
3. Creates `Dashboard.md` with Obsidian Bases embeds for pipeline stages
4. Symlinks or copies the output directories
5. Includes weekly recap template

**Commit:** `git commit -m "feat: optional Obsidian vault setup with dashboard and templates"`

---

## Phase 9: Scheduling

### Task 20: Internal Scheduling (APScheduler in Persistent Container)

**Files:**
- Create: `src/cli/scheduler.py`
- Add `schedule` command to `commands.py`
- Modify: `Dockerfile` (add APScheduler dependency)

The `schedule` command starts the container in persistent mode with APScheduler running inside:

```python
# src/cli/scheduler.py
from apscheduler.schedulers.blocking import BlockingScheduler

def start_scheduler(cfg, cron_expr: str = "0 6,18 * * *"):
    """Run job scans on a cron schedule inside the container."""
    scheduler = BlockingScheduler()
    scheduler.add_job(run_scan, "cron", hour="6,18", args=[cfg])
    scheduler.start()
```

Usage:
```
docker run -d -v ~/jobkit-data:/data --name jobkit-scheduler jobkit schedule
```

The container stays running in the background. `docker stop jobkit-scheduler` to halt.
`jobkit schedule --interval 12h` for custom intervals.

This avoids the launchd/Docker Desktop reliability issues on macOS. The container is lightweight (idle between scans) and survives Mac sleep because Docker Desktop manages its own VM lifecycle.

**Commit:** `git commit -m "feat: internal APScheduler in persistent container for reliable scheduling"`

---

## Phase 10: Docker and Distribution

### Task 21: Dockerfile (already created in Task 1)

Dockerfile was created in Task 1 as part of Docker-first development. This task handles any final Dockerfile optimizations:
- Multi-stage build for smaller image
- Layer caching optimization
- Health check endpoint
- Non-root user

**Commit:** `git commit -m "feat: optimize Dockerfile with multi-stage build and health check"`

### Task 22: Bootstrap Script (setup.sh)

**Files:**
- Create: `setup.sh`

```bash
#!/bin/bash
set -e

echo "=== jobkit setup ==="

# Check Docker
if ! command -v docker &> /dev/null; then
    echo "Docker Desktop is required but not installed."
    echo "Opening download page..."
    open "https://www.docker.com/products/docker-desktop/"
    echo "Install Docker Desktop, then run this script again."
    exit 1
fi

if ! docker info &> /dev/null 2>&1; then
    echo "Docker Desktop is installed but not running. Please start it first."
    exit 1
fi

echo "Pulling jobkit image..."
docker pull ghcr.io/OWNER/jobkit:latest

mkdir -p ~/jobkit-data

echo "Starting setup wizard..."
docker run -it -v ~/jobkit-data:/data ghcr.io/OWNER/jobkit:latest setup

echo ""
echo "Setup complete! Quick reference:"
echo "  jobkit run              - scan job boards now"
echo "  jobkit status           - check pipeline stats"
echo "  jobkit resume 'Company' - generate tailored resume"
echo "  jobkit schedule         - set up automatic scans"
```

**Commit:** `git commit -m "feat: bootstrap setup.sh for non-technical users"`

### Task 23: GitHub Actions CI

**Files:**
- Create: `.github/workflows/ci.yml`
- Create: `.github/workflows/docker.yml`

CI: runs pytest on push. Docker: builds and pushes image to ghcr.io on main.

**Commit:** `git commit -m "ci: GitHub Actions for tests and Docker image publishing"`

---

## Phase 11: Documentation

### Task 24: README

**Files:**
- Create: `README.md`

Write the comprehensive README following the structure defined in the design doc:
1. What This Is
2. How It Works (Mermaid pipeline diagram)
3. 5-Minute Quickstart
4. Pipeline Deep Dive
5. Tuning Guide
6. Privacy & Data Handling
7. Obsidian Integration
8. Configuration Reference
9. Troubleshooting
10. How It's Built
11. Credits & Motivation

**Commit:** `git commit -m "docs: comprehensive README with pipeline docs and tuning guide"`

---

## Phase 12: Anonymized Example Templates

### Task 25: Include Anonymized Reference Templates

**Files:**
- Create: `examples/scoring_rubric_example.json`
- Create: `examples/scoring_prompt_example.md`
- Create: `examples/resume_config_example.json`

These are anonymized versions of the author's actual templates, included as reference material showing users what good rubrics, scoring prompts, and resume configs look like.

**Anonymization rules:**
- All real names replaced with "[Candidate Name]"
- All company names replaced with "Company A", "Company B", etc.
- All dates shifted or generalized ("2020-2024" becomes "YYYY-YYYY")
- Phone, email, LinkedIn replaced with placeholders
- University name replaced with "[University]"
- Dollar amounts kept as realistic examples but not exact
- Bullet content kept structurally intact but company-specific details genericized

**Commit:** `git commit -m "docs: anonymized example templates for scoring rubric and resume config"`

### Task 26: PROJECT.md and STATE.md

**Files:**
- Create: `PROJECT.md`
- Create: `STATE.md`

**Commit:** `git commit -m "docs: add PROJECT.md and STATE.md"`

---

## Summary

| Phase | Tasks | Description |
|-------|-------|-------------|
| 1. Foundation | 1-3 | Scaffold + Dockerfile, models, SQLite (WAL mode) |
| 2. LLM Layer | 4-5 | Base interface, Gemini, rate queue |
| 3. Core Pipeline | 6-9 | Scraper, filter, scorer, markdown output |
| 4. Profile | 10 | Rubric generation |
| 5. CLI | 11-12 | Typer app, setup wizard |
| 6. Resume/Cover | 13-15 | Resume gen, cover letter (human-review-first), PDF render |
| 7. More LLMs | 16-18 | Ollama, OpenAI, Anthropic |
| 8. Obsidian | 19 | Vault setup |
| 9. Scheduling | 20 | Internal APScheduler in persistent container |
| 10. Docker | 21-23 | Dockerfile optimization, setup.sh, CI |
| 11. Docs | 24-26 | README, examples, project docs |

**Total: 26 tasks, ~12 phases**

**Key architectural decisions from adversarial review:**
- Docker-first: Dockerfile in Task 1, all dev/testing in container
- Persistent container scheduling: APScheduler replaces host-side launchd/cron
- SQLite WAL mode: Prevents database locks from concurrent access
- Human-in-the-loop: Cover letters generate to markdown, user reviews before PDF render
- All LLM tests mocked: No real API calls in test suite

Dependencies: Tasks 1-3 must be sequential. Tasks 4-5 depend on 1-3. Tasks 6-9 depend on 2-5. Task 10 depends on 4. Tasks 11-12 depend on all prior. Tasks 13-15 depend on 4. Tasks 16-18 are independent of each other. Tasks 19-26 can mostly be parallelized.
