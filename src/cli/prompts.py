from rich.console import Console
from rich.panel import Panel

console = Console()


def guidance(title: str, text: str):
    console.print(Panel(text, title=title, border_style="blue"))


def wait_for_file(path, description: str):
    console.print(f"\n[bold]Open this file in any text editor:[/bold]")
    console.print(f"  [cyan]{path}[/cyan]")
    console.print(f"\n{description}")
    input("\nPress Enter when you're done editing... ")
    if not path.exists() or path.stat().st_size < 50:
        console.print("[yellow]Warning: File appears empty or very short. Better input = better results.[/yellow]")
        if input("Continue anyway? (y/n): ").lower() != "y":
            return False
    return True
