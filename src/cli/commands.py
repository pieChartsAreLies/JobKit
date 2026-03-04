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

    from src.pipeline.runner import run_pipeline
    scored_count = run_pipeline(cfg)

    console.print(f"\n[bold green]Done! {scored_count} company notes scored and saved.[/bold green]")
    console.print(f"\n[bold]Your results:[/bold]")
    console.print(f"  ~/jobkit-data/output/companies/    [dim]# scored job notes[/dim]")

    # Show top scores
    from src.pipeline.dedup import JobDB
    with JobDB(cfg.db_dir / "jobkit.db") as db:
        dist = db.score_distribution()
        high_scores = sum(v for k, v in dist.items() if k >= 7)
        if high_scores:
            console.print(f"\n  [green]{high_scores} roles scored 7+[/green] — worth a closer look.")

    # Suggest Obsidian if not set up yet
    vault_marker = cfg.data_dir / "obsidian-vault" / "Dashboard.md"
    if not vault_marker.exists():
        console.print(f"\n[bold]Want a better way to manage these?[/bold]")
        console.print(f"  jobkit has an Obsidian integration that gives you a live dashboard,")
        console.print(f"  apply/reject tracking, and weekly recaps — all from your company notes.")
        console.print(f"\n  Set it up with:")
        console.print(f"  docker run -it -v ~/jobkit-data:/data jobkit obsidian-setup")
        console.print(f"\n  Then open ~/jobkit-data/obsidian-vault/ as a vault in Obsidian.")
        console.print(f"  [dim](Requires Obsidian with the Dataview plugin installed.)[/dim]")

@app.command()
def status():
    """Show pipeline status and recent activity."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[yellow]jobkit is not set up yet. Run 'jobkit setup' first.[/yellow]")
        raise typer.Exit(0)

    from src.pipeline.dedup import JobDB
    with JobDB(cfg.db_dir / "jobkit.db") as db:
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
def resume(company_note: str = typer.Argument(help="Path to company note markdown file")):
    """Generate a tailored resume for a specific role."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[red]Run 'jobkit setup' first.[/red]")
        raise typer.Exit(1)

    from src.pipeline.resume_gen import generate_resume, quality_check_resume
    from src.llm.base import get_provider

    note_path = Path(company_note)
    if not note_path.exists():
        console.print(f"[red]Company note not found: {note_path}[/red]")
        raise typer.Exit(1)

    user_config = cfg.load_config()
    api_key = cfg.get_api_key()
    llm = get_provider(user_config["llm_provider"], api_key=api_key,
                       **user_config.get("llm_options", {}))

    cv_text = (cfg.profile_dir / "cv.md").read_text()
    jd_text = note_path.read_text()
    contact = user_config.get("contact", {})

    console.print("Generating resume...", style="bold")
    resume_md = generate_resume(cv_text, jd_text, llm, contact=contact)

    cfg.resumes_dir.mkdir(parents=True, exist_ok=True)
    output_name = note_path.stem + " - Resume.md"
    output_path = cfg.resumes_dir / output_name
    output_path.write_text(resume_md)
    console.print(f"Resume written to {output_path}", style="green")

    console.print("Running quality check...", style="bold")
    qc = quality_check_resume(resume_md, cv_text, llm)
    issues = qc.get("issues", [])
    if issues:
        console.print(f"[yellow]Quality check found {len(issues)} issue(s):[/yellow]")
        for issue in issues:
            console.print(f"  - {issue.get('detail', issue)}")
        corrected = qc.get("corrected_resume")
        if corrected and corrected != resume_md:
            corrected_path = cfg.resumes_dir / (note_path.stem + " - Resume (corrected).md")
            corrected_path.write_text(corrected)
            console.print(f"Corrected version written to {corrected_path}", style="green")
    else:
        console.print("Quality check passed.", style="green")

@app.command()
def cover_letter(company_note: str = typer.Argument(help="Path to company note markdown file")):
    """Generate an outreach email for a specific role."""
    cfg = get_config()
    if not cfg.is_setup_complete:
        console.print("[red]Run 'jobkit setup' first.[/red]")
        raise typer.Exit(1)

    from src.pipeline.cover_letter_gen import generate_cover_letter
    from src.llm.base import get_provider

    note_path = Path(company_note)
    if not note_path.exists():
        console.print(f"[red]Company note not found: {note_path}[/red]")
        raise typer.Exit(1)

    user_config = cfg.load_config()
    api_key = cfg.get_api_key()
    llm = get_provider(user_config["llm_provider"], api_key=api_key,
                       **user_config.get("llm_options", {}))

    cv_text = (cfg.profile_dir / "cv.md").read_text()
    jd_text = note_path.read_text()
    contact = user_config.get("contact", {})

    # Extract scoring summary from the note if available (between AI Summary markers)
    scoring_summary = ""
    if "##### AI Summary" in jd_text:
        parts = jd_text.split("##### AI Summary")
        if len(parts) > 1:
            summary_section = parts[1].split("##### ")[0] if "##### " in parts[1] else parts[1]
            scoring_summary = summary_section.strip()

    console.print("Generating cover letter...", style="bold")
    letter_md = generate_cover_letter(cv_text, jd_text, scoring_summary, llm, contact=contact)

    cfg.cover_letters_dir.mkdir(parents=True, exist_ok=True)
    output_name = note_path.stem + " - Cover Letter.md"
    output_path = cfg.cover_letters_dir / output_name
    output_path.write_text(letter_md)
    console.print(f"Cover letter written to {output_path}", style="green")

@app.command()
def render(
    markdown_file: str = typer.Argument(help="Path to markdown file to render as PDF"),
    output: str = typer.Option(None, "--output", "-o", help="Output PDF path (default: same name with .pdf)"),
    css: str = typer.Option(None, "--css", help="Path to CSS stylesheet"),
):
    """Render a markdown file to PDF."""
    from src.pipeline.pdf_renderer import markdown_to_pdf

    md_path = Path(markdown_file)
    if not md_path.exists():
        console.print(f"[red]File not found: {md_path}[/red]")
        raise typer.Exit(1)

    if output:
        pdf_path = Path(output)
    else:
        pdf_path = md_path.with_suffix(".pdf")

    css_path = Path(css) if css else None

    console.print(f"Rendering {md_path} to PDF...", style="bold")
    md_text = md_path.read_text()
    markdown_to_pdf(md_text, pdf_path, css_path=css_path)
    console.print(f"PDF written to {pdf_path}", style="green")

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
