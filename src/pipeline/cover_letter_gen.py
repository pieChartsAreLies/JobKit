from src.llm.base import LLMProvider
from src.prompts.cover_letter import COVER_LETTER_PROMPT


def generate_cover_letter(cv_text: str, job_description: str,
                          scoring_summary: str, llm: LLMProvider,
                          contact: dict | None = None) -> str:
    """Generate a cover letter as markdown. User reviews before PDF."""
    user_prompt = (
        f"## CANDIDATE BACKGROUND\n\n{cv_text}\n\n"
        f"## TARGET JOB\n\n{job_description}\n\n"
        f"## AI SCORING ANALYSIS\n\n{scoring_summary}"
    )

    try:
        raw = llm.complete(system_prompt=COVER_LETTER_PROMPT, user_prompt=user_prompt, temperature=0.4)
        parsed = LLMProvider._parse_json_response(raw)
        if not parsed or "opening" not in parsed:
            return "# Cover Letter Generation Failed\n\nCould not parse LLM response."

        name = (contact or {}).get("name", "[Your Name]")
        email = (contact or {}).get("email", "[your.email@example.com]")
        phone = (contact or {}).get("phone", "[phone]")

        lines = []
        if parsed.get("subject_line"):
            lines.append(f"**Subject:** {parsed['subject_line']}")
            lines.append("")
        lines.append(parsed.get("greeting", "Dear Hiring Manager,"))
        lines.append("")
        lines.append(parsed.get("opening", ""))
        lines.append("")
        lines.append(parsed.get("body", ""))
        lines.append("")
        lines.append(parsed.get("closing", ""))
        lines.append("")
        lines.append(parsed.get("sign_off", "Best regards,"))
        lines.append(name)
        lines.append(email)
        lines.append(phone)

        return "\n".join(lines)
    except Exception as e:
        return f"# Cover Letter Generation Error\n\n{e}"
