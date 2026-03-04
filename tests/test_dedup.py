from src.pipeline.dedup import JobDB
from src.profile.models import JobResult, ScoredJob

def test_init_creates_tables(config):
    db = JobDB(config.db_dir / "jobkit.db")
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
