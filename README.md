# jobkit

Automated job search toolkit. Scrapes multiple job boards, scores postings against your personal profile, and generates tailored resumes and cover letters. Packaged in Docker so setup takes five minutes regardless of your operating system.

Built for any professional job seeker who wants to spend less time scrolling job boards and more time preparing for the right opportunities.

## How It Works

```
Job Boards (LinkedIn, Indeed, Glassdoor, ZipRecruiter)
    |
    v
[Scraper] --> [Dedup] --> [Title Filter] --> [AI Scorer] --> [Markdown Output]
                                                  |
                                             Scoring Rubric
                                            (built from your
                                             CV + ideal jobs)
```

**The pipeline in plain English:**

1. **Scrape** publicly listed jobs from four major boards using your target titles and location preferences.
2. **Deduplicate** against a local SQLite database. Canonical job IDs strip tracking parameters from URLs so the same posting from different referral links counts once.
3. **Filter by title** using a regex include pattern and exclusion terms generated from your rubric. Keeps only roles worth scoring.
4. **Score with AI** by sending each job description to the LLM provider you chose during setup. The scorer evaluates fit against your personalized rubric (archetypes, penalties, boosts) and assigns a 1-10 score with a recommendation (APPLY, CONSIDER, or SKIP).
5. **Write company notes** as markdown files with YAML frontmatter. Jobs scoring 4+ get a file. These are compatible with Obsidian, any markdown editor, or plain text.

## 5-Minute Quickstart

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running
- An LLM API key (Gemini is free, or use Ollama for fully local processing)

### Setup

```bash
git clone https://github.com/YOUR_USERNAME/jobkit.git
cd jobkit
./setup.sh
```

The setup script does four things:

1. **Checks for Docker** and exits with a helpful message if it is missing.
2. **Builds the Docker image** with all dependencies (Python 3.11, WeasyPrint, etc.).
3. **Creates `~/jobkit-data/`** where your profile and output files live on your host machine.
4. **Launches the setup wizard** inside the container, which walks you through:
   - Pasting your full CV into a template file
   - Pasting 2-3 ideal job descriptions for calibration
   - Setting preferences (target titles, salary floor, location, deal-breakers)
   - Choosing an AI provider and entering your API key
   - Generating your personalized scoring rubric (the AI analyzes your CV and ideal jobs to build this automatically)

After setup, create a shell alias for convenience:

```bash
alias jobkit="docker run -it -v ~/jobkit-data:/data jobkit"
```

### First Scan

```bash
jobkit run
```

This scrapes all four boards, scores new postings, and writes company notes to `~/jobkit-data/output/companies/`.

### Scheduled Scanning

Run the container in the background for automatic scans every 12 hours:

```bash
docker run -d -v ~/jobkit-data:/data jobkit schedule
```

Or customize the interval:

```bash
docker run -d -v ~/jobkit-data:/data jobkit schedule --hours 6
```

## Pipeline Deep Dive

### Scraping

jobkit uses the [JobSpy](https://github.com/Bunsly/JobSpy) library to scrape public job listings. No account credentials are needed. JobSpy fetches from publicly accessible pages on Indeed, LinkedIn, Glassdoor, and ZipRecruiter.

Configurable options:
- **Sites**: Choose which boards to scrape (default: all four)
- **Hours old**: Only fetch listings posted within the last N hours (default: 24)
- **Results per search**: 25 results per title per board
- **Proxy**: Optional proxy support if you run into rate limiting

Each target title in your preferences generates a separate search query. A 2-second delay between queries helps avoid rate limiting.

### Deduplication

Every job gets a **canonical ID** derived from either:
- The job board's native ID (when available), or
- The job URL with tracking parameters stripped out (removes `utm_*`, `trk`, `ref`, `fbclid`, `gclid`, and 10+ other common trackers)

SQLite stores every canonical ID you have seen. Jobs that appear in future scans are silently skipped. The database also tracks run history and score distributions so `jobkit status` can report your pipeline activity.

### Title Filter

The rubric generator creates two filter components:

- **Include pattern**: A regex matching your target titles. Example: `(?i)(director|vp|vice president|head).*(data|analytics)`. Only titles matching this pattern proceed to scoring.
- **Exclude terms**: Words that disqualify a title (like "intern" or "junior"), unless the title also contains a leadership term (director, vp, head, chief). This prevents filtering out legitimate roles like "Director of Junior Achievement Programs."

### AI Scoring

The scorer sends each job description to your chosen LLM with a structured prompt that includes:

1. **Your CV summary**: A concise profile paragraph generated during setup.
2. **Archetype table**: 4-8 role archetypes ranging from "best fit" (ceiling 10) to "poor fit" (ceiling 3-4), each with a score range and fit assessment.
3. **Penalty table**: 5-10 rules that deduct points for mismatches (wrong level, wrong discipline, location conflicts, etc.).
4. **Boost table**: 4-7 rules that add points for strong signals (remote option, greenfield mandate, industry match, etc.).

The scoring prompt enforces a **distribution target**: in a batch of 20 roles, roughly 2-4 should score 8+, 6-8 should score 6-7, 6-8 should score 3-5, and 2-4 should score 1-2. This prevents score inflation, which wastes your time.

The LLM returns structured JSON with: score (1-10), archetype classification, recommendation (APPLY/CONSIDER/SKIP), a 4-5 sentence rationale, and extracted metadata (salary range, reporting structure, team size, tech stack).

### Output

Each scored job produces a markdown file with YAML frontmatter:

```yaml
---
company: "Acme Corp"
type: Job Post
role: "Director of Analytics"
score: 8
recommendation: APPLY
date_discovered: 2025-03-15
applied: false
date_applied:
rejection: false
declined: false
ghosted: false
joburl: https://example.com/job/12345
location: "Remote"
salary_range: "$180,000 - $220,000"
reports_to: "VP of Data"
team_size: "8 direct reports"
tech_stack: "Snowflake, dbt, Looker"
---

##### AI Summary
Score: 8/10 | Archetype: Strategic Data Leader

Strong alignment with candidate's background in building analytics teams...

##### Job Description
[Full job description text]
```

Files are named `Company - Role.md` and written to `~/jobkit-data/output/companies/`.

## Tuning Guide

All configuration lives in `~/jobkit-data/profile/`. You can edit these files directly.

### Adjusting the Rubric

Edit `~/jobkit-data/profile/rubric.json` to change how jobs are scored:

```json
{
  "archetypes": [
    {
      "name": "Strategic Data Leader",
      "description": "VP/Director building and leading analytics orgs",
      "score_range": [8, 10],
      "fit_assessment": "Core target role"
    }
  ],
  "penalties": [
    {
      "name": "IC Role",
      "points": -4,
      "condition": "Role is individual contributor with no team leadership"
    }
  ],
  "boosts": [
    {
      "name": "Remote",
      "points": 1,
      "condition": "Fully remote position"
    }
  ],
  "title_include_pattern": "(?i)(director|vp|head).*(data|analytics)",
  "title_exclude_terms": ["intern", "junior", "entry"]
}
```

**Common adjustments:**
- Add or remove archetypes to change what role types get scored
- Increase penalty points to be more aggressive about filtering
- Modify `title_include_pattern` to broaden or narrow which titles reach the scorer
- Add terms to `title_exclude_terms` to skip irrelevant postings before AI scoring

### Scoring Thresholds

Edit `~/jobkit-data/profile/config.json`:

```json
{
  "score_threshold": 4,
  "resume_score_threshold": 7
}
```

- **`score_threshold`**: Minimum score for a job to generate a company note file. Default: 4.
- **`resume_score_threshold`**: Minimum score for a job to be flagged for resume generation. Default: 7.

### Rate Limits

The `rpm` (requests per minute) setting in `config.json` controls how fast jobkit sends requests to the LLM:

```json
{
  "rpm": 10
}
```

**Recommended values by provider:**
| Provider | Free Tier RPM | Paid Tier RPM |
|----------|--------------|---------------|
| Gemini | 10 | 30 |
| OpenAI | 20 | 60 |
| Anthropic | 10 | 50 |
| Ollama | 0 (unlimited) | 0 (unlimited) |

Set `rpm` to `0` to disable rate limiting (safe for Ollama or high-tier paid accounts).

The queue uses exponential backoff on 429 (rate limit) errors, starting at 2 seconds and capping at 5 minutes. It retries once after backing off.

### Switching LLM Providers

Run the setup wizard again to switch providers:

```bash
jobkit setup
```

Or edit `config.json` directly:

```json
{
  "llm_provider": "ollama",
  "api_key": "",
  "llm_options": {
    "host": "http://localhost:11434",
    "model": "gemma2"
  }
}
```

Available providers: `gemini`, `ollama`, `openai`, `anthropic`.

For Ollama, `api_key` is ignored. Set `host` and `model` under `llm_options`. For all cloud providers, set `api_key` and leave `llm_options` empty.

## Resume and Cover Letter Generation

### Tailored Resumes

Generate a resume customized for a specific role:

```bash
jobkit resume "Acme Corp - Director of Analytics"
```

The resume generator:
1. Reads your full CV from `~/jobkit-data/profile/cv.md`
2. Matches the company/role to a scored job (or accepts a pasted job description)
3. Sends both to the LLM with a structured prompt that enforces honesty rules: every bullet must trace back to your actual CV, no fabricated numbers or inflated claims
4. Runs a **two-pass quality check** where a second LLM call audits the generated resume against your original CV, flagging unsourced bullets, banned words, passive voice, and verb repetition
5. Outputs a clean markdown file to `~/jobkit-data/output/resumes/`

### Cover Letters

```bash
jobkit cover-letter "Acme Corp - Director of Analytics"
```

Cover letters generate to markdown first. The idea: review and edit the markdown, then render to PDF when you are satisfied. This prevents sending AI-generated text without human review.

The cover letter prompt enforces:
- Specific opening (no generic flattery)
- 2-3 alignment points referencing the AI scoring analysis
- Concrete closing with a next step or conversation topic
- 3-4 short paragraphs total

### PDF Rendering

Convert any markdown file to a styled PDF:

```bash
jobkit render ~/jobkit-data/output/resumes/resume.md
```

PDFs are rendered with WeasyPrint using professional CSS templates included in the project (`templates/resume.css` and `templates/cover_letter.css`). The templates produce clean, ATS-friendly layouts.

## Privacy and Data Handling

### What stays local

- Your CV, preferences, and rubric (`~/jobkit-data/profile/`)
- The SQLite database of seen jobs (`~/jobkit-data/db/`)
- All output files: company notes, resumes, cover letters (`~/jobkit-data/output/`)
- No telemetry, no analytics, no phone-home behavior

### What goes to your LLM provider

When you run a scan or generate a resume, jobkit sends:
- Your CV summary (a condensed version, not the full CV) for job scoring
- Your full CV text for resume and cover letter generation
- Job descriptions being scored or targeted
- Your rubric (archetypes, penalties, boosts)

This data goes **only** to the provider you selected. No data is sent anywhere else.

### Provider privacy comparison

| Provider | Data Location | Free Tier Data Policy | Recommendation |
|----------|--------------|----------------------|----------------|
| **Ollama** | Your machine | N/A, nothing leaves your network | Best for privacy |
| **Gemini** | Google Cloud | Free tier data may be used for model improvement | Good for getting started |
| **OpenAI** | OpenAI servers | API data not used for training (as of 2024 policy) | Read their current terms |
| **Anthropic** | Anthropic servers | API data not used for training (as of 2024 policy) | Read their current terms |

**For maximum privacy, use Ollama.** It runs entirely on your machine. Nothing leaves your network. The tradeoff is that you need enough RAM for the model (8GB+ recommended) and scoring will be slower than cloud providers.

The setup wizard displays a privacy notice when you select a cloud provider.

## Obsidian Integration

Obsidian integration is optional. If you use [Obsidian](https://obsidian.md/) for note-taking, jobkit can create a vault structure that turns your job search output into a searchable, filterable dashboard.

### Setup

```bash
jobkit obsidian-setup
```

Or specify a custom vault location:

```bash
jobkit obsidian-setup --vault-path ~/Documents/JobSearch
```

### What it creates

- **Dashboard.md**: A Dataview-powered dashboard showing your active pipeline, apply queue (score 7+), applied roles, and score distribution.
- **Templates/Weekly Recap.md**: A weekly reflection template for tracking applications, interviews, and strategy adjustments.
- **Companies/**: Symlinked to `~/jobkit-data/output/companies/` so new company notes appear automatically.
- **Resumes/**: Symlinked to `~/jobkit-data/output/resumes/`.
- **Cover Letters/**: Symlinked to `~/jobkit-data/output/cover_letters/`.

### Requirements

- [Obsidian](https://obsidian.md/) (free)
- [Dataview plugin](https://github.com/blacksmithgu/obsidian-dataview) (for the dashboard queries)

Open the vault folder in Obsidian, install Dataview from Community Plugins, and the dashboard will populate automatically as jobkit writes company notes.

### Tracking applications

Each company note has frontmatter fields for tracking your pipeline:

```yaml
applied: false      # flip to true when you apply
date_applied:       # fill in the date
rejection: false    # track outcomes
declined: false
ghosted: false
```

The Dataview dashboard queries these fields, so updating them in any note immediately updates the dashboard views.

## Configuration Reference

All settings live in `~/jobkit-data/profile/config.json`.

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `llm_provider` | string | `"gemini"` | AI provider: `gemini`, `ollama`, `openai`, or `anthropic` |
| `api_key` | string | `""` | API key for cloud providers. Ignored by Ollama. |
| `llm_options` | object | `{}` | Provider-specific options. Ollama uses `host` and `model`. |
| `cv_summary` | string | `""` | Auto-generated condensed profile, used in scoring prompts. |
| `rpm` | integer | `10` | Requests per minute to the LLM. Set to `0` for unlimited. |
| `score_threshold` | integer | `4` | Minimum score for writing a company note. |
| `resume_score_threshold` | integer | `7` | Minimum score for flagging a role for resume tailoring. |

### Preferences (`~/jobkit-data/profile/preferences.json`)

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `target_titles` | list[str] | `[]` | Job titles to search for on each board. |
| `min_salary` | int or null | `null` | Minimum base salary filter. |
| `location_preference` | string | `"any"` | One of: `remote`, `hybrid`, `onsite`, `any`. |
| `geographic_preferences` | list[str] | `[]` | Cities or regions for hybrid/onsite searches. |
| `industries_include` | list[str] | `[]` | Industries to target (empty = all). |
| `industries_exclude` | list[str] | `[]` | Industries to exclude from results. |
| `deal_breakers` | list[str] | `[]` | Hard disqualifiers fed into rubric generation. |
| `sites` | list[str] | `["indeed", "linkedin", "glassdoor", "zip_recruiter"]` | Job boards to scrape. |
| `hours_old` | integer | `24` | Only fetch listings posted within this many hours. |
| `proxy` | string or null | `null` | Proxy URL for scraping (if needed for rate limits). |

### Rubric (`~/jobkit-data/profile/rubric.json`)

| Key | Type | Description |
|-----|------|-------------|
| `archetypes` | list[object] | Role categories with name, description, score_range, and fit_assessment. |
| `penalties` | list[object] | Scoring deductions with name, points (negative), and condition. |
| `boosts` | list[object] | Scoring bonuses with name, points (positive), and condition. |
| `keywords` | list[str] | Search keywords (informational, not currently used in filtering). |
| `title_include_pattern` | string or null | Regex pattern for title filtering (case-insensitive). |
| `title_exclude_terms` | list[str] | Terms that disqualify a title from scoring. |

## Troubleshooting

### Docker not running

```
Docker Desktop is installed but not running. Please start it first.
```

Open Docker Desktop and wait for it to fully start (the whale icon in your system tray should stop animating). Then run `./setup.sh` again.

### API key invalid or connection failed

```
Connection failed. Check your API key or Ollama setup.
```

- **Gemini**: Verify your key at [Google AI Studio](https://aistudio.google.com/apikey). Free keys have a 15 RPM limit.
- **OpenAI**: Check that your key is active and has billing enabled at [platform.openai.com](https://platform.openai.com/api-keys).
- **Anthropic**: Check your key at [console.anthropic.com](https://console.anthropic.com/).
- **Ollama**: Make sure Ollama is running (`ollama serve`) and the model is pulled (`ollama pull gemma2`). If running in Docker, the container needs network access to the Ollama host. Use `host.docker.internal` instead of `localhost` on macOS/Windows.

### No results from scan

If `jobkit run` reports "0 match title filter", your title filter is too restrictive:

1. Check your rubric's `title_include_pattern`:
   ```bash
   cat ~/jobkit-data/profile/rubric.json | python3 -m json.tool | grep title_include
   ```
2. Test the pattern against actual job titles. The pattern uses Python regex with case-insensitive matching.
3. To temporarily bypass the filter, set `title_include_pattern` to `null` in `rubric.json`.

If results come back but all score very low, your archetypes or penalties may be miscalibrated. Run `jobkit setup` again to regenerate the rubric, or edit `rubric.json` directly.

### WeasyPrint rendering issues

PDF rendering requires system libraries for Pango and Cairo. Inside the Docker container, these are pre-installed. If you run jobkit outside Docker:

```bash
# macOS
brew install pango cairo libffi

# Ubuntu/Debian
sudo apt-get install libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf2.0-0 libcairo2

# Fedora
sudo dnf install pango cairo
```

### Rate limiting (429 errors)

The queue handles 429 errors automatically with exponential backoff. If you see frequent rate limiting:

1. Lower `rpm` in `config.json` (try halving it)
2. Check your provider's rate limit tier
3. Switch to Ollama for unlimited local processing

### Permission denied on Linux

On native Linux (not Docker Desktop for Mac/Windows), the container runs as a non-root `jobkit` user. If you see "Permission Denied" errors writing to `~/jobkit-data`, fix ownership:

```bash
sudo chown -R 1000:1000 ~/jobkit-data
```

This matches the UID of the `jobkit` user inside the container.

### Resetting everything

To wipe your profile and start over:

```bash
jobkit reset
```

This deletes your profile directory (CV, rubric, preferences, config). Output files and the dedup database are preserved.

## How It's Built

### Tech Stack

| Component | Technology |
|-----------|-----------|
| Language | Python 3.11 |
| CLI Framework | [Typer](https://typer.tiangolo.com/) with Rich for terminal UI |
| Job Scraping | [JobSpy](https://github.com/Bunsly/JobSpy) |
| Data Models | [Pydantic](https://docs.pydantic.dev/) v2 |
| Database | SQLite (WAL mode) |
| LLM Providers | Gemini (google-genai), OpenAI, Anthropic, Ollama (via httpx) |
| PDF Rendering | [WeasyPrint](https://weasyprint.org/) |
| Scheduling | [APScheduler](https://apscheduler.readthedocs.io/) |
| Containerization | Docker (multi-stage build) |
| CI/CD | GitHub Actions (tests + Docker image publishing) |

### Architecture

```
src/
  cli/
    commands.py        # Typer CLI entry point (8 commands)
    setup_wizard.py    # Interactive onboarding flow
    scheduler.py       # APScheduler wrapper for continuous scanning
    prompts.py         # Terminal UI helpers (guidance panels, file wait)

  pipeline/
    scraper.py         # JobSpy wrapper, builds search configs from prefs
    dedup.py           # SQLite database layer (seen jobs, run history)
    filter.py          # Regex title matching with exclusion logic
    scorer.py          # Builds scoring prompt from rubric, calls LLM
    queue.py           # Rate-limited request processing with backoff
    resume_gen.py      # Two-pass resume generation with quality audit
    cover_letter_gen.py # Cover letter generation
    pdf_renderer.py    # Markdown to PDF via WeasyPrint

  llm/
    base.py            # Abstract LLMProvider + JSON response parser
    gemini.py          # Google Gemini provider (gemini-2.0-flash)
    openai_provider.py # OpenAI provider
    anthropic_provider.py # Anthropic provider
    ollama.py          # Ollama local provider

  profile/
    models.py          # Pydantic models (Preferences, Rubric, JobResult, ScoredJob)
    builder.py         # Rubric generation from CV + ideal jobs

  prompts/
    scoring.py         # Scoring system prompt template
    rubric.py          # Rubric generation prompt
    resume.py          # Resume generation + quality check prompts
    cover_letter.py    # Cover letter prompt

  output/
    markdown.py        # Company note + resume markdown rendering
    obsidian.py        # Obsidian vault setup with symlinks

  config.py            # Data directory paths and config management
```

### Running Tests

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run all tests
python -m pytest tests/ -v

# Run a specific test file
python -m pytest tests/test_scorer.py -v
```

The test suite includes 72 tests covering models, database operations, scraper configuration, title filtering, scoring prompt construction, LLM provider interfaces, resume and cover letter generation, PDF rendering, Obsidian setup, and CLI commands.

### Contributing

1. Fork the repository
2. Create a feature branch
3. Write tests for new functionality
4. Ensure all tests pass: `python -m pytest tests/ -v`
5. Submit a pull request

### License

MIT
