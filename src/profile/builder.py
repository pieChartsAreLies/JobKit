from src.llm.base import LLMProvider
from src.profile.models import Preferences, Rubric, Archetype
from src.prompts.rubric import RUBRIC_GENERATION_PROMPT

DEFAULT_RUBRIC = Rubric(
    archetypes=[
        Archetype(name="Strong Match", description="Direct alignment with target roles",
                  score_range=(7, 10), fit_assessment="Best fit"),
        Archetype(name="Adjacent Match", description="Related but not core",
                  score_range=(4, 7), fit_assessment="Partial fit"),
        Archetype(name="Poor Match", description="Different discipline or level",
                  score_range=(1, 4), fit_assessment="Poor fit"),
    ],
    penalties=[
        {"name": "Wrong level", "points": -3, "condition": "Role is too junior or too senior"},
        {"name": "Wrong discipline", "points": -3, "condition": "Primary function doesn't match"},
    ],
    boosts=[
        {"name": "Remote", "points": 1, "condition": "Remote option listed"},
        {"name": "Build from scratch", "points": 1, "condition": "Greenfield mandate"},
    ],
    keywords=["director", "vp", "head of"],
)


def generate_rubric(cv_text: str, ideal_jobs_text: str, prefs: Preferences,
                    llm: LLMProvider) -> tuple[Rubric, str]:
    user_prompt = (
        f"## CANDIDATE CV\n\n{cv_text}\n\n"
        f"## IDEAL JOB DESCRIPTIONS\n\n{ideal_jobs_text}\n\n"
        f"## PREFERENCES\n\n"
        f"Target titles: {', '.join(prefs.target_titles)}\n"
        f"Min salary: {prefs.min_salary or 'Not specified'}\n"
        f"Location: {prefs.location_preference}\n"
        f"Geographic preferences: {', '.join(prefs.geographic_preferences) or 'None'}\n"
        f"Industries to include: {', '.join(prefs.industries_include) or 'Any'}\n"
        f"Industries to exclude: {', '.join(prefs.industries_exclude) or 'None'}\n"
        f"Deal-breakers: {', '.join(prefs.deal_breakers) or 'None'}\n"
    )

    try:
        raw = llm.complete(system_prompt=RUBRIC_GENERATION_PROMPT, user_prompt=user_prompt, temperature=0.4)
        parsed = LLMProvider._parse_json_response(raw)
        if not parsed or "archetypes" not in parsed:
            return DEFAULT_RUBRIC, ""

        archetypes = [
            Archetype(
                name=a["name"], description=a["description"],
                score_range=tuple(a["score_range"]), fit_assessment=a["fit_assessment"],
            )
            for a in parsed["archetypes"]
        ]
        rubric = Rubric(
            archetypes=archetypes,
            penalties=parsed.get("penalties", []),
            boosts=parsed.get("boosts", []),
            keywords=parsed.get("keywords", []),
            title_include_pattern=parsed.get("title_include_pattern"),
            title_exclude_terms=parsed.get("title_exclude_terms", []),
        )
        cv_summary = parsed.get("cv_summary", "")
        return rubric, cv_summary

    except Exception:
        return DEFAULT_RUBRIC, ""
