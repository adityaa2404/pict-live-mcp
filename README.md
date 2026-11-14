# PICT Interview Agent (MCP) — Lean Rebuild

A small MCP server that stores PICT interview experiences in a local SQLite database, crawls pict.live with **Crawl4AI only**, and exposes seven focused tools plus one bounded LangGraph agent for company-specific campus interview preparation.

This is an independent educational project. It is not owned, operated, sponsored, or endorsed by PICT or pict.live. Interview reports are first-person submissions, not official company statements or guarantees about future interview rounds.

## What this version optimizes for

- **The MCP server answers questions; the CLI crawls.** Large crawls run outside the server and can continue from stored page state.
- **One source of truth:** SQLite stores page state, complete parsed experiences, and the FTS5 index.
- **One fetch path:** Crawl4AI handles sitemaps, company pages, and interview pages. There is no parallel HTTPX or custom browser manager.
- **Seven tools, clear contracts:** compact search cards first, full records only when requested.
- **One genuinely agentic graph:** LangGraph decides whether evidence is sufficient, whether to rewrite a search, or whether to run one bounded company crawl.
- **No fabricated data:** missing fields stay null/empty; prep briefs include original source URLs.
- **Privacy by minimization:** author profiles, author names, email addresses, and CGPA are not part of the stored Interview model or MCP tools.

## Architecture

~~~mermaid
flowchart LR
    subgraph Offline["Offline crawl"]
        CLI["python -m pict_mcp.cli"] --> DISC["discovery.py"]
        DISC --> CRAWL["crawler.py · Crawl4AI"]
        CRAWL --> PARSE["parser.py"]
        PARSE --> STORE[("SQLite · pages + experiences + FTS5")]
    end
    subgraph Online["MCP server"]
        CLIENT["Copilot / MCP client"] --> SERVER["FastMCP · server.py"]
        SERVER --> TOOLS["7 tools"]
        TOOLS --> STORE
        TOOLS --> AGENT["LangGraph prep agent"]
        AGENT --> STORE
        AGENT -. "one company, max 20 pages / 60 sec" .-> CRAWL
        AGENT -. optional .-> LLM["LangChain chat model"]
    end
    REDIS[("Optional Redis · seen-state only")] -.-> STORE
~~~

**Offline:** cli.py calls discovery, then the regular async ingestion function. Each page is recorded as soon as it is parsed, rejected, or fails. A later run skips fresh parsed pages and retries eligible failures.

**Online:** server.py reads SQLite. It never runs a bulk refresh. prepare_for_company is the only server tool that can crawl; it targets one company and has hard page/time limits.

## Project layout

~~~
pict-live-mcp/
├── README.md
├── requirements.txt
├── pyproject.toml
├── .env.example
├── .gitignore
├── data/                         # local SQLite files; gitignored
├── src/pict_mcp/
│   ├── config.py
│   ├── models.py
│   ├── parser.py
│   ├── discovery.py
│   ├── crawler.py
│   ├── robots.py
│   ├── store.py
│   ├── store_search.py
│   ├── store_utils.py
│   ├── seen.py
│   ├── ingest.py
│   ├── cli.py
│   ├── analytics.py
│   ├── server.py
│   └── agent/
│       ├── brief.py
│       ├── checkpointing.py
│       ├── graph.py
│       ├── llm.py
│       ├── nodes.py
│       └── state.py
├── eval/
│   ├── questions.yaml
│   └── run_eval.py
└── tests/
~~~

Runtime databases, checkpoints, evaluation reports, and .env are not committed.

## Data model and storage

SQLite uses the standard library sqlite3. It contains three logical pieces.

### pages

One row per canonical URL, including URLs that have not produced an experience.

| Field | Meaning |
|---|---|
| url | Canonical URL and primary key |
| status | discovered, parsed, rejected, or failed |
| content_hash | SHA-256 fingerprint of the stored Interview JSON |
| fail_count | Consecutive parser/fetch failure count |
| last_error | Latest bounded failure detail |
| first_seen_at | First discovery time |
| last_checked_at | Most recent processing attempt |
| last_changed_at | Most recent content change |

### experiences

One row per parsed experience. The complete trimmed Interview model is stored as JSON so get_experience works offline and does not re-fetch a page.

The model retains company, role, branch, batch, date, mode, location, rounds, technologies, questions, tips, comments, and source URL. It intentionally excludes author-profile fields and CGPA.

### exp_fts

An FTS5 virtual table indexes company, role, technologies, questions, round descriptions, and tips. Queries are tokenized and quoted before they are sent to FTS5. Search uses SQLite bm25() ranking when a text query is present.

On startup, SQLite creates the FTS5 virtual table. If your Python SQLite build does not include FTS5, initialization fails rather than silently falling back to a different search engine.

## Incremental crawl and seen-state

A URL is eligible when it is new, still discovered, eligible for a retry (fewer than three failures), stale (older than REVISIT_HOURS), or explicitly included in a requested company crawl.

A company-specific refresh deliberately rechecks that company's pages, even if previously parsed. A normal crawl skips recently checked parsed pages.

The default seen-state implementation is the SQLite pages table. If REDIS_URL is set, the optional Redis implementation mirrors seen-state as one hash per URL plus a set of URL hashes. Redis is **not** a search index and does not store experience content. Use SQLite for local single-user use.

## Crawling with Crawl4AI only

The same Crawler instance is shared throughout a CLI crawl or one agent invocation.

- Chromium is started once and closed after the operation.
- Requests are restricted to the configured pict.live host; external links and cross-host redirects are refused.
- Concurrency defaults to 2 and request starts are separated by a minimum host delay.
- Fetches use domcontentloaded, a bounded timeout, Crawl4AI cache bypass, and a small retry budget.
- Crawl4AI check_robots_txt=True is enabled for normal requests.
- A small preflight policy also parses robots rules itself. It treats an unreachable or server-error robots file as a crawl denial (fail closed); explicit 404/410 is treated as unavailable. This is intentionally stricter than Crawl4AI's documented built-in behavior when robots.txt cannot be fetched. The policy is cached for the crawler lifetime.

The robots preflight and browser fetch both use Crawl4AI; there is no second HTTP client. Python's standard-library RobotFileParser handles policy parsing.

Crawl4AI documents its built-in robots behavior in the [advanced features guide](https://docs.crawl4ai.com/advanced/advanced-features/). The distinction between an unavailable and unreachable robots file is described in [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html).

## Discovery

Discovery has two complementary sources:

1. sitemap.xml (including nested sitemap indexes): collect same-host URLs whose path contains /single/.
2. /companies and each company detail page: collect same-host /single/ links and retain the interview count advertised on the company card.

The full CLI crawl unions sitemap and company-page URLs. The report includes expected-versus-found company coverage and discovery errors. crawl-company and the agent use a targeted discovery helper: they fetch the company listing and only the selected company's detail page.

## CLI

### Windows PowerShell

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
crawl4ai-setup
Copy-Item .env.example .env
python -m pict_mcp.cli crawl --max 50
python -m pict_mcp.cli stats
~~~

### macOS / Linux

~~~bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
crawl4ai-setup
cp .env.example .env
python -m pict_mcp.cli crawl --max 50
python -m pict_mcp.cli stats
~~~

Useful commands:

~~~bash
python -m pict_mcp.cli crawl --max 100
python -m pict_mcp.cli crawl-company "Zensar"
python -m pict_mcp.cli crawl-company "Persistent" --max 20
python -m pict_mcp.cli stats
~~~

A crawl report includes discovered and eligible URL counts, pages attempted, records extracted, parser rejections, fetch failures, pages deferred by the page budget, per-company expected/found coverage, and a complete flag. A run is not complete when pages were deferred or failed/rejected.

## MCP tools

The server exposes exactly seven tools.

| Tool | Inputs | Returns |
|---|---|---|
| search_experiences | query, optional company, role_family, batch, limit | Compact cards with IDs, source URLs, company, role, batch, branch, date, and technologies |
| get_experience | id or url, optional include | Full stored record or selected rounds/questions/tips/comments |
| list_companies | optional min_count | Observed company names and experience counts |
| company_overview | company, optional topic | Experience count, roles, average rounds, common technologies, questions, and sources |
| compare_companies | company_a, company_b | Side-by-side observed metrics and common/different technologies |
| data_status | none | Experience count, page status counts, and last crawl time |
| prepare_for_company | company, optional role, focus | Source-grounded prep brief, source URLs, and a short agent trace |

All limits are clamped. Empty searches return a clear message. Statistics describe the sample in the local database; they are not official company hiring data.

### Local MCP server

~~~powershell
python -m pict_mcp.server
~~~

The default transport is stdio. For VS Code, point an MCP server entry to the virtual environment's Python executable and use -m pict_mcp.server:

~~~json
{
  "servers": {
    "pict-interviews": {
      "type": "stdio",
      "command": "D:/projects/pict-live-mcp/.venv/Scripts/python.exe",
      "args": ["-m", "pict_mcp.server"]
    }
  }
}
~~~

Do not commit a personal .mcp.json containing local machine paths.

### Optional HTTP transport

Set MCP_TRANSPORT=http, HOST, PORT, and a strong MCP_AUTH_TOKEN in the local .env, then run:

~~~bash
python -m pict_mcp.server
~~~

The HTTP ASGI app is wrapped in a bearer-token check. Do not expose it publicly without TLS, authentication, rate limits, persistent storage, and permission/terms review for your intended use. A tunnel does not replace authentication. Check whether your ChatGPT plan currently supports custom MCP connectors before attempting that client setup.

## The LangGraph preparation agent

prepare_for_company(company="Zensar", role="backend") runs a conditional graph.

~~~mermaid
flowchart TD
    START([Start]) --> PLAN[Plan initial query]
    PLAN --> RETRIEVE[Search SQLite FTS5]
    RETRIEVE --> GRADE{Enough evidence?}
    GRADE -->|yes| SYNTH[Synthesize with sources]
    GRADE -->|too few, attempts left| REWRITE[Broaden query]
    REWRITE --> RETRIEVE
    GRADE -->|no evidence and not crawled| CRAWL[One company-only crawl]
    CRAWL --> RETRIEVE
    GRADE -->|still no evidence| GIVEUP[Honest no-data response]
    SYNTH --> END([End])
    GIVEUP --> END
~~~

The graph's hard limits are:

- At most 3 retrieval attempts.
- At most 1 company-targeted crawl.
- At most AGENT_CRAWL_MAX_PAGES experience pages (default 20, hard maximum 100).
- At most AGENT_CRAWL_TIMEOUT_SECONDS for discovery plus crawling (default 60 seconds).

The grading step is deterministic: three or more unique hits are enough; one or two hits cause a bounded rewrite attempt; zero hits can trigger the single company crawl if enabled. If evidence remains unavailable, the agent says so and returns nearby known company names.

When a model is configured, LangChain uses structured output for the Brief shape. Without a model, the graph still plans, retrieves, grades, rewrites, and crawls; synthesis returns grouped evidence with source URLs. LLM-generated source URLs are replaced with the exact URLs from retrieved records, and model errors fall back to deterministic evidence output.

LangGraph state is checkpointed to data/checkpoints/langgraph.sqlite3. Checkpoints aid inspection and future resume/approval functionality; they do not by themselves prove a crawl succeeded.

## Configuration

The main environment settings are in .env.example.

| Setting | Default | Meaning |
|---|---|---|
| PICT_BASE_URL | https://www.pict.live | Allowed source host |
| CRAWL_USER_AGENT | descriptive project UA | User-Agent for source requests |
| CRAWL_CONCURRENCY | 2 | Maximum concurrent experience fetches |
| CRAWL_MIN_DELAY_SECONDS | 0.5 | Minimum time between request starts |
| CRAWL_TIMEOUT_MS | 30000 | Per-page navigation timeout |
| REVISIT_HOURS | 24 | When parsed pages become stale |
| DB_PATH | data/pict.sqlite | SQLite database |
| REDIS_URL | unset | Optional seen-state mirror only |
| MCP_TRANSPORT | stdio | stdio or http |
| HOST / PORT | 127.0.0.1:8000 | HTTP bind address |
| MCP_AUTH_TOKEN | unset | Required for HTTP |
| AGENT_CRAWL_MAX_PAGES | 20 | One-company agent crawl cap |
| AGENT_CRAWL_TIMEOUT_SECONDS | 60 | One-company agent crawl time cap |
| LLM_PROVIDER / LLM_MODEL | unset | Optional LangChain model |

For optional Redis:

~~~powershell
pip install -e ".[redis]"
~~~

For local Ollama, install the Ollama application separately, pull a model, install pip install -e ".[ollama]", and configure LLM_PROVIDER=ollama plus LLM_MODEL. Other LangChain-supported providers require their own integration package and credentials.

## Tests and evaluation

### Unit tests

Tests are network-free. They cover:

- Current PICT article HTML fixtures and non-experience rejection.
- URL canonicalization and same-host discovery.
- SQLite upserts, content hashes, FTS5 queries, and seen-state retry/staleness rules.
- Crawl4AI host rejection and robots allow/disallow/unreachable behavior.
- Sitemaps/company discovery and per-page ingest persistence.
- LangGraph evidence retrieval, bounded retries, one-crawl cap, and SQLite checkpoint persistence.
- MCP tool registration through fastmcp.Client.

Run:

~~~bash
python -m pytest -q
python -m compileall -q src tests eval
python -m pip check
~~~

### Evaluation set

eval/questions.yaml contains representative company/role/topic prompts plus an unknown-company case. Run against the local database without network access:

~~~bash
python eval/run_eval.py --no-crawl
~~~

Allow a targeted company crawl on empty results:

~~~bash
python eval/run_eval.py
~~~

The report compares plain-search hit rate with agent hit rate and records source counts, average graph steps, questions that needed a crawl, and per-question traces. Results are written to reports/eval.json (gitignored). **No evaluation score is claimed until you run this against a populated database and commit the measured results.**

## Responsible use and things to verify

- Follow pict.live's robots rules, terms, usage policies, and applicable law. Do not bypass access controls or a robots denial.
- Obtain permission from pict.live's owners before hosting a shared interface or redistributing source content.
- Preserve source URLs in answers. Do not present individual reports as official company guidance.
- Avoid publishing the local database. Comments are source text and may themselves contain personal details even though author profile/CGPA fields are not modeled.
- For hosted deployment, use authentication, TLS, rate limits, bounded agent crawls, and persistent storage. Decide who pays for LLM calls before enabling a hosted provider.
- Verify Crawl4AI's robots behavior and the current FastMCP HTTP/connector details whenever upgrading those dependencies.
- The site may change its HTML. Keep representative saved HTML fixtures and update parser tests when the page template changes.

## Why the design is intentionally small

The MCP server should be a fast read interface, not a job runner. SQLite is sufficient for local storage and full-text retrieval. A single polite browser path is easier to reason about than multiple fetchers. Redis is only an optional shared seen-state layer. LangGraph belongs where the model/system must choose what to do next—the company prep agent—not around deterministic crawl loops.

Only claim improvements that have been measured. A useful future resume metric is the agent hit-rate improvement over plain FTS5 retrieval on the fixed evaluation set.
