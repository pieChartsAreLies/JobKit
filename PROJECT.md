# jobkit

## Goal

Open-source job search automation toolkit that any non-technical Mac user can download and run in Docker. Scrapes job boards via JobSpy, scores roles against a personalized rubric using AI, generates tailored resumes and cover letters, and outputs Obsidian-compatible markdown.

## Tech Stack

- **Language:** Python 3.11+
- **CLI:** Typer with Rich
- **LLM Providers:** Gemini (default, free), Ollama (local/private), OpenAI, Anthropic
- **Scraping:** python-jobspy (public job board pages, no credentials)
- **PDF:** WeasyPrint (markdown to PDF with CSS templates)
- **Database:** SQLite with WAL mode (dedup, run history)
- **Models:** Pydantic v2
- **Scheduling:** APScheduler (in-container, persistent)
- **Packaging:** Docker single-container, docker-compose
- **CI:** GitHub Actions (pytest + Docker build)

## Architecture

```
src/
  cli/          # Typer commands, setup wizard, scheduler
  llm/          # Abstract base + 4 providers (Gemini, Ollama, OpenAI, Anthropic)
  output/       # Markdown rendering, Obsidian vault setup
  pipeline/     # Scraper, filter, scorer, dedup, queue, resume/cover letter gen, PDF
  profile/      # Pydantic models, rubric builder
  prompts/      # System prompts for scoring, resume, cover letter, rubric gen
templates/      # CSS for resume and cover letter PDFs
examples/       # Anonymized reference templates
obsidian-vault/ # Dashboard and weekly recap templates
```

**Data flow:** Scrape -> Dedup -> Title Filter -> AI Score -> Markdown Output -> (optional) Resume/Cover Letter -> (optional) PDF

**Key directories at runtime:** `~/jobkit-data/` mounted as `/data` in Docker, containing profile/, db/, output/, companies/.

## Constraints

- No credentials required for scraping (JobSpy uses public pages)
- Anonymous authorship: no personal names, company names, or identifying info anywhere in repo
- Cover letters generate to markdown first; user reviews before PDF render (human-in-the-loop)
- Resume generation includes two-pass quality check (source-mapping audit)
- All LLM tests are mocked; no real API calls in test suite
- Docker-first: designed to run as persistent container, not bare metal

## Decisions Log

- 2026-03-04: Chose Gemini as default LLM provider (free tier, good quality for scoring)
- 2026-03-04: SQLite WAL mode over plain SQLite to prevent concurrent access locks
- 2026-03-04: APScheduler inside container instead of host-side launchd/cron (portable)
- 2026-03-04: Human-review-before-PDF for cover letters (catch hallucinations/tone issues)
- 2026-03-04: File-based wizard input instead of terminal paste (better UX for long text)
- 2026-03-04: WeasyPrint for PDF rendering (pure Python, no external dependencies like wkhtmltopdf)
- 2026-03-04: Obsidian vault setup as optional feature, not required
- 2026-03-04: Title filter with leadership keyword override (don't exclude "Director of Data Science" just because "science" is an exclude term)
