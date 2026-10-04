# PICT Live MCP Server - Operating Guide

The server reads the public PICT Interview Room at https://www.pict.live. Runtime interview data is discovered and fetched live; there is no mock interview dataset in the runtime path.

## Tools

1. refresh_live_data - force a fresh live crawl
2. search_company - current experiences for a company
3. get_candidate_interviews - experiences by author
4. get_company_questions_by_topic - questions matching company and topic
5. check_company_experience - company existence with safe fuzzy matching
6. get_interview - company + role lookup without unrelated fallback
7. get_profile - profile derived from indexed live experiences
8. get_comments - comments parsed from a live experience
9. search_role - role search
10. search_technology - technology/topic search
11. compare_interviews - compare observed live company data
12. latest_experiences - newest indexed experiences
13. company_statistics - computed statistics from observed records
14. search_keyword - BM25 search over live records
15. summarize_interview - deterministic, source-grounded summary
16. extract_questions - questions from a live experience

## Local setup

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    playwright install chromium
    python main.py

Tests:

    python -m pytest tests/ -v

Optional Redis:

    docker compose up redis -d

## Cache and crawling

Redis is preferred. If Redis is unavailable, the cache manager falls back to an in-memory TTL cache and periodically retries Redis.

Experience data is cached for CACHE_TTL_SECONDS. A force refresh does not overwrite the cached dataset when the live crawl is incomplete.

Live discovery uses the public sitemap when available and supplements it with the home, feed, and company directory pages. Playwright concurrency is bounded by MAX_CONCURRENT_TABS, and requests are restricted to the configured PICT Live host.
