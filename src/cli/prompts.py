from rich.console import Console
from rich.panel import Panel

console = Console()


def guidance(title: str, text: str):
    console.print(Panel(text, title=title, border_style="blue"))


def collect_paste(description: str, min_length: int = 50) -> str:
    """Collect multi-line pasted text from the user.

    User pastes content and types DONE on its own line to finish.
    """
    console.print(f"\n[bold]{description}[/bold]")
    console.print("[dim]Paste your content below, then type DONE on its own line when finished.[/dim]\n")

    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip().upper() == "DONE":
            break
        lines.append(line)

    text = "\n".join(lines).strip()

    if len(text) < min_length:
        console.print("[yellow]Warning: That seems very short. Better input = better results.[/yellow]")
        if input("Continue anyway? (y/n): ").lower() != "y":
            return ""
    return text
