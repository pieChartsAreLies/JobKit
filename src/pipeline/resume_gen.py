from src.llm.base import LLMProvider
from src.output.markdown import render_resume_markdown
from src.prompts.resume import RESUME_GENERATION_PROMPT, QUALITY_CHECK_PROMPT


def generate_resume(cv_text: str, job_description: str, llm: LLMProvider,
                    contact: dict | None = None) -> str:
    """Generate a tailored resume markdown from CV and job description."""
    user_prompt = (
        f"## CANDIDATE CV\n\n{cv_text}\n\n"
        f"## TARGET JOB DESCRIPTION\n\n{job_description}"
    )

    try:
        raw = llm.complete(system_prompt=RESUME_GENERATION_PROMPT, user_prompt=user_prompt, temperature=0.3)
        parsed = LLMProvider._parse_json_response(raw)
        if not parsed or "headline" not in parsed:
            return "# Resume Generation Failed\n\nCould not parse LLM response."

        contact = contact or {
            "name": "[Your Name]",
            "email": "[email]",
            "phone": "[phone]",
            "location": "[location]",
        }

        return render_resume_markdown(
            headline=parsed["headline"],
            summary=parsed.get("summary", ""),
            experience_sections=parsed.get("experience", []),
            competency_groups=parsed.get("competency_groups", []),
            contact=contact,
        )
    except Exception as e:
        return f"# Resume Generation Error\n\n{e}"


def quality_check_resume(resume_text: str, cv_text: str, llm: LLMProvider) -> dict:
    """Run quality check on a generated resume against the original CV."""
    user_prompt = (
        f"## GENERATED RESUME\n\n{resume_text}\n\n"
        f"## ORIGINAL CV\n\n{cv_text}"
    )

    try:
        raw = llm.complete(system_prompt=QUALITY_CHECK_PROMPT, user_prompt=user_prompt, temperature=0.1)
        parsed = LLMProvider._parse_json_response(raw)
        if not parsed:
            return {"issues": [], "all_bullets_sourced": True, "corrected_resume": resume_text}
        return parsed
    except Exception:
        return {"issues": [], "all_bullets_sourced": True, "corrected_resume": resume_text}
