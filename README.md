# PICT Live MCP Server

Live MCP access to the public PICT Interview Room at https://www.pict.live.

## Architecture

MCP client -> FastMCP -> live client -> Redis/in-memory TTL cache -> Playwright Chromium -> pict.live -> HTML extractor -> Pydantic -> MCP response.

The runtime does not use a hardcoded interview dataset. Experience URLs are discovered from the live site's sitemap and public home/feed/company pages, then rendered and parsed.

## Tools

- refresh_live_data
- search_company
- get_candidate_interviews
- get_company_questions_by_topic
- check_company_experience
- get_interview
- get_profile
- get_comments
- search_role
- search_technology
- compare_interviews
- latest_experiences
- company_statistics
- search_keyword
- summarize_interview
- extract_questions

## Local setup

PowerShell:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    playwright install chromium
    python main.py

Tests:

    python -m pytest tests/ -v

Optional Redis:

    docker compose up redis -d

## Data correctness

The server does not invent CGPA, offer rate, difficulty, role, dates, or other source fields. If a field is not exposed by the source page, it remains null.

Analytics are computed only from records observed from the live site. The get_interview tool never falls back to an unrelated role.

## Responsible crawling

The crawler uses bounded Playwright concurrency and a TTL cache to avoid repeatedly requesting the same public pages. Use a reasonable cache TTL and concurrency when deploying.
