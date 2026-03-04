import re
from datetime import date
from src.profile.models import JobResult, ScoredJob

UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*]')
EXCESS_BLANKS = re.compile(r'\n\s*\n(\s*\n)+')


def _collapse_blanks(text: str) -> str:
    """Collapse whitespace-only lines and consecutive blank lines into a single blank line."""
    return EXCESS_BLANKS.sub('\n\n', text).strip()


def company_note_filename(company: str, title: str) -> str:
    safe_company = UNSAFE_CHARS.sub("", company).strip()
    safe_title = UNSAFE_CHARS.sub("", title).strip()
    return f"{safe_company} - {safe_title}.md"


def render_company_note(job: JobResult, scored: ScoredJob) -> str:
    today = date.today().isoformat()
    fname = company_note_filename(job.company, job.title)
    resume_hint = ""
    if scored.score >= 7:
        resume_hint = f"""
> [!tip] Interested? Generate a tailored resume:
> ```
> docker run -it -v ~/jobkit-data:/data jobkit resume "/data/output/companies/{fname}"
> ```

"""
    return f"""---
company: "{job.company}"
type: Job Post
role: "{job.title}"
score: {scored.score}
recommendation: {scored.recommendation}
date_discovered: {today}
applied: false
date_applied:
rejection: false
declined: false
ghosted: false
joburl: {job.job_url}
location: "{job.location}"
salary_range: "{scored.salary_range}"
reports_to: "{scored.reports_to}"
team_size: "{scored.team_size}"
tech_stack: "{scored.tech_stack}"
---
{resume_hint}
##### AI Summary
Score: {scored.score}/10 | Archetype: {scored.archetype}

{scored.summary}

##### Job Description
{_collapse_blanks(job.description)}
"""


def render_resume_markdown(headline: str, summary: str, experience_sections: list[dict],
                           competency_groups: list[dict], contact: dict) -> str:
    lines = []
    lines.append(f"# {contact.get('name', '[Your Name]')}")
    lines.append(f"{contact.get('location', '')} | {contact.get('email', '')} | {contact.get('phone', '')}")
    lines.append("")
    lines.append(f"## {headline}")
    lines.append("")
    lines.append(summary)
    lines.append("")
    lines.append("## Core Competencies")
    for group in competency_groups:
        lines.append(f"**{group['label']}:** {' | '.join(group['items'])}")
    lines.append("")
    lines.append("## Experience")
    for section in experience_sections:
        lines.append(f"### {section['company']} | {section['title']}")
        lines.append(f"*{section.get('dates', '')}* | {section.get('location', '')}")
        lines.append("")
        for bullet in section.get("bullets", []):
            lines.append(f"- {bullet}")
        lines.append("")
    return "\n".join(lines)
