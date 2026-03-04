import sys
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from rich.console import Console
from src.config import Config

console = Console()

def run_scan(cfg: Config):
    """Execute a single scan cycle."""
    from src.pipeline.runner import run_pipeline

    console.print("[bold]Scan starting...[/bold]")
    scored_count = run_pipeline(cfg)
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
