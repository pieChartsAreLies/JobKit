# jobkit Design Document

**Date:** 2026-03-04
**Status:** Approved (revised after Gemini adversarial review)
**Author:** Anonymous

## Overview

jobkit is a turnkey, Docker-packaged job search automation tool that walks any Mac user through setup via an interactive CLI wizard, then continuously scrapes job boards, scores roles against a personalized AI-generated rubric, and produces tailored resumes (markdown + PDF) for high-scoring matches on demand. Output goes to a folder of Obsidian-compatible markdown files with optional full vault setup.

**Goals:**
- Any non-technical Mac user can download, set up, and run the tool in under 10 minutes
- Personalized scoring rubric generated from the user's CV and 2-3 ideal job descriptions
- Automated job discovery across 4 boards (LinkedIn, Indeed, Glassdoor, ZipRecruiter)
- AI-generated tailored resumes with automated quality checks, output as markdown and PDF
- Clean markdown output that works standalone or with Obsidian
- Cover letter / outreach email generation alongside resumes

**Non-goals:**
- No web UI in v1 (CLI only)
- No hosted/SaaS version
- No monetization (sharing with friends and community)

## Architecture

### Packaging: Single Docker Container

One container, one image. Python app handles everything: CLI wizard (interactive TTY), job scraping via JobSpy, AI scoring, resume/cover letter generation, PDF rendering. SQLite for state. Mounts a local folder for output.

```
docker run -it -v ~/jobkit-data:/data jobkit setup    # onboarding wizard
docker run -v ~/jobkit-data:/data jobkit run           # one-time scan
```

**Scheduling:** The container does NOT run a persistent cron daemon. Instead, the `jobkit schedule` command installs a macOS `launchd` plist on the host that triggers `docker run jobkit run` on a schedule. This survives Mac sleep/restart and avoids the anti-pattern of a long-lived container. On Linux, it creates a systemd timer or crontab entry.

A bootstrap script (`setup.sh`) handles Docker Desktop detection/installation and initial image pull for non-technical users.

### Project Structure

```
jobkit/
├── Dockerfile
├── setup.sh                    # Bootstrap script (checks Docker, launches wizard)
├── README.md
├── LICENSE                     # MIT
├── src/
│   ├── cli/                    # CLI wizard + commands
│   │   ├── setup_wizard.py     # Interactive onboarding flow
│   │   ├── commands.py         # run, status, reset, obsidian-setup, resume, cover-letter
│   │   └── prompts.py          # User prompt helpers
│   ├── pipeline/               # Core job processing
│   │   ├── scraper.py          # JobSpy wrapper
│   │   ├── scorer.py           # AI role evaluation
│   │   ├── resume_gen.py       # AI resume tailoring (on-demand)
│   │   ├── cover_letter_gen.py # AI cover letter / outreach email generation
│   │   ├── pdf_renderer.py     # Markdown-to-PDF conversion (weasyprint)
│   │   ├── dedup.py            # SQLite seen-jobs tracking (canonical URL/job ID based)
│   │   └── queue.py            # Rate-limited LLM request queue
│   ├── llm/                    # LLM abstraction layer
│   │   ├── base.py             # Common interface
│   │   ├── gemini.py           # Google AI Studio (default/recommended)
│   │   ├── openai.py           # OpenAI API
│   │   ├── anthropic.py        # Anthropic API
│   │   └── ollama.py           # Local Ollama (privacy-first, no API key needed)
│   ├── profile/                # User profile & scoring
│   │   ├── builder.py          # Generates rubric from CV + ideal jobs
│   │   └── models.py           # Profile, rubric, archetype data models
│   ├── output/                 # Output formatting
│   │   ├── markdown.py         # Job note + resume markdown generation
│   │   └── obsidian.py         # Vault setup, Bases, Dataview config
│   └── config.py               # App configuration
├── templates/                  # Resume + cover letter PDF styling
│   ├── resume.css              # PDF styling for weasyprint
│   └── cover_letter.css        # Cover letter PDF styling
├── data/                       # Mounted volume (user's data)
│   ├── profile/                # Generated during setup
│   │   ├── cv.md               # User's CV (edited in their text editor)
│   │   ├── ideal_jobs.md       # 2-3 reference job descriptions
│   │   ├── rubric.json         # AI-generated scoring rubric
│   │   ├── preferences.json    # Location, salary, remote, etc.
│   │   └── config.json         # LLM provider, API key, thresholds
│   ├── db/
│   │   └── jobkit.db           # SQLite (seen jobs, run history)
│   └── output/                 # Job notes + resumes land here
│       ├── companies/          # One .md per discovered role
│       ├── resumes/            # Tailored resume .md + .pdf files
│       └── cover_letters/      # Outreach emails / cover letters
├── obsidian-vault/             # Optional: pre-configured vault template
│   ├── .obsidian/              # Plugin configs (Dataview, Bases)
│   ├── Templates/
│   └── Dashboard.md            # Tracker with Bases views
└── tests/
```

## Onboarding Wizard

The wizard runs interactively inside the Docker container on first launch. Each step includes contextual guidance explaining what the user is doing, why, and how to maximize quality.

### Step 1: Career Input (File-Based)

**Guidance:** "We're going to use your resume as the foundation for understanding your experience. The more detail you include here, the better your tailored resumes will be later. Don't worry about formatting or length. Include every project you've led, technologies you've worked with, team sizes, and measurable outcomes. A 5-page detailed CV is better than a 1-page polished resume for this step."

**How it works:**
- Wizard creates `data/profile/cv.md` with a template header and instructions
- Tells the user: "Open ~/jobkit-data/profile/cv.md in any text editor and paste your resume there. Press Enter here when you're done."
- Validates the file has content when the user returns
- This avoids terminal buffer issues with large text pastes

### Step 2: Ideal Job Calibration (File-Based)

**Guidance:** "These reference postings teach the AI what a good match looks like for you specifically. Pick 2-3 roles where you'd genuinely be excited and qualified. The AI will learn your sweet spot from these examples, including the right seniority level, industry fit, and responsibility scope."

**How it works:**
- Wizard creates `data/profile/ideal_jobs.md` with section markers: `## Job 1`, `## Job 2`, `## Job 3`
- User opens the file, pastes job descriptions under each header
- Validates at least 2 job descriptions are populated

### Step 3: Preferences

Quick-fire questions (these are short enough for terminal input):
- Target titles (free text, comma-separated)
- Minimum salary (or "skip")
- Location preference: Remote / Hybrid / On-site / Any
- Geographic preferences (if not fully remote)
- Industries to include or exclude
- Deal-breakers (free text, optional)
- Stores as `data/profile/preferences.json`

### Step 4: Rubric Generation

- AI reads CV + ideal jobs + preferences
- Generates: 2-4 role archetypes with score ceilings, penalty/boost rules, keyword filters
- Presents the rubric to the user in plain English for review and confirmation
- User confirms or requests adjustments via follow-up prompts
- Stores as `data/profile/rubric.json`

### Step 5: LLM Setup

- "Which AI provider do you want to use?"
- **Gemini** (recommended, free): walks through getting API key from Google AI Studio
- **Ollama** (local, private): checks if Ollama is running on the host, suggests models (gemma2, llama3.1)
- **OpenAI**: paste API key
- **Anthropic**: paste API key
- Validates the key/connection works with a test call
- Displays privacy notice: "Your resume and job data will be sent to [provider] for processing. [Provider]'s free tier may use API data for model training. For maximum privacy, use Ollama (local processing, nothing leaves your machine)."
- Stores provider and key in `data/profile/config.json`

## Core Pipeline

Runs on each scan (manual via `jobkit run` or scheduled via launchd/cron).

### Stage 1: Job Discovery

- JobSpy scrapes Indeed, LinkedIn, Glassdoor, ZipRecruiter
- Search terms derived from user's target titles + keywords from rubric
- Configurable via `preferences.json`: sites, search terms, location, `hours_old` (default 24h)
- Optional SOCKS5 proxy support for rate-limit mitigation
- Exponential backoff with randomized jitter on rate-limit responses
- Clear error messaging: "LinkedIn is rate-limiting requests. Next retry in [X] minutes. To reduce this, configure a proxy in `jobkit config`."
- Output: raw job list with title, company, URL, location, description

### Stage 2: Deduplication

- Extracts canonical job ID from JobSpy results (each board has a unique job ID field)
- Falls back to URL with tracking parameters stripped if no job ID available
- Checks against SQLite `seen_jobs` table
- New jobs proceed; duplicates silently skipped
- Title regex filter: only roles matching user's target title patterns pass through

### Stage 3: AI Scoring

- Jobs queued through a rate-limited request queue (default: 10 requests/minute for free-tier Gemini)
- Queue handles 429 responses with exponential backoff and pause/resume
- Each qualifying job scored against user's `rubric.json`
- LLM receives: job description (truncated to 3,000 words, prioritizing Requirements/Qualifications sections) + rubric + CV summary
- Returns: score (1-10), archetype match, penalty/boost breakdown, APPLY/CONSIDER/SKIP recommendation
- Results stored in SQLite with timestamp

### Stage 4: Output Generation

**All qualifying jobs (score 4+):** Markdown note in `output/companies/` with YAML frontmatter and AI summary. No resume generated automatically.

**Note includes:** Score, recommendation, archetype match, key alignment points, full job description text.

### Stage 5: On-Demand Resume + Cover Letter Generation

Resumes are NOT auto-generated during scanning. When the user decides to apply:

```
jobkit resume "Acme Corp - Director of Analytics"
jobkit cover-letter "Acme Corp - Director of Analytics"
```

**Resume generation (two-pass):**

**Pass 1 - Generation:** AI reads job description + full CV + rubric. Generates tailored resume emphasizing relevant experience with active voice, quantified results, and role-specific language.

**Pass 2 - Quality Check (source mapping):** Second AI call reviews against checklist:
- Maps every resume bullet back to a specific sentence in the source CV (unmapped bullets are dropped)
- Verifies every bullet has a measurable result
- Checks summary addresses the job's stated priorities
- Scans for banned words (leverage, utilize, synergy, cutting-edge, robust, streamline, passionate, driven by)
- Validates experience ordering matches the job's priority signals

Failed checks auto-corrected in a third pass. Quality check results appended as a hidden comment in the resume file.

**Output:** Both markdown (.md) and PDF (.pdf) versions saved to `output/resumes/`. PDF generated via weasyprint with a clean, professional CSS template.

**Cover letter generation:** AI generates a short, specific outreach email referencing the matching points from the scoring analysis. Saved as markdown and PDF in `output/cover_letters/`.

## Output Format

### Company Note Schema

```yaml
---
company: Acme Corp
type: Job Post
role: Director of Analytics
score: 8
recommendation: APPLY
date_discovered: 2026-03-04
applied: false
date_applied:
rejection: false
declined: false
ghosted: false
joburl: https://...
location: Remote
salary_range: "$180-220k"
---

##### AI Summary
Score: 8/10 | Archetype: Data & Analytics Strategy Leader

**Why this scores well:** [AI explanation with penalty/boost breakdown]

**Key alignment:** [Bullets matching user experience to requirements]

##### Job Description
[Full scraped job text]
```

Note: Resume and cover letter links are added to the company note when the user generates them via `jobkit resume` / `jobkit cover-letter`.

### Resume File Format

Clean markdown: header with name/contact, summary paragraph tailored to the role, experience section with bullets pulled and reworded from CV to match role's language and priorities. Accompanying PDF with professional styling.

### Cover Letter Format

Short, direct outreach email: specific reference to the company/role, 2-3 alignment points drawn from the scoring analysis, concrete next step. No generic flattery.

## Obsidian Integration (Optional)

`jobkit obsidian-setup [path]` creates a pre-configured vault:

- Copies output contents into vault's `Companies/`, `Resumes/`, and `Cover Letters/` folders
- Installs `Dashboard.md` with Obsidian Bases embeds (In-Flight, To Apply, Waiting to Hear Back, Rejections)
- Includes Dataview queries for score distribution and application volume charts
- Ships `.obsidian/` config with Dataview and Bases plugin settings
- Includes templates for manual job additions and weekly recaps

One-time setup. Subsequent scans output to `output/` folder; user symlinks or copies into vault.

## LLM Provider Layer

Four implementations behind a common interface:

| Provider | Scoring Model | Resume Model | Cost |
|----------|--------------|-------------|------|
| Gemini (default) | gemini-2.0-flash | gemini-2.5-flash | Free tier (~1,500 req/day) |
| Ollama (local) | gemma2 / llama3.1 | gemma2 / llama3.1 | Free (local hardware) |
| OpenAI | gpt-4o-mini | gpt-4o | Pay-per-use |
| Anthropic | claude-haiku | claude-sonnet | Pay-per-use |

Interface: `score_job(job, rubric, cv) -> ScoredJob`, `generate_resume(job, cv, preferences) -> str`, and `generate_cover_letter(job, cv, scoring_result) -> str`.

Provider switchable via `jobkit config --llm-provider gemini`.

### Rate Limiting

All LLM calls go through a centralized request queue (`pipeline/queue.py`):
- Configurable requests-per-minute (default: 10 for Gemini free tier, unlimited for Ollama)
- Exponential backoff on 429 responses
- Queue persists across container restarts (SQLite-backed)
- Progress bar in CLI showing queue depth and estimated completion time

## CLI Commands

| Command | Description |
|---------|-------------|
| `jobkit setup` | Interactive onboarding wizard |
| `jobkit run` | One-time scan: scrape, score, output company notes |
| `jobkit resume <company-role>` | Generate tailored resume for a specific role (markdown + PDF) |
| `jobkit cover-letter <company-role>` | Generate outreach email for a specific role |
| `jobkit schedule` | Install launchd plist (macOS) or cron entry (Linux) for periodic scans |
| `jobkit status` | Last run, jobs found, score distribution, next scheduled |
| `jobkit obsidian-setup [path]` | Create/populate an Obsidian vault |
| `jobkit config` | View/edit preferences, API key, thresholds, LLM provider |
| `jobkit reset` | Wipe profile and start over (with confirmation) |

All commands are `docker run` wrappers. README includes shell aliases for convenience.

## Distribution

- Public GitHub repo (MIT license)
- Docker image published to GitHub Container Registry (ghcr.io)
- GitHub Actions builds image on push to main
- No PyPI package (Docker is the distribution mechanism)
- Anonymous authorship (no personal names in repo, commits, or docs)

## Bootstrap Script (`setup.sh`)

Entry point for non-technical users:

```bash
curl -fsSL https://raw.githubusercontent.com/yourorg/jobkit/main/setup.sh | bash
```

1. Checks if Docker Desktop is installed; if not, opens download page and waits
2. Pulls the `jobkit` Docker image from ghcr.io
3. Creates `~/jobkit-data/` as the local data directory
4. Launches the interactive setup wizard
5. Prints next steps and available commands

## README Structure

1. **What This Is** - One paragraph: what jobkit does, who it's for
2. **How It Works** - Visual pipeline diagram (Discovery > Dedup > Score > Resume > Output)
3. **5-Minute Quickstart** - curl setup.sh, run wizard, first scan
4. **Pipeline Deep Dive** - Technical detail on each stage: how scoring works, what the rubric looks like, how resumes get generated and quality-checked
5. **Tuning Guide** - Scoring thresholds, search terms, target titles, LLM provider, output format, scan frequency. What each knob does and when to turn it.
6. **Privacy & Data Handling** - What data goes where, provider privacy policies, Ollama as the private option
7. **Obsidian Integration** - Optional vault setup, dashboard overview, customization
8. **Configuration Reference** - Every config option with defaults and examples
9. **Troubleshooting** - Common issues (Docker not running, API key expired, rate limiting, scraping blocks, no results)
10. **How It's Built** - Architecture overview for contributors
11. **Credits & Motivation** - Built during a real job search, sharing because it helped

## Technical Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Packaging | Single Docker container | Simplest for non-technical users. One install, one command. |
| Database | SQLite | Zero config, embedded, no separate service. Sufficient for single-user dedup and history. |
| Job scraping | JobSpy | Scrapes public pages (no credentials). Supports 4 boards. Open source. |
| LLM default | Gemini free tier | Zero cost, generous limits, good quality. Lowest barrier to entry. |
| Local LLM | Ollama | Free, private, no API key. Good for Apple Silicon Macs. |
| Resume output | Markdown + PDF (weasyprint) | Markdown for editing, PDF for ATS submission. Both generated automatically. |
| Cover letters | AI-generated alongside resume | Low incremental effort, high value for job seekers. |
| Scheduling | launchd (macOS) / cron (Linux) on host | Survives sleep/restart. No long-lived container. |
| Obsidian | Optional add-on | Don't force a tool dependency. Markdown works everywhere. |
| CLI framework | Typer | Rich terminal UX with minimal code. Type hints for validation. |
| Deduplication | Canonical job ID, not raw URL | Avoids false negatives from tracking parameters in URLs. |
| LLM rate limiting | Centralized queue with backoff | Prevents 429 errors on free tiers. Graceful degradation. |
| Resume generation | On-demand, not automatic | Avoids clutter. User triggers when they decide to apply. |
| Input method | File-based (not terminal paste) | Avoids terminal buffer issues with large text. Better editing experience. |
| Fabrication check | Source mapping (not self-review) | Forces LLM to cite source sentences from CV. Unmapped claims dropped. |
| Privacy | Prominent disclosure during setup | Users informed about data handling per provider. Ollama recommended for sensitive data. |

## Revision History

- **2026-03-04 v1:** Initial design
- **2026-03-04 v2:** Incorporated Gemini adversarial review findings: PDF output, file-based input, rate-limited queue, on-demand resume generation, Ollama support, cover letter generation, launchd scheduling, canonical dedup, source-mapping quality check, privacy disclosure. Removed personal attribution for anonymous publishing.
