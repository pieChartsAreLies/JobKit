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
    assert isinstance(rubric, Rubric)
    assert len(rubric.archetypes) > 0
