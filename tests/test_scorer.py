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
    long_desc = "word " * 5000
    job = JobResult(title="Test", company="Test",
                    job_url="https://x.com/1", description=long_desc)
    score_job(job, make_rubric(), "cv", mock_llm)
    call_args = mock_llm.complete.call_args
    user_prompt = call_args[1].get("user_prompt") or call_args[0][1]
    word_count = len(user_prompt.split())
    assert word_count < 4000
