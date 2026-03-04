import shutil
from pathlib import Path
from rich.console import Console

console = Console()

VAULT_TEMPLATE_DIR = Path(__file__).parent.parent.parent / "obsidian-vault"


def setup_obsidian_vault(vault_path: Path, output_dir: Path):
    """Create an Obsidian vault structure linked to jobkit output."""
    vault_path.mkdir(parents=True, exist_ok=True)

    # Copy template files
    if VAULT_TEMPLATE_DIR.exists():
        for item in VAULT_TEMPLATE_DIR.rglob("*"):
            if item.is_file():
                rel = item.relative_to(VAULT_TEMPLATE_DIR)
                dest = vault_path / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    shutil.copy2(item, dest)

    # Create Companies directory (symlink or copy)
    companies_link = vault_path / "Companies"
    companies_source = output_dir / "companies"
    if not companies_link.exists() and companies_source.exists():
        try:
            companies_link.symlink_to(companies_source)
        except OSError:
            # Windows or permission issues - copy instead
            shutil.copytree(companies_source, companies_link, dirs_exist_ok=True)

    # Create Resumes directory
    resumes_link = vault_path / "Resumes"
    resumes_source = output_dir / "resumes"
    if not resumes_link.exists() and resumes_source.exists():
        try:
            resumes_link.symlink_to(resumes_source)
        except OSError:
            shutil.copytree(resumes_source, resumes_link, dirs_exist_ok=True)

    # Create Cover Letters directory
    cl_link = vault_path / "Cover Letters"
    cl_source = output_dir / "cover_letters"
    if not cl_link.exists() and cl_source.exists():
        try:
            cl_link.symlink_to(cl_source)
        except OSError:
            shutil.copytree(cl_source, cl_link, dirs_exist_ok=True)

    console.print(f"[bold green]Obsidian vault created![/bold green]")
    console.print(f"\n[bold]To open it:[/bold]")
    console.print(f"  1. Open Obsidian")
    console.print(f"  2. Click 'Open folder as vault'")
    console.print(f"  3. Select: [cyan]~/jobkit-data/obsidian-vault/[/cyan]")
    console.print(f"\n[bold]What you'll get:[/bold]")
    console.print(f"  Dashboard.md        — live table of all scored roles, sorted by score")
    console.print(f"  Companies/          — one note per role (linked from your scan results)")
    console.print(f"  Resumes/            — generated resumes land here automatically")
    console.print(f"  Cover Letters/      — same for cover letters")
    console.print(f"\n[dim]Requires the Dataview community plugin for the dashboard tables.[/dim]")
