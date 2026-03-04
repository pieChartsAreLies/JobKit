import os
import json
import typer
from pathlib import Path
from rich.console import Console
from rich.table import Table
from src.config import Config

app = typer.Typer(name="jobkit", help="Automated job search toolkit")
console = Console()

def get_config() -> Config:
    data_dir = os.environ.get("JOBKIT_DATA_DIR")
    return Config(data_dir=Path(data_dir) if data_dir else None)

@app.command()
def setup():
    """Interactive onboarding wizard."""
    from src.cli.setup_wizard import run_wizard
    cfg = get_config()
    cfg.ensure_dirs()
    run_wizard(cfg)

@app.command()
def run():
    """Run a one-time job scan: scrape, score, and output company notes."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[red]jobkit is not set up yet. Run 'jobkit setup' first.[/red]")
        raise typer.Exit(1)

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
        db.close()
        return

    console.print(f"Scoring {len(filtered)} jobs...", style="bold")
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

    console.print(f"\nDone! {scored_count} company notes written to {cfg.companies_dir}", style="bold green")

@app.command()
def status():
    """Show pipeline status and recent activity."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[yellow]jobkit is not set up yet. Run 'jobkit setup' first.[/yellow]")
        raise typer.Exit(0)

    from src.pipeline.dedup import JobDB
    db = JobDB(cfg.db_dir / "jobkit.db")

    last = db.last_run()
    if last:
        console.print(f"Last run: {last['run_date']}")
        console.print(f"  Jobs found: {last['jobs_found']} | New: {last['jobs_new']} | Scored: {last['jobs_scored']}")
    else:
        console.print("No runs yet. Use 'jobkit run' to start scanning.")

    dist = db.score_distribution()
    if dist:
        table = Table(title="Score Distribution")
        table.add_column("Score", style="cyan")
        table.add_column("Count", style="green")
        for score in sorted(dist.keys()):
            table.add_row(str(score), str(dist[score]))
        console.print(table)

    db.close()

@app.command()
def schedule(hours: int = typer.Option(12, help="Hours between scans")):
    """Start persistent scanning on a schedule."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[red]Run 'jobkit setup' first.[/red]")
        raise typer.Exit(1)
    from src.cli.scheduler import start_scheduler
    start_scheduler(cfg, hours=hours)

@app.command()
def resume(company_role: str):
    """Generate a tailored resume for a specific role."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[red]Run 'jobkit setup' first.[/red]")
        raise typer.Exit(1)
    console.print(f"Resume generation for '{company_role}' - coming soon")

@app.command()
def cover_letter(company_role: str):
    """Generate an outreach email for a specific role."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[red]Run 'jobkit setup' first.[/red]")
        raise typer.Exit(1)
    console.print(f"Cover letter for '{company_role}' - coming soon")

@app.command()
def config():
    """View or edit configuration."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[yellow]Not set up yet.[/yellow]")
        return
    data = cfg.load_config()
    console.print_json(json.dumps({k: v for k, v in data.items() if k != "api_key"}, indent=2))

@app.command()
def reset():
    """Wipe profile and start over."""
    cfg = get_config()
    if typer.confirm("This will delete your profile, rubric, and all settings. Continue?"):
        import shutil
        if cfg.profile_dir.exists():
            shutil.rmtree(cfg.profile_dir)
        console.print("Profile reset. Run 'jobkit setup' to start over.", style="green")

@app.command()
def obsidian_setup(
    vault_path: Path = typer.Option(None, help="Path where the Obsidian vault will be created"),
):
    """Create an Obsidian vault linked to jobkit output."""
    from src.output.obsidian import setup_obsidian_vault

    cfg = get_config()
    if vault_path is None:
        vault_path = cfg.data_dir / "obsidian-vault"
    setup_obsidian_vault(vault_path, cfg.output_dir)

if __name__ == "__main__":
    app()
