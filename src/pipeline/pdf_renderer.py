"""PDF rendering via WeasyPrint.

Converts markdown text to styled PDF documents using
WeasyPrint for rendering and the markdown library for
HTML conversion.
"""

from pathlib import Path

import markdown
from weasyprint import HTML


TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"


def markdown_to_pdf(
    md_text: str,
    output_path: Path,
    css_path: Path | None = None,
) -> None:
    """Convert markdown text to a styled PDF file.

    Args:
        md_text: Markdown-formatted string to render.
        output_path: Destination path for the PDF file.
        css_path: Optional path to a CSS stylesheet. If None,
            falls back to templates/resume.css when available.
    """
    html_content = markdown.markdown(md_text, extensions=["tables"])
    full_html = f"<html><body>{html_content}</body></html>"

    stylesheets: list[str] = []
    if css_path and css_path.exists():
        stylesheets.append(str(css_path))
    elif (TEMPLATES_DIR / "resume.css").exists():
        stylesheets.append(str(TEMPLATES_DIR / "resume.css"))

    HTML(string=full_html).write_pdf(
        str(output_path), stylesheets=stylesheets
    )
