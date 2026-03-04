# jobkit - Current State

## Current Focus

Initial implementation complete. All 26 tasks from the implementation plan finished.

## Status

**Done:**
- All 26 implementation tasks complete on `feature/implementation` branch
- 72 tests passing (all mocked, no external API calls)
- Project scaffold with Docker, CI, and bootstrap script
- Full pipeline: scrape -> dedup -> filter -> score -> markdown output
- Resume generation with two-pass quality check
- Cover letter generation with human-review workflow
- PDF rendering via WeasyPrint
- 4 LLM providers: Gemini, Ollama, OpenAI, Anthropic
- Interactive setup wizard with file-based input
- Internal APScheduler for persistent container scheduling
- Optional Obsidian vault setup
- Comprehensive README
- Anonymized example templates
- GitHub Actions CI (pytest + Docker publish)

**In Progress:**
- Branch needs merge/PR to main

## Known Issues

- No integration tests with real LLM providers (all mocked)
- WeasyPrint requires system-level dependencies (handled in Dockerfile but not in local dev)
- JobSpy scraping results depend on external site availability
- No retry mechanism for failed scraping runs (only LLM calls have retry/backoff)

## Next Steps

- Merge feature/implementation branch to main
- Test end-to-end with real Gemini API key in Docker
- Consider adding: batch resume generation, email notifications, web UI
- Publish to PyPI and/or GitHub Container Registry
