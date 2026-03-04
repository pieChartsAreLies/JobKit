import math
import time
import sys
from jobspy import scrape_jobs as jobspy_scrape
from src.profile.models import Preferences, JobResult

COUNTRY_TO_INDEED = {
    "United States": "USA", "United Kingdom": "UK", "Germany": "Germany",
    "France": "France", "Netherlands": "Netherlands", "Spain": "Spain",
    "Italy": "Italy", "Sweden": "Sweden", "Ireland": "Ireland",
    "Canada": "Canada", "Australia": "Australia", "India": "India",
}

def build_search_configs(prefs: Preferences) -> list[dict]:
    configs = []
    country = prefs.country or "United States"
    if prefs.location_preference in ("hybrid", "onsite") and prefs.geographic_preferences:
        location = ", ".join(prefs.geographic_preferences)
    else:
        location = country
    for title in prefs.target_titles:
        configs.append({
            "search_term": title,
            "location": location,
            "sites": prefs.sites,
            "country": country,
        })
    return configs

def scrape_jobs(prefs: Preferences) -> list[JobResult]:
    configs = build_search_configs(prefs)
    all_results: list[JobResult] = []
    seen_ids: set[str] = set()

    for cfg in configs:
        try:
            country = cfg.get("country", "United States")
            kwargs = {
                "site_name": cfg["sites"],
                "search_term": cfg["search_term"],
                "location": cfg["location"],
                "job_type": "fulltime",
                "results_wanted": 25,
                "hours_old": prefs.hours_old,
                "country_indeed": COUNTRY_TO_INDEED.get(country, country),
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

        time.sleep(2)

    return all_results
