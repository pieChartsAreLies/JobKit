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
    assert "trk" not in jr.canonical_id
    assert "ref" not in jr.canonical_id
