from src.llm.base import LLMProvider
from src.profile.models import JobResult, Rubric, ScoredJob
from src.prompts.scoring import SCORING_SYSTEM_PROMPT_TEMPLATE

MAX_DESCRIPTION_WORDS = 3000


def _truncate_description(desc: str) -> str:
    words = desc.split()
    if len(words) <= MAX_DESCRIPTION_WORDS:
        return desc
    return " ".join(words[:MAX_DESCRIPTION_WORDS]) + "\n\n[Description truncated]"


def build_scoring_prompt(rubric: Rubric, cv_summary: str) -> str:
    archetype_rows = []
    for a in rubric.archetypes:
        archetype_rows.append(
            f"| **{a.name}** | {a.description} | {a.score_range[0]}-{a.score_range[1]} | {a.fit_assessment} |"
        )
    archetype_table = (
        "| Archetype | Description | Score Range | Fit |\n|---|---|---|---|\n"
        + "\n".join(archetype_rows)
    )

    penalty_rows = []
    for p in rubric.penalties:
        penalty_rows.append(f"| {p['name']} | {p['points']} | {p['condition']} |")
    penalty_table = (
        "| Penalty | Points | When to Apply |\n|---|---|---|\n"
        + "\n".join(penalty_rows)
    )

    boost_rows = []
    for b in rubric.boosts:
        boost_rows.append(f"| {b['name']} | +{b['points']} | {b['condition']} |")
    boost_table = (
        "| Boost | Points | When to Apply |\n|---|---|---|\n"
        + "\n".join(boost_rows)
    )

    return SCORING_SYSTEM_PROMPT_TEMPLATE.format(
        cv_summary=cv_summary,
        archetype_table=archetype_table,
        penalty_table=penalty_table,
        boost_table=boost_table,
    )


def score_job(
    job: JobResult, rubric: Rubric, cv_summary: str, llm: LLMProvider
) -> ScoredJob:
    system_prompt = build_scoring_prompt(rubric, cv_summary)
    user_prompt = (
        f"Evaluate this job posting:\n\n"
        f"Title: {job.title}\nCompany: {job.company}\nLocation: {job.location}\n\n"
        f"Full Job Description:\n{_truncate_description(job.description)}"
    )

    try:
        raw = llm.complete(system_prompt=system_prompt, user_prompt=user_prompt)
        parsed = LLMProvider._parse_json_response(raw)
        if not parsed or "score" not in parsed:
            return ScoredJob(
                score=0,
                archetype="parse_error",
                recommendation="SKIP",
                summary="Failed to parse LLM response",
            )

        score = parsed.get("score", 0)
        if not isinstance(score, (int, float)):
            score = 0

        return ScoredJob(
            score=int(score),
            archetype=parsed.get("archetype", ""),
            recommendation=parsed.get("recommendation", "SKIP"),
            summary=parsed.get("summary", ""),
            salary_range=parsed.get("salary_range", ""),
            reports_to=parsed.get("reports_to", ""),
            team_size=parsed.get("team_size", ""),
            tech_stack=parsed.get("tech_stack", ""),
        )
    except Exception as e:
        return ScoredJob(
            score=0,
            archetype="error",
            recommendation="SKIP",
            summary=f"Scoring error: {e}",
        )
