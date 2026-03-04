import typer
from pathlib import Path
from rich.console import Console
from rich.prompt import Prompt, Confirm
from src.config import Config
from src.cli.prompts import guidance, wait_for_file
from src.llm.base import get_provider

console = Console()

CV_TEMPLATE = """# Your Resume / CV

Paste your full resume below this line. Include as much detail as possible:
- Every role you've held with dates, company, and title
- Projects you've led with measurable outcomes
- Technologies and tools you've used
- Team sizes you've managed
- Industry context

The more detail you provide here, the better your tailored resumes will be.
A 5-page detailed CV works better than a 1-page polished resume for this step.

---

"""

IDEAL_JOBS_TEMPLATE = """# Ideal Job Descriptions

Paste 2-3 job descriptions below that represent roles where you'd be a strong,
excited fit. These teach the AI what a "good match" looks like for you.

Pick roles that match the seniority, scope, and type of work you're targeting.

## Job 1

[Paste first job description here]

## Job 2

[Paste second job description here]

## Job 3 (optional)

[Paste third job description here]
"""


def run_wizard(cfg: Config):
    console.print("\n[bold]Welcome to jobkit![/bold]")
    console.print("Let's set up your job search profile. This takes about 10 minutes.\n")

    # Step 1: CV
    guidance("Step 1: Your Career History",
        "We're going to use your resume as the foundation for understanding your experience. "
        "The more detail you include, the better your tailored resumes will be later. "
        "Don't worry about formatting or length. Include every project you've led, "
        "technologies you've worked with, team sizes, and measurable outcomes. "
        "A 5-page detailed CV is better than a 1-page polished resume for this step.")

    cv_path = cfg.profile_dir / "cv.md"
    if not cv_path.exists():
        cv_path.write_text(CV_TEMPLATE)
    if not wait_for_file(cv_path, "Paste your full resume/CV into this file."):
        raise typer.Abort()

    # Step 2: Ideal Jobs
    guidance("Step 2: Ideal Job Calibration",
        "These reference postings teach the AI what a good match looks like for you specifically. "
        "Pick 2-3 roles where you'd genuinely be excited and qualified. "
        "The AI will learn your sweet spot from these examples, including the right seniority level, "
        "industry fit, and responsibility scope.")

    ideal_path = cfg.profile_dir / "ideal_jobs.md"
    if not ideal_path.exists():
        ideal_path.write_text(IDEAL_JOBS_TEMPLATE)
    if not wait_for_file(ideal_path, "Paste 2-3 ideal job descriptions into this file."):
        raise typer.Abort()

    # Step 3: Preferences
    guidance("Step 3: Preferences",
        "Quick questions about what you're looking for. These help filter results "
        "and calibrate scoring.")

    titles = Prompt.ask("Target job titles (comma-separated)",
                        default="Director of Data, VP Analytics")
    titles_list = [t.strip() for t in titles.split(",") if t.strip()]

    salary = Prompt.ask("Minimum base salary (or 'skip')", default="skip")
    min_salary = int(salary.replace("k", "000").replace("K", "000").replace("$", "").replace(",", "")) if salary != "skip" else None

    location = Prompt.ask("Location preference",
                          choices=["remote", "hybrid", "onsite", "any"], default="any")

    geo = ""
    if location in ("hybrid", "onsite"):
        geo = Prompt.ask("Preferred cities/regions (comma-separated)", default="")

    industries_exclude = Prompt.ask("Industries to exclude (comma-separated, or 'none')", default="none")
    deal_breakers = Prompt.ask("Deal-breakers (comma-separated, or 'none')", default="none")

    from src.profile.models import Preferences
    prefs = Preferences(
        target_titles=titles_list,
        min_salary=min_salary,
        location_preference=location,
        geographic_preferences=[g.strip() for g in geo.split(",") if g.strip()],
        industries_exclude=[i.strip() for i in industries_exclude.split(",") if i.strip() and i != "none"],
        deal_breakers=[d.strip() for d in deal_breakers.split(",") if d.strip() and d != "none"],
    )
    (cfg.profile_dir / "preferences.json").write_text(prefs.model_dump_json(indent=2))

    # Step 4: LLM Setup
    guidance("Step 4: AI Provider Setup",
        "jobkit uses AI to score jobs and generate resumes. Choose your provider.")

    console.print("  [green]1. Gemini (recommended, free)[/green] - Google AI Studio, no credit card")
    console.print("  2. Ollama (local, private) - runs on your Mac, nothing leaves your machine")
    console.print("  3. OpenAI - requires API key, pay-per-use")
    console.print("  4. Anthropic - requires API key, pay-per-use")

    choice = Prompt.ask("Choose provider", choices=["1", "2", "3", "4"], default="1")
    provider_map = {"1": "gemini", "2": "ollama", "3": "openai", "4": "anthropic"}
    provider_name = provider_map[choice]

    api_key = ""
    llm_options = {}
    if provider_name == "gemini":
        console.print("\nGet a free API key at: [link]https://aistudio.google.com/apikey[/link]")
        api_key = Prompt.ask("Paste your Gemini API key")
    elif provider_name == "ollama":
        host = Prompt.ask("Ollama host", default="http://localhost:11434")
        model = Prompt.ask("Model name", default="gemma2")
        llm_options = {"host": host, "model": model}
    elif provider_name == "openai":
        api_key = Prompt.ask("Paste your OpenAI API key")
    elif provider_name == "anthropic":
        api_key = Prompt.ask("Paste your Anthropic API key")

    if provider_name != "ollama":
        console.print(f"\n[yellow]Privacy notice:[/yellow] Your resume and job data will be sent to "
                      f"{provider_name.title()} for processing. Their free tier may use API data "
                      f"for model training. For maximum privacy, use Ollama (local processing).")

    console.print("\nValidating connection...", style="bold")
    llm = get_provider(provider_name, api_key=api_key, **llm_options)
    if llm.validate_connection():
        console.print("[green]Connection successful![/green]")
    else:
        console.print("[red]Connection failed. Check your API key or Ollama setup.[/red]")
        if not Confirm.ask("Continue anyway?"):
            raise typer.Abort()

    # Step 5: Generate Rubric
    guidance("Step 5: Building Your Scoring Rubric",
        "The AI is now analyzing your CV and ideal job descriptions to create a personalized "
        "scoring system. This determines how future job postings get evaluated.")

    cv_text = cv_path.read_text()
    ideal_text = ideal_path.read_text()

    from src.profile.builder import generate_rubric
    console.print("Generating rubric...", style="bold")
    rubric, cv_summary = generate_rubric(cv_text, ideal_text, prefs, llm)

    console.print("\n[bold]Your scoring rubric:[/bold]\n")
    for arch in rubric.archetypes:
        console.print(f"  {arch.name} (score {arch.score_range[0]}-{arch.score_range[1]}): {arch.fit_assessment}")
    console.print(f"\n  Penalties: {len(rubric.penalties)} rules")
    console.print(f"  Boosts: {len(rubric.boosts)} rules")

    if not Confirm.ask("\nDoes this rubric look right?", default=True):
        feedback = Prompt.ask("What should change?")
        rubric, cv_summary = generate_rubric(
            cv_text, ideal_text + f"\n\nUser feedback on rubric: {feedback}", prefs, llm
        )

    (cfg.profile_dir / "rubric.json").write_text(rubric.model_dump_json(indent=2))

    cfg.save_config({
        "llm_provider": provider_name,
        "api_key": api_key,
        "llm_options": llm_options,
        "cv_summary": cv_summary,
        "rpm": 10 if provider_name == "gemini" else 0,
        "score_threshold": 4,
        "resume_score_threshold": 7,
    })

    console.print("\n[bold green]Setup complete![/bold green]")
    console.print("\nNext steps:")
    console.print("  jobkit run          - scan job boards now")
    console.print("  jobkit schedule     - set up automatic daily scans")
    console.print("  jobkit status       - check pipeline stats")
