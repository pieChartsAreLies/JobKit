import os
import shutil
from pathlib import Path
from rich.console import Console

console = Console()

VAULT_TEMPLATE_DIR = Path(__file__).parent.parent.parent / "obsidian-vault"

# Symlink mappings: (vault folder name, output subdirectory)
_LINKS = [
    ("Companies", "companies"),
    ("Resumes", "resumes"),
    ("Cover Letters", "cover_letters"),
]


def _relative_symlink(link_path: Path, target_path: Path):
    """Create a relative symlink so it works on both Docker and host."""
    rel = os.path.relpath(target_path, link_path.parent)
    link_path.symlink_to(rel)


def setup_obsidian_vault(vault_path: Path, output_dir: Path):
    """Create an Obsidian vault structure linked to jobkit output."""
    vault_path.mkdir(parents=True, exist_ok=True)

    # Copy template files (Dashboard, Weekly Recap, etc.)
    if VAULT_TEMPLATE_DIR.exists():
        for item in VAULT_TEMPLATE_DIR.rglob("*"):
            if item.is_file():
                rel = item.relative_to(VAULT_TEMPLATE_DIR)
                dest = vault_path / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    shutil.copy2(item, dest)

    # Create symlinks from vault folders to output directories
    for folder_name, output_subdir in _LINKS:
        link_path = vault_path / folder_name
        target_path = output_dir / output_subdir

        # Ensure the output directory exists
        target_path.mkdir(parents=True, exist_ok=True)

        # Remove broken symlinks from previous setup
        if link_path.is_symlink() and not link_path.resolve().exists():
            link_path.unlink()

        if not link_path.exists():
            try:
                _relative_symlink(link_path, target_path)
            except OSError:
                shutil.copytree(target_path, link_path, dirs_exist_ok=True)

    console.print(f"[bold green]Obsidian vault created![/bold green]")
    console.print(f"\n[bold]Step 1: Open the vault[/bold]")
    console.print(f"  1. Open Obsidian (download at https://obsidian.md if you don't have it)")
    console.print(f"  2. Click 'Open folder as vault'")
    console.print(f"  3. Select: [cyan]~/jobkit-data/obsidian-vault/[/cyan]")
    console.print(f"\n[bold]Step 2: Install the Dataview plugin (required for the dashboard)[/bold]")
    console.print(f"  1. In Obsidian, go to Settings (gear icon, bottom-left)")
    console.print(f"  2. Click 'Community plugins' in the left sidebar")
    console.print(f"  3. Click 'Turn on community plugins' if prompted")
    console.print(f"  4. Click 'Browse', search for 'Dataview', click Install, then Enable")
    console.print(f"  5. Close Settings and open Dashboard.md")
    console.print(f"\n[bold]What you'll see:[/bold]")
    console.print(f"  Dashboard.md        — live tables of all scored roles, sorted by score")
    console.print(f"  Companies/          — one note per role (your scan results)")
    console.print(f"  Resumes/            — generated resumes land here automatically")
    console.print(f"  Cover Letters/      — same for cover letters")
