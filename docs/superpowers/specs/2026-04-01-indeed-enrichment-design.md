# Indeed Description Enrichment

## Problem

`python-jobspy` frequently returns Indeed job listings with empty descriptions. Indeed's anti-scraping measures block the library's description fetch, but titles, companies, and URLs come through fine. These descriptionless jobs flow silently into the LLM scorer, which scores them blind, producing unreliable results and wasting API calls.

## Solution

Add a description enrichment step to the pipeline that fetches Indeed job pages directly and extracts the description when `python-jobspy` returns it empty.

## Design Decisions

- **Indeed-only to start.** LinkedIn and ZipRecruiter descriptions come through reliably. Expand later if needed.
- **Score anyway on failure.** If enrichment fails, the job continues through the pipeline with whatever data it has. No jobs are dropped.
- **Enrich after dedup and title filter.** Only fetch descriptions for jobs that survived dedup and title filtering. This avoids wasting HTTP requests (and risking IP bans) on duplicates and irrelevant titles.

## Component: `src/pipeline/enricher.py`

### Public Interface

```python
@dataclass
class EnrichmentResult:
    enriched: int   # jobs that got a description filled in
    failed: int     # jobs where fetch/parse failed
    skipped: int    # already had descriptions or not from Indeed

def enrich_descriptions(jobs: list[JobResult]) -> EnrichmentResult:
    """Fetch descriptions for Indeed jobs missing them. Modifies jobs in place."""
```

### Extraction Strategy

Two strategies tried in order for each job:

1. **JSON extraction.** Indeed embeds job data in a `window._initialData` JavaScript object in the page source. Regex extracts this JSON blob, parses it, and walks the structure for the description field. This works without JavaScript rendering because the data is server-side rendered into a `<script>` tag.

2. **HTML fallback.** If JSON extraction fails, BeautifulSoup looks for `div#jobDescriptionText`, Indeed's legacy description container that persists on some page variants.

If both fail, the job keeps its empty description and moves on.

### Fetch Behavior

- Uses `httpx` (already a dependency) with a 10-second timeout (total request timeout, covering connect + read).
- 2-second delay between fetches to avoid rate limiting.
- Each fetch is independently try/excepted. One failure does not stop the batch.
- Sets a browser-like User-Agent header to reduce blocking.
- **Bot detection:** Checks HTTP status codes and page content for signs of blocking (403, captcha pages, "Security Measure" titles). Blocked responses count as failures, not parse attempts.
- **Failure threshold warning:** If more than 50% of enrichment attempts fail (and total attempts > 3), logs a loud warning indicating Indeed may be blocking requests. This surfaces broken extraction early rather than degrading silently.
- **Progress logging:** For batches larger than 5, logs progress every 5 jobs (e.g., "Enriching 5/20...").

## Pipeline Integration

### Placement in `runner.py`

```
Scrape -> Dedup -> Title Filter -> Enrich (new) -> Score -> Output
```

The runner calls `enrich_descriptions()` on the filtered job list (after dedup and title filter, before scoring), then logs a one-line summary:

```
Enriched 3/5 Indeed jobs with missing descriptions (2 failed)
```

### Data Flow

- `enrich_descriptions()` modifies `JobResult.description` in place.
- No database schema changes needed.
- No new configuration options. The enrichment runs automatically when Indeed jobs have empty descriptions.

## Dependencies

- **New:** `beautifulsoup4` added to `pyproject.toml`
- **Existing:** `httpx` (already present)

## Testing

All tests use mocked HTTP responses. No live Indeed requests in tests.

| Test Case | What It Validates |
|---|---|
| JSON extraction happy path | Parses `window._initialData` and fills description |
| HTML fallback happy path | Falls through to `div#jobDescriptionText` when JSON missing |
| Both strategies fail | Job passes through with empty description unchanged |
| Timeout / HTTP error | Graceful failure, job unchanged |
| Non-Indeed jobs skipped | Only jobs with `site == "indeed"` are candidates |
| Already has description | Jobs with existing descriptions are skipped |
| Mixed batch | Correct counts in EnrichmentResult for enriched/failed/skipped |
| Bot detection (403/captcha) | Counts as failure, not a parse attempt |
| Failure threshold warning | Logs warning when >50% of attempts fail (n > 3) |
