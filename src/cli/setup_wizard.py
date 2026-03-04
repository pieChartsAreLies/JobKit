import typer
from pathlib import Path
from rich.console import Console
from rich.prompt import Prompt, Confirm
from src.config import Config
from src.cli.prompts import guidance, collect_paste
from src.llm.base import get_provider

console = Console()


def run_wizard(cfg: Config):
    console.print("\n[bold]Welcome to jobkit![/bold]")
    console.print("Let's set up your job search profile. This takes about 10 minutes.\n")

    # Step 1: CV
    guidance("Step 1: Your Career History",
        "We need your resume as the foundation for understanding your experience. "
        "The more detail you include, the better your tailored resumes will be later. "
        "Don't worry about formatting or length. Include every role, project, "
        "technology, team size, and measurable outcome you can think of. "
        "A 5-page detailed CV works better than a 1-page polished resume for this step.")

    cv_path = cfg.profile_dir / "cv.md"
    if cv_path.exists() and cv_path.stat().st_size > 50:
        console.print(f"[green]Found existing CV ({cv_path.stat().st_size:,} bytes).[/green]")
        if not Confirm.ask("Use existing CV?", default=True):
            cv_text = collect_paste("Copy your full resume/CV and paste it here:")
            if not cv_text:
                raise typer.Abort()
            cv_path.write_text(cv_text)
    else:
        cv_text = collect_paste("Copy your full resume/CV and paste it here:")
        if not cv_text:
            raise typer.Abort()
        cv_path.write_text(cv_text)

    # Step 2: Ideal Jobs
    guidance("Step 2: Ideal Job Calibration",
        "These reference postings teach the AI what a good match looks like for you. "
        "Pick 2 roles where you'd genuinely be excited and qualified. "
        "Copy the full job description from LinkedIn, Indeed, or wherever you found it. "
        "The AI will learn your sweet spot from these examples.")

    ideal_path = cfg.profile_dir / "ideal_jobs.md"
    if ideal_path.exists() and ideal_path.stat().st_size > 50:
        console.print(f"[green]Found existing ideal jobs ({ideal_path.stat().st_size:,} bytes).[/green]")
        if not Confirm.ask("Use existing ideal jobs?", default=True):
            ideal_path.unlink()

    if not ideal_path.exists() or ideal_path.stat().st_size < 50:
        console.print("\n[bold]Job description 1 of 2[/bold]")
        job1 = collect_paste("Paste the first job description (copy the whole thing from LinkedIn, spaces are fine):")
        if not job1:
            raise typer.Abort()

        console.print("\n[bold]Job description 2 of 2[/bold]")
        job2 = collect_paste("Paste the second job description:")
        if not job2:
            raise typer.Abort()

        console.print("\nWant to add a third? This is optional but helps calibration.")
        if Confirm.ask("Add a third job description?", default=False):
            job3 = collect_paste("Paste the third job description:")
            combined = f"## Job 1\n\n{job1}\n\n## Job 2\n\n{job2}\n\n## Job 3\n\n{job3}"
        else:
            combined = f"## Job 1\n\n{job1}\n\n## Job 2\n\n{job2}"

        ideal_path.write_text(combined)

    # Step 3: Preferences
    guidance("Step 3: Preferences",
        "Quick questions about what you're looking for. These help filter results "
        "and calibrate scoring.")

    titles = Prompt.ask("Target job titles (comma-separated)",
                        default="Director of Data, VP Analytics")
    titles_list = [t.strip() for t in titles.split(",") if t.strip()]

    salary = Prompt.ask("Minimum base salary (or 'skip')", default="skip")
    min_salary = int(salary.replace("k", "000").replace("K", "000").replace("$", "").replace(",", "")) if salary != "skip" else None

    country = Prompt.ask("Country (where you're searching for jobs)",
                         default="United States")

    location = Prompt.ask("Location preference",
                          choices=["remote", "hybrid", "onsite", "any"], default="any")

    geo = ""
    if location in ("hybrid", "onsite"):
        geo = Prompt.ask("Preferred cities/regions (comma-separated)", default="")

    # Auto-filter sites based on country
    default_sites = ["indeed", "linkedin"]
    if country == "United States":
        default_sites.append("zip_recruiter")

    industries_exclude = Prompt.ask("Industries to exclude (comma-separated, or 'none')", default="none")
    deal_breakers = Prompt.ask("Deal-breakers (comma-separated, or 'none')", default="none")

    from src.profile.models import Preferences
    prefs = Preferences(
        target_titles=titles_list,
        min_salary=min_salary,
        location_preference=location,
        geographic_preferences=[g.strip() for g in geo.split(",") if g.strip()],
        country=country,
        sites=default_sites,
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
        console.print("[dim]An API key is a free, private password that lets jobkit talk to the AI "
                      "on your behalf. It takes 30 seconds to create one.[/dim]")
        api_key = Prompt.ask("Paste your Gemini API key")
    elif provider_name == "ollama":
        host = Prompt.ask("Ollama host", default="http://localhost:11434")
        model = Prompt.ask("Model name", default="gemma2")
        llm_options = {"host": host, "model": model}
    elif provider_name == "openai":
        console.print("[dim]An API key is a private password that lets jobkit talk to the AI "
                      "on your behalf.[/dim]")
        api_key = Prompt.ask("Paste your OpenAI API key")
    elif provider_name == "anthropic":
        console.print("[dim]An API key is a private password that lets jobkit talk to the AI "
                      "on your behalf.[/dim]")
        api_key = Prompt.ask("Paste your Anthropic API key")

    if provider_name != "ollama":
        console.print(f"\n[yellow]Privacy notice:[/yellow] Your resume and job data will be sent to "
                      f"{provider_name.title()} for processing. Their free tier may use API data "
                      f"for model training. For maximum privacy, use Ollama (local processing).")

    while True:
        console.print("\nValidating connection...", style="bold")
        llm = get_provider(provider_name, api_key=api_key, **llm_options)
        ok, error = llm.validate_connection()
        if ok:
            console.print("[green]Connection successful![/green]")
            break
        else:
            console.print(f"[red]Connection failed: {error}[/red]")
            retry_choice = Prompt.ask(
                "What would you like to do?",
                choices=["retry", "change", "skip"],
                default="retry"
            )
            if retry_choice == "retry":
                if provider_name == "ollama":
                    console.print("[dim]Make sure Ollama is running (ollama serve) and the model is pulled.[/dim]")
                    host = Prompt.ask("Ollama host", default=llm_options.get("host", "http://localhost:11434"))
                    model = Prompt.ask("Model name", default=llm_options.get("model", "gemma2"))
                    llm_options = {"host": host, "model": model}
                else:
                    console.print("[dim]Double-check your API key and try again.[/dim]")
                    api_key = Prompt.ask("Paste your API key")
                continue
            elif retry_choice == "change":
                console.print("\n  [green]1. Gemini (recommended, free)[/green]")
                console.print("  2. Ollama (local, private)")
                console.print("  3. OpenAI")
                console.print("  4. Anthropic")
                choice = Prompt.ask("Choose provider", choices=["1", "2", "3", "4"], default="1")
                provider_name = {"1": "gemini", "2": "ollama", "3": "openai", "4": "anthropic"}[choice]
                api_key = ""
                llm_options = {}
                if provider_name == "gemini":
                    console.print("\nGet a free API key at: [link]https://aistudio.google.com/apikey[/link]")
                    api_key = Prompt.ask("Paste your Gemini API key")
                elif provider_name == "ollama":
                    host = Prompt.ask("Ollama host", default="http://localhost:11434")
                    model = Prompt.ask("Model name", default="gemma2")
                    llm_options = {"host": host, "model": model}
                else:
                    api_key = Prompt.ask(f"Paste your {provider_name.title()} API key")
                continue
            else:
                console.print("[yellow]Skipping validation. You can fix this later in config.[/yellow]")
                break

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
    console.print("\nNext steps (copy and paste these into your terminal):")
    console.print("  docker run -it -v ~/jobkit-data:/data jobkit run       [dim]# scan job boards now[/dim]")
    console.print("  docker run -it -v ~/jobkit-data:/data jobkit status    [dim]# check pipeline stats[/dim]")
    console.print("  docker run -it -v ~/jobkit-data:/data jobkit resume 'Company Name'  [dim]# generate resume[/dim]")
    console.print("\n[dim]Tip: Run setup.sh from the jobkit folder to install a 'jobkit' shortcut command.[/dim]")
