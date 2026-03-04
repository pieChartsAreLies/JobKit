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

def test_render_company_note_resume_hint_high_score():
    job = JobResult(title="Director of Data", company="Acme Corp",
                    job_url="https://example.com/1", description="Lead data team...")
    scored = ScoredJob(score=8, archetype="Data Leader",
                       recommendation="APPLY", summary="Strong match.")
    note = render_company_note(job, scored)
    assert "Generate a tailored resume" in note
    assert "jobkit resume" in note

def test_render_company_note_no_resume_hint_low_score():
    job = JobResult(title="Analyst", company="Small Co",
                    job_url="https://example.com/2", description="Analyze data...")
    scored = ScoredJob(score=5, archetype="IC Analyst",
                       recommendation="CONSIDER", summary="OK fit.")
    note = render_company_note(job, scored)
    assert "Generate a tailored resume" not in note

def test_render_company_note_filename():
    from src.output.markdown import company_note_filename
    assert company_note_filename("Acme Corp", "Director of Data") == "Acme Corp - Director of Data.md"

def test_render_company_note_filename_sanitizes():
    from src.output.markdown import company_note_filename
    name = company_note_filename('Bad/Co: "Test"', "VP<Data>")
    assert "/" not in name
    assert ":" not in name
    assert '"' not in name
