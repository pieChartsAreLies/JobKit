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
