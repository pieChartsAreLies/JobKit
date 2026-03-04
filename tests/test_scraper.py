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
    assert all(c["country"] == "United States" for c in configs)

def test_build_search_configs_non_us():
    prefs = Preferences(
        target_titles=["UX Design Manager"],
        location_preference="any",
        country="Germany",
    )
    configs = build_search_configs(prefs)
    assert configs[0]["location"] == "Germany"
    assert configs[0]["country"] == "Germany"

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
