import sys
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from rich.console import Console
from src.config import Config

console = Console()

def run_scan(cfg: Config):
    """Execute a single scan cycle."""
    from src.pipeline.scraper import scrape_jobs
    from src.pipeline.dedup import JobDB
    from src.pipeline.filter import matches_title_filter
    from src.pipeline.scorer import score_job
    from src.pipeline.queue import RateLimitedQueue
    from src.output.markdown import render_company_note, company_note_filename
    from src.profile.models import Preferences, Rubric
    from src.llm.base import get_provider

    user_config = cfg.load_config()
    prefs = Preferences.model_validate_json((cfg.profile_dir / "preferences.json").read_text())
    rubric = Rubric.model_validate_json((cfg.profile_dir / "rubric.json").read_text())
    cv_summary = user_config.get("cv_summary", "")
    llm = get_provider(user_config["llm_provider"], api_key=user_config.get("api_key", ""),
                       **user_config.get("llm_options", {}))

    db = JobDB(cfg.db_dir / "jobkit.db")

    console.print(f"[bold]Scan starting...[/bold]")
    all_jobs = scrape_jobs(prefs)
    new_jobs = db.filter_new(all_jobs)
    filtered = [j for j in new_jobs if matches_title_filter(j.title, rubric)]

    if not filtered:
        console.print(f"No new jobs. Found {len(all_jobs)}, {len(new_jobs)} new, 0 after filter.")
        db.log_run(len(all_jobs), len(new_jobs), 0)
        db.close()
        return

    queue = RateLimitedQueue(requests_per_minute=user_config.get("rpm", 10))

    def score_fn(job):
        return (job, score_job(job, rubric, cv_summary, llm))

    results = queue.process_batch(filtered, score_fn, progress=True)

    scored_count = 0
    for item in results:
        if item is None:
            continue
        job, scored = item
        db.insert_job(job, scored)
        if scored.score >= 4:
            note = render_company_note(job, scored)
            filename = company_note_filename(job.company, job.title)
            (cfg.companies_dir / filename).write_text(note)
            scored_count += 1

    db.log_run(len(all_jobs), len(new_jobs), scored_count)
    db.close()
    console.print(f"[green]Scan complete. {scored_count} new notes.[/green]")


def start_scheduler(cfg: Config, hours: int = 12):
    """Run job scans on an interval inside the container."""
    scheduler = BlockingScheduler()
    scheduler.add_job(
        run_scan, IntervalTrigger(hours=hours), args=[cfg],
        id="job_scan", name="Job Board Scan",
        max_instances=1, coalesce=True,
    )
    console.print(f"[bold]Scheduler started. Scanning every {hours} hours.[/bold]")
    console.print("Press Ctrl+C to stop.")

    # Run once immediately
    run_scan(cfg)

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        console.print("\nScheduler stopped.")
        scheduler.shutdown()
