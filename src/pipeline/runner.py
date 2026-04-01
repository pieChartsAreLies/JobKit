"""Shared pipeline logic for scrape -> dedup -> filter -> score -> write."""

from rich.console import Console
from src.config import Config

console = Console()


def run_pipeline(cfg: Config) -> int:
    """Run the full job scan pipeline and return the number of scored notes written.

    Returns:
        Number of company notes written (score >= threshold).
    """
    from src.pipeline.scraper import scrape_jobs
    from src.pipeline.dedup import JobDB
    from src.pipeline.filter import matches_title_filter
    from src.pipeline.enricher import enrich_descriptions
    from src.pipeline.scorer import score_job
    from src.pipeline.queue import RateLimitedQueue
    from src.output.markdown import render_company_note, company_note_filename
    from src.profile.models import Preferences, Rubric
    from src.llm.base import get_provider

    user_config = cfg.load_config()
    prefs = Preferences.model_validate_json((cfg.profile_dir / "preferences.json").read_text())
    rubric = Rubric.model_validate_json((cfg.profile_dir / "rubric.json").read_text())
    cv_summary = user_config.get("cv_summary", "")
    api_key = cfg.get_api_key()
    llm = get_provider(user_config["llm_provider"], api_key=api_key,
                       **user_config.get("llm_options", {}))

    score_threshold = user_config.get("score_threshold", 4)
    rpm = user_config.get("rpm", 10)

    with JobDB(cfg.db_dir / "jobkit.db") as db:
        console.print("Scanning job boards...", style="bold")
        all_jobs = scrape_jobs(prefs)
        console.print(f"  Found {len(all_jobs)} total results")

        new_jobs = db.filter_new(all_jobs)
        console.print(f"  {len(new_jobs)} new (after dedup)")

        filtered = [j for j in new_jobs if matches_title_filter(j.title, rubric)]
        console.print(f"  {len(filtered)} match title filter")

        if not filtered:
            console.print("No new matching jobs found.", style="yellow")
            db.log_run(len(all_jobs), len(new_jobs), 0)
            return 0

        enrich_result = enrich_descriptions(filtered, proxy=prefs.proxy)
        if enrich_result.enriched or enrich_result.failed:
            console.print(
                f"  Enriched {enrich_result.enriched}/{enrich_result.enriched + enrich_result.failed} "
                f"Indeed jobs with missing descriptions"
                + (f" ({enrich_result.failed} failed)" if enrich_result.failed else ""),
            )

        console.print(f"Scoring {len(filtered)} jobs...", style="bold")
        queue = RateLimitedQueue(requests_per_minute=rpm)

        def score_fn(job):
            return (job, score_job(job, rubric, cv_summary, llm))

        results = queue.process_batch(filtered, score_fn, progress=True)

        scored_count = 0
        for item in results:
            if item is None:
                continue
            job, scored = item
            db.insert_job(job, scored)
            if scored.score >= score_threshold:
                note = render_company_note(job, scored)
                filename = company_note_filename(job.company, job.title)
                dest = cfg.companies_dir / filename
                if dest.exists():
                    console.print(f"  Skipping [cyan]{filename}[/] (note already exists)", style="yellow")
                else:
                    dest.write_text(note)
                    scored_count += 1

        db.log_run(len(all_jobs), len(new_jobs), scored_count)

    return scored_count
