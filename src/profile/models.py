from pydantic import BaseModel, computed_field
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

TRACKING_PARAMS = {"trk", "ref", "refId", "trackingId", "utm_source", "utm_medium",
                   "utm_campaign", "utm_content", "utm_term", "fbclid", "gclid",
                   "currentJobId", "eBP", "position", "pageNum"}

class Preferences(BaseModel):
    target_titles: list[str]
    min_salary: int | None = None
    location_preference: str = "any"
    geographic_preferences: list[str] = []
    country: str = "United States"
    industries_include: list[str] = []
    industries_exclude: list[str] = []
    deal_breakers: list[str] = []
    sites: list[str] = ["indeed", "linkedin", "zip_recruiter"]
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
    recommendation: str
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
