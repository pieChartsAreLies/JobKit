import json
from unittest.mock import MagicMock
from src.pipeline.cover_letter_gen import generate_cover_letter


def test_generate_cover_letter_returns_markdown():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = json.dumps({
        "subject_line": "Application: Director of Data Analytics",
        "greeting": "Dear Hiring Manager,",
        "opening": "Your data transformation initiative at Acme Corp caught my attention.",
        "body": "In my recent role leading a 30-person data organization, I built the kind of analytics platform your job description outlines.",
        "closing": "I'd welcome a conversation about how my experience building data teams aligns with your needs.",
        "sign_off": "Best regards,"
    })
    result = generate_cover_letter(
        cv_text="15 years data leadership...",
        job_description="Director of Data at Acme...",
        scoring_summary="Score 8/10. Strong match for Data Strategy Leader archetype.",
        llm=mock_llm,
    )
    assert "Acme Corp" in result
    assert "Dear Hiring Manager" in result


def test_generate_cover_letter_handles_failure():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "not json"
    result = generate_cover_letter(
        cv_text="cv", job_description="jd", scoring_summary="summary", llm=mock_llm
    )
    assert "Error" in result or "Failed" in result


def test_generate_cover_letter_no_banned_words():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = json.dumps({
        "subject_line": "Application",
        "greeting": "Dear Hiring Manager,",
        "opening": "Your role is interesting.",
        "body": "I have relevant experience.",
        "closing": "Let's talk.",
        "sign_off": "Best,"
    })
    result = generate_cover_letter(
        cv_text="cv", job_description="jd", scoring_summary="summary", llm=mock_llm
    )
    # Should not contain banned words
    for word in ["leverage", "synergy", "passionate", "cutting-edge"]:
        assert word not in result.lower()
