# PICT Live MCP Server

An independent hobby project that exposes the public PICT Interview Room
([pict.live](https://www.pict.live)) through the Model Context Protocol (MCP).
It lets an MCP client such as VS Code Copilot Chat search and inspect current
public interview experiences without maintaining a hardcoded interview
dataset.

## Important attribution and disclaimer

This project is not owned, operated, sponsored, or endorsed by PICT or
pict.live.

All interview experiences, questions, answers, profile information, comments,
company names, branding, and other source content belong to **pict.live and
the users who posted that content**. This repository does not claim ownership
of that data. It only provides a hobby-built MCP integration that reads
publicly available pages from pict.live at runtime.

Please treat pict.live as the source of truth and follow its terms, usage
policies, and applicable laws when running this project. The project author is
not responsible for the accuracy, availability, completeness, or continued
publication of any source content. Interview experiences are personal reports,
not official company statements or guarantees about an interview process.

## What this server does

The server:

1. Starts a Python FastMCP server over stdio.
2. Discovers public interview URLs from the pict.live sitemap, home/feed pages,
   and company directory pages.
3. Fetches static pages over HTTP first, subject to robots.txt and per-host
   request spacing; uses shared Crawl4AI Chromium for JavaScript-dependent pages.
4. Extracts interview, round, question, profile, and comment fields from the
   returned HTML.
5. Validates the extracted records with Pydantic models.
6. Caches the live index using Redis when available, with an in-memory TTL
   fallback.
7. Provides search, analytics, profile, question, and source-grounded
   summarization tools through MCP.

The server does not invent missing source values. If a value is not available
on the source page, it remains absent or `null` in the returned data.

## Architecture
~~~mermaid
flowchart TD
    subgraph Client["MCP Client"]
        VSCode["VS Code Copilot Chat"]
        Config[".mcp.json"]
    end
    subgraph Runtime["Python MCP Runtime"]
        Stdio["stdio transport"]
        FastMCP["FastMCP server"]
        Tools["Registered MCP tools"]
        LiveClient["PICTLiveClient"]
        Search["SearchEngine"]
        Analytics["AnalyticsService"]
        Summary["SummarizerService"]
        Models["Pydantic schemas"]
    end
    subgraph Crawl["Crawling and Parsing"]
        Navigation["NavigationEngine"]
        Browser["Shared Crawl4AI runtime"]
        Chromium["Playwright Chromium"]
        Extractor["ExtractorEngine"]
    end
    subgraph Cache["Cache Layer"]
        CacheManager["CacheManager"]
        Redis[("Redis 7")]
        Memory[("In-memory TTL cache")]
    end
    subgraph Source["Public Source"]
        PictLive["pict.live"]
    end

    VSCode -->|"MCP messages"| Stdio
    Config -->|"launches"| Stdio
    Stdio -->|"starts"| FastMCP
    FastMCP -->|"registers"| Tools
    Tools -->|"delegates"| LiveClient
    Tools -->|"searches"| Search
    Tools -->|"calculates"| Analytics
    Tools -->|"summarizes"| Summary
    LiveClient -->|"returns models"| Models
    LiveClient -->|"uses"| CacheManager
    LiveClient -->|"fetches through"| Navigation
    Navigation -->|"opens bounded pages"| Browser
    Browser -->|"renders"| Chromium
    Chromium -->|"HTTPS requests"| PictLive
    Navigation -->|"passes HTML"| Extractor
    Extractor -->|"validates"| Models
    CacheManager -->|"preferred"| Redis
    CacheManager -.->|"fallback"| Memory
~~~


### Technology Stack Summary

| Layer | Technology | Version | Purpose |
|---|---|---|---|
| MCP runtime | Python | 3.12 container and CI target | Runs the server process |
| MCP framework | FastMCP | 2.x | Registers tools and serves stdio MCP |
| HTTP fetch | HTTPX | 0.27 or newer | Fetches server-rendered HTML before browser fallback |
| Browser automation | Crawl4AI AsyncWebCrawler + Chromium | 0.9.5 or newer | Renders JavaScript-dependent public pages |
| HTML parsing | BeautifulSoup and lxml | 4.12 and 5.x or newer | Discovers URLs and extracts fields |
| Data validation | Pydantic | 2.10 or newer | Validates interview and result models |
| Search | rank-bm25 | 0.2 or newer | Ranks keyword searches |
| Cache | Redis | 7 Alpine in Compose | Stores TTL JSON data |
| Fallback cache | Python memory | Runtime local | Keeps data available if Redis is unavailable |
| Configuration | pydantic-settings and dotenv | 2.7 and 1.0 or newer | Loads environment configuration |

### How data is fetched

The live crawl is implemented in
[`app/services/live_client.py`](./app/services/live_client.py):

- The configured base URL defaults to `https://www.pict.live`.
- Sitemap discovery starts at `/sitemap.xml` and follows same-host sitemap
  indexes.
- The server also checks the public home page, `/feed`, and `/companies`
  pages for experience links.
- Company directory links that advertise interviews are opened to find
  additional experience pages.
- Only same-host URLs are allowed. Navigation outside the configured
  pict.live host is rejected.
- `CrawlPolicy` checks robots.txt, applies a descriptive User-Agent, serializes
  requests per host, and observes Crawl-delay, Request-rate, and Retry-After.
- The shared runtime tries static HTTP responses first and uses Crawl4AI/Chromium
  when a response is a JavaScript shell or the HTTP transport is unavailable.
- PICT interview-detail pages retain ETag and Last-Modified validators in the
  durable source registry; conditional requests can reuse cached HTML on HTTP 304.
- `ExtractorEngine` parses the HTML with BeautifulSoup and lxml.
- Extracted values are validated as `Interview`, `RoundDetail`, `Profile`,
  and `Comment` models in
  [`app/models/schemas.py`](./app/models/schemas.py).
- A normal request uses the cached index when available. The
  `refresh_live_data` tool forces a fresh crawl.

### Caching

[`CacheManager`](./app/cache/manager.py) prefers Redis for shared TTL JSON
cache data. It always keeps a local in-memory copy so the server can continue
using previously loaded data when Redis is unavailable. Redis is optional for
local development; without it, the in-memory fallback is used.

The crawler uses bounded concurrency and caching to avoid repeatedly fetching
the same public pages. It is not a mirror or a permanent archive of pict.live.

### Persistent source index and frontier

The optional persistent source index stores canonical source URLs, freshness,
extraction status, content fingerprints, and compact searchable projections.
It does not retain permanent copies of page HTML. Configure `INDEX_REDIS_URL`
with a dedicated, eviction-disabled Upstash/Redis database to share this index
across MCP processes. Without it, local development uses an in-process
fallback.

The agentic crawler places discovered URLs into a separate priority frontier.
Configure `CRAWL_REDIS_URL` to a dedicated Redis/Upstash database with
eviction disabled: pending URLs and active processing leases must not be
evicted like cache entries. Configure `CACHE_REDIS_URL` separately to the
evictable database used for HTML and query-result TTL data. The cache no
longer silently reuses the frontier database when `CACHE_REDIS_URL` is
unset; without an explicit cache URL it uses the local Redis host/database
settings or its in-memory fallback.

Unknown and previously unparsed URLs are prioritized; `refresh_live_data`
can also receive `priority_company` to prioritize that company's indexed
URLs. Use `search_source_index` for compact persistent-projection search.
When an explicitly filtered company is absent from the index, the server
verifies it against PICT's directory, performs a bounded freshness-aware
targeted crawl, synchronizes Upstash Search when enabled, and retries before
returning no results. Use `source_index_status` to inspect index, frontier,
and cache backend connectivity and durability mode.

The original candidate, role, technology, keyword, company-analytics, and
interview-ID tools now query compact source projections first. Full experience
pages are fetched only for the selected records that require round details,
questions, or comments. Existing v1 projections are upgraded with author,
date, and interview-ID metadata the first time a metadata-dependent tool is
used; successfully upgraded records are written back as v2 projections.

## Exposed MCP tools

The server exposes the original 16 PICT Live tools plus agentic crawl,
resume, inventory, and inspection tools through
[`app/tools/mcp_tools.py`](./app/tools/mcp_tools.py).

| Tool | Arguments | Description |
|---|---|---|
| `refresh_live_data` | `max_pages`, `run_id`, `priority_company` optional | Run a prioritized fresh crawl and return diagnostics. |
| `search_source_index` | `query`, filters optional | Search compact persistent source projections; recover a missing company with a bounded targeted crawl. |
| `source_index_status` | None | Report source-index and crawl-frontier backend status. |
| `source_index_reconcile` | None | Repair derived URL, company, interview-ID, and registry mappings from durable page projections. |
| `search_company` | `company` | Find current experiences for a company using exact, partial, or close matching. |
| `get_candidate_interviews` | `candidate_name` | Find experiences authored by a candidate. |
| `get_company_questions_by_topic` | `company`, `topic` | Return source questions matching a company and topic. |
| `check_company_experience` | `company` | Check whether the live index contains a company and report roles and authors. |
| `get_interview` | `company`, `role` | Return the newest matching interview for the requested company and role; it does not return an unrelated fallback. |
| `get_profile` | `username_or_email` | Build a candidate profile from live indexed source records and a public profile page when available. |
| `get_comments` | `interview_id` | Return comments parsed from one live experience. |
| `search_role` | `role` | Search current experiences by role. |
| `search_technology` | `tech` | Search technologies, topics, round names, descriptions, and tips. |
| `compare_interviews` | `company_a`, `company_b` | Compare observed experience counts, average rounds, and available topics. |
| `latest_experiences` | `limit` optional | Return the newest indexed experiences, capped at 100 results. |
| `company_statistics` | `company` | Calculate observed statistics for a company. Unknown fields remain unavailable rather than being guessed. |
| `search_keyword` | `query` | Run BM25 keyword search over indexed source content. |
| `summarize_interview` | `interview_id` | Produce a deterministic summary based only on extracted rounds, tips, and questions. |
| `extract_questions` | `interview_id` | Return questions extracted from one current experience. |

### Tool behavior and data correctness

- Search and analytics operate only on records observed from pict.live.
- `get_interview` requires the requested company and role to match; it does
  not silently substitute another role.
- `summarize_interview` is source-grounded and deterministic. It does not
  generate an invented outcome, recommendation, difficulty, or offer result.
- Offer rates, difficulty, CGPA, dates, roles, and other fields are reported
  only when supported by the live source data.
- Empty or invalid required inputs return the tool's documented empty or error
  response rather than causing an unrelated search.

## Requirements

- Python 3.12 or newer
- Crawl4AI 0.9.5 or newer (Chromium setup via `crawl4ai-setup`)
- Ollama is optional for deterministic crawling and required for local-model fallback/QA
- Redis 7 or newer is optional
- SQLite stores LangGraph checkpoints locally; persist its data directory
  across restarts, and use shared checkpoint storage for multi-instance deployments
- An MCP-compatible client

## Local setup on Windows

From PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
crawl4ai-setup
python main.py
```

The server uses stdio, so it normally stays running as a child process of the
MCP client rather than exposing an HTTP port.

### VS Code MCP configuration

Add a server entry to `.mcp.json`. Update the paths for your local Python
environment:

```json
{
  "mcpServers": {
    "pict-live": {
      "type": "stdio",
      "command": "D:\\path\\to\\pict-live-mcp\\venv\\Scripts\\python.exe",
      "args": [
        "D:\\path\\to\\pict-live-mcp\\main.py"
      ]
    }
  }
}
```

The checked-in local configuration is
[`.mcp.json`](./.mcp.json). It contains machine-specific paths and may need to
be adjusted on another computer.

## Optional Redis setup

To run Redis with Docker Compose:

```powershell
docker compose up redis -d
```

The full Compose setup starts both the MCP server and Redis:

```powershell
docker compose up --build
```

The container configuration is in [`docker-compose.yml`](./docker-compose.yml).
The server is configured to use `redis` as the Redis hostname inside Compose.

## Configuration

Configuration is loaded from environment variables or an optional `.env` file.
See [`.env.example`](./.env.example):

| Variable | Default | Description |
|---|---|---|
| `PICT_LIVE_BASE_URL` | `https://www.pict.live` | Allowed source host and crawl base URL. |
| `HEADLESS` | `true` | Run Chromium headlessly. |
| `BROWSER_TIMEOUT_MS` | `30000` | Browser navigation timeout in milliseconds. |
| `MAX_CONCURRENT_TABS` | `5` | Legacy PICT fetch limit; shared Crawl4AI also uses `CRAWL_CONCURRENCY`. |
| `CRAWL_CONCURRENCY` | `2` | Shared browser fetch concurrency. |
| `AGENT_MAX_PAGES` | `25` | Maximum pages per Placed-27 refresh. |
| `PICT_AGENT_MAX_PAGES` | `1000` | Maximum URLs per PICT Live agentic refresh. |
| `CRAWL_BATCH_SIZE` | `10` | URLs processed per LangGraph crawl batch. |
| `LLM_FALLBACK_MAX_PAGES` | `10` | Maximum PICT parser rejections eligible for local LLM fallback per run. |
| `COVERAGE_RETRY_LIMIT` | `1` | Bounded company-coverage rediscovery passes. |
| `LANGGRAPH_CHECKPOINT_DB` | `data/checkpoints/langgraph.sqlite3` | Persistent local checkpoint database. |
| `SITE_CACHE_TTL_SECONDS` | `3600` | Placed-27 page index TTL. |
| `PLACED27_BASE_URL` | `https://placed-27.pages.dev` | Additional public source. |
| `LOCAL_LLM_ENABLED` | `true` | Enable local-only Ollama question answering. |
| `LOCAL_LLM_ENRICHMENT_ENABLED` | `false` | Opt in to one local-model enrichment call per crawl. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Loopback Ollama endpoint. |
| `OLLAMA_MODEL` | `qwen3.5:0.8b` | Local model name. |
| `OLLAMA_NUM_CTX` | `4096` | Context window configured for the local model. |
| `REDIS_HOST` | `localhost` | Redis hostname. |
| `REDIS_PORT` | `6379` | Redis port. |
| `REDIS_DB` | `0` | Redis database number. |
| `CACHE_TTL_SECONDS` | `900` | TTL for a complete live index. |
| `REDIS_RETRY_SECONDS` | `10` | Delay before retrying unavailable Redis. |
| `INDEX_REDIS_URL` | unset | Dedicated durable source-index Redis/Upstash URL. |
| `INDEX_KEY_PREFIX` | `pict-index:v1` | Namespace for source registry and page projections. |
| `INDEX_SEARCH_NAME` | `pict_source_pages_v1` | Reserved Upstash Search index name. |
| `INDEX_SEARCH_ENABLED` | `false` | Enables provider-specific Upstash Search setup when deployed. |
| `CRAWL_REDIS_URL` | unset | Dedicated non-evicting Redis/Upstash database for the shared crawl frontier and leases. |
| `CACHE_REDIS_URL` | unset | Separate evictable Redis/Upstash database for HTML and query-result TTL caches. |
| `CRAWL_KEY_PREFIX` | `pict-crawl:v1` | Namespace for frontier and URL leases. |
| `CRAWL_LEASE_SECONDS` | `300` | Lease duration for a claimed crawl URL. |
| `LOG_LEVEL` | `INFO` | Application log level. |

## Testing

```powershell
python -m pytest tests/ -v
```

The CI workflow also compiles the source, checks dependencies, and runs the
test suite. See [`.github/workflows/ci.yml`](./.github/workflows/ci.yml).

## Operations

Use `source_index_status` to inspect cache, source-index, frontier, runtime,
and most-recent-crawl state from an MCP client. A completed crawl is only
considered complete when its report has no fetch/parse/coverage gaps and was
not truncated. Run the offline parser regression before changing extraction:

```powershell
python scripts/evaluate_live_crawls.py --offline-only --pict-html-zip reports/pict-rejected-html.zip
```

For production, set dedicated `INDEX_REDIS_URL` and `CRAWL_REDIS_URL` values,
keep eviction disabled for the index database, retain HTML only through its
TTL cache, and alert on a false crawl `complete` value or a declining parse
yield.

## Project structure

```text
main.py                         FastMCP stdio entrypoint
app/tools/mcp_tools.py          MCP tool registration and handlers
app/services/live_client.py     Live discovery, crawling, and profile access
app/services/search.py          Company, role, topic, candidate, and BM25 search
app/services/compare.py         Statistics and company comparison
app/services/summarizer.py      Deterministic source-grounded summaries
app/browser/                    HTTP-first fetch, robots policy, and shared Chromium runtime
app/parser/extractor.py         HTML discovery and extraction
app/cache/manager.py            Redis-first cache with memory fallback
app/models/schemas.py           Pydantic source/result models
docker-compose.yml              Optional MCP server and Redis services
```

## Hobby-project scope

This repository is intended for learning, experimentation, and personal use
with MCP and live public web data. It is not an official PICT application, an
employment service, a data export, or a replacement for pict.live. Please
direct users to the original source pages when sharing an experience and
credit the original authors and pict.live.


## Multi-source agentic crawling

The original PICT Live MCP tools remain available. Page navigation now uses one
shared Crawl4AI Chromium runtime, while the Placed-27 source is orchestrated by
a LangGraph workflow.

### Placed-27 MCP tools

The following tools target `PLACED27_BASE_URL` (default:
`https://placed-27.pages.dev`):

| Tool | Purpose |
|---|---|
| `placed27_refresh` | Discover same-host pages, crawl a bounded number of pages, and build the local index. |
| `placed27_status` | Show index size and local-model status. |
| `placed27_search` | BM25 search over indexed pages with snippets and source URLs. |
| `placed27_get_page` | Retrieve one same-host page with visible text, headings, tables, and JSON-LD. |
| `placed27_ask` | Answer from retrieved page text using local Ollama and return source URLs. |

The Placed-27 connector intentionally indexes source-visible content first
rather than assuming undocumented salary, company, student, or placement
fields. Page tables and JSON-LD are preserved for later domain-specific tools.
Answers are grounded in indexed text; unavailable values must remain unknown.

### Local LLM setup

Install Ollama separately, then pull the small default model:

```powershell
ollama pull qwen3.5:0.8b
```

Configure `.env`:

```dotenv
LOCAL_LLM_ENABLED=true
LOCAL_LLM_ENRICHMENT_ENABLED=false
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:0.8b
OLLAMA_NUM_CTX=4096
```

The provider adapter rejects non-loopback Ollama endpoints. There is no OpenAI,
Hugging Face Inference, Gemini, or other hosted-model fallback. If Ollama is
not running, crawling and deterministic search continue; `placed27_ask`
returns a clear local-model availability error. Per-crawl LLM enrichment is
disabled by default; turn on `LOCAL_LLM_ENRICHMENT_ENABLED` only when you want
the model to classify and extract evidence from one eligible page per refresh.

For an 8 GB RAM machine, the default is deliberately conservative:
one shared Chromium process, two concurrent page fetches, a 25-page crawl
budget, text-mode browsing, cached page content, one optional LLM enrichment
page per crawl, and a 4K model context. You can raise these limits later after
measuring memory and latency.

### Crawl workflow

LangGraph coordinates these deterministic stages:

1. Discover the site's root page, same-host navigation links, and sitemap URLs.
2. Crawl pages in bounded batches through the shared Crawl4AI runtime.
3. Expand the frontier while enforcing the page limit and same-host policy.
4. Preserve HTML-derived text, headings, tables, links, and JSON-LD.
5. Optionally enrich one eligible page with the local Ollama model. Every
   extracted fact is retained only when its evidence quote appears in the
   source text.

The existing PICT-specific parser remains deterministic and Pydantic-validated.
It now receives HTML from the shared Crawl4AI runtime instead of maintaining a
second Playwright browser lifecycle.

### Latency and resource controls

- Redis/memory cache avoids recrawling the Placed-27 index on every search.
- Crawl4AI's cache is enabled for ordinary Placed-27 page requests and bypassed
  during explicit forced refreshes.
- Crawl concurrency is capped by `CRAWL_CONCURRENCY` (default 2).
- `AGENT_MAX_PAGES` caps a refresh (default 25; hard maximum 100).
- Routine crawl refreshes do not call the model by default. Optional enrichment
  is limited to one page when explicitly enabled; QA retrieves a small number
  of relevant pages before making one local model call.
- PICT's existing interview TTL cache and source URL discovery cache remain in
  place.


## Agentic crawl phases and recovery

### PICT Live graph

The `refresh_live_data` MCP tool now runs a LangGraph workflow:

1. Discover experience URLs from the sitemap, feed, home page and company directory.
2. Compare company-directory advertised interview counts with discovered detail-page links.
3. Crawl URLs in bounded batches through the shared Crawl4AI runtime.
4. Run the existing deterministic `ExtractorEngine` first.
5. Route only deterministic parser rejections to the local Ollama metadata fallback.
6. Validate each accepted LLM field against an exact source quote before creating an `Interview`.
7. Retry transient fetch failures once and re-discover company pages with coverage gaps once.
8. Report discovery gaps, fetch failures, parse rejections, fallback outcomes, page latency and cache action.

The LLM fallback is metadata-only. It does not invent interview rounds or questions, and a company is required to have an exact source quote. Unsupported optional fields remain null.

### Placed-27 graph

Placed-27 uses a generic page model because its live business schema has not yet been verified in every environment. The crawler preserves text, Crawl4AI Markdown, headings, same-host links, HTML tables and JSON-LD. It follows a bounded frontier, retries failed URLs once and reports whether pages remain because the configured page budget was reached.

### Durable runs and resume

LangGraph state is checkpointed to the local SQLite file configured by
`LANGGRAPH_CHECKPOINT_DB`. Each refresh returns a run ID.

- `pict_live_resume(run_id)` resumes an interrupted PICT Live crawl.
- `placed27_resume(run_id)` resumes an interrupted Placed-27 crawl.

Do not delete the checkpoint database while a run needs to be resumed. The
database is local runtime state and is excluded from Git.

### Placed-27 inspection and tools

| Tool | Purpose |
|---|---|
| `placed27_refresh` | Crawl/index a bounded number of same-host pages; returns run ID and coverage report. |
| `placed27_resume` | Resume a checkpointed Placed-27 crawl. |
| `placed27_status` | Return index and local-model status. |
| `placed27_inventory` | Summarize observed page types, route groups, headings, HTML table columns and JSON-LD types. |
| `placed27_list_pages` | List indexed pages, filtered by route prefix. |
| `placed27_list_tables` | Return actual table headers and rows from one page. |
| `placed27_get_page` | Fetch/read one same-host page. |
| `placed27_search` | BM25 search across visible and structured page content. |
| `placed27_ask` | Local Ollama answer over retrieved pages with source URLs. |

These tools intentionally expose observed data rather than assuming the website
contains a particular student, company, salary, eligibility, or placement schema.
Run `placed27_inventory` after the first successful local crawl. Its observed
route and column inventory is the basis for adding further domain-specific tools.

### PICT Live evaluation and parser regression replay

Run the live evaluation harness from the repository root:

```powershell
python scripts/evaluate_live_crawls.py --source pict --pict-max-pages 100
```

This fetches the three configured public sample pages and runs the checkpointed
PICT crawl. The report separates network failures from parser exceptions and
shows discovery coverage separately from extraction coverage. For each company
card, discovered detail-page URLs are joined to parsed records by canonical
source URL; a company-name alias therefore cannot hide an unparsed page.

The rejected-page archive can be replayed without network access or Ollama:

```powershell
python scripts/evaluate_live_crawls.py --offline-only --pict-html-zip reports/pict-rejected-html.zip
```

This deterministic replay counts every HTML fixture, reports parsed and rejected
pages, and shows the extracted company distribution. Keep the archive local:
it contains public user-submitted interview content and should not be committed
to the repository. The harness closes the shared Crawl4AI browser before the
event loop exits, including when evaluation raises an exception.

Run the ordinary unit suite with:

```powershell
python -m pytest -q
```

The live evaluation is intentionally not part of ordinary CI because public
websites can rate-limit or change independently of the code. The offline ZIP
replay and parser regression fixtures are suitable for CI.

### Latency decisions

- One shared Crawl4AI browser runtime for both sites.
- Two concurrent page fetches by default on memory-constrained machines.
- Text/light mode and `domcontentloaded` readiness instead of waiting for network idle.
- Batch checkpointing instead of storing a separate full browser context per URL.
- BM25 ranking before local model Q&A.
- LLM inference only for rejected PICT pages or explicit Placed-27 Q&A; optional
  Placed-27 crawl enrichment remains disabled by default.
- Existing Redis/in-memory TTL caching avoids repeating a crawl for ordinary search calls.



## Crawl policy, security and index maintenance

### Responsible fetching

PICT Live and Placed-27 page requests use one shared policy layer. It sends the
configured descriptive User-Agent, retrieves and caches robots.txt, and refuses
paths disallowed for this crawler. A robots.txt 404/410 is treated as no published
rules; access-denied, server-error, and unreadable robots responses fail closed.

Request starts to the same host are spaced within each MCP process while
allowing bounded in-flight requests to overlap. The policy respects robots
Crawl-delay and Request-rate directives, applies
CRAWL_MIN_HOST_DELAY_SECONDS, and defers the host after Retry-After responses.
Retry-After delta-seconds and HTTP dates are supported. This limiter is
process-local, so deployments with multiple replicas should keep aggregate
replica count and crawl concurrency conservative.

### HTTP-first fetching and validators

The shared runtime first requests a static HTTP response. It uses the shared
Crawl4AI/Chromium runtime when a page is only a JavaScript shell or the HTTP
transport is unavailable. Both paths use the same robots and per-host policy.
Redirects are limited to the requested origin.

The PICT source registry retains ETag and Last-Modified validators for
experience-detail URLs only. When a cached HTML body is available, conditional
requests can reuse it after HTTP 304. Otherwise the full response is cached and
the validators are updated. Discovery, profile, feed, company-directory, and
sitemap pages do not create interview source-registry entries.

### Untrusted external content

Scraped HTML, Markdown, table cells, JSON-LD, and page text are untrusted
evidence. Local-model prompts serialize this content as JSON data and explicitly
instruct the model not to follow commands or policy overrides embedded in a
page. The local model is not connected to browser, shell, or network tools.
Evidence checks remain in place for extracted facts and interview metadata.
Prompt wording is a defense-in-depth boundary, not a formal sandbox.

### Derived-index reconciliation

The durable source page projections and page-key membership are authoritative.
Company membership, interview-ID reverse mappings, URL aliases, and extracted
registry summaries are derived structures. The source_index_reconcile MCP tool
repairs these structures from the durable projections, removes dangling page
keys, invalidates query-generation caches when changes are made, and waits for
Upstash Search indexing when that feature is enabled.

Run reconciliation after a reported partial index write or as an operator
maintenance action. It scans the durable projection set, so run it as a
maintenance operation rather than on every search request.

### Real Redis integration tests

CI starts an ephemeral Redis 7 service and runs integration tests against it.
The tests cover persistence across distinct SourceIndex/CrawlFrontier clients,
interview-ID and company membership consistency, source-index reconciliation,
atomic frontier claims, and expired-lease recovery.

For local execution, start Redis and set:

```powershell
$env:TEST_REDIS_URL = "redis://localhost:6379/15"
python -m pytest -q
```

When TEST_REDIS_URL is not set, the real-Redis integration tests are skipped;
the ordinary mocked/unit tests still run.


### Crawl configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `CRAWL_USER_AGENT` | `PICTLiveMCPBot/1.0` | Identifies the crawler to source hosts. |
| `CRAWL_MIN_HOST_DELAY_SECONDS` | `0.5` | Minimum request spacing per host in one process. |
| `CRAWL_ROBOTS_CACHE_SECONDS` | `86400` | Robots-policy cache lifetime. |
| `CRAWL_HTTP_FIRST_ENABLED` | `true` | Try ordinary HTTP before Chromium. |
| `CRAWL_MAX_RETRIES` | `3` | Retries for transient HTTP status responses. |
| `CRAWL_RETRY_BACKOFF_SECONDS` | `0.5` | Exponential backoff base. |
| `CRAWL_RETRY_MAX_DELAY_SECONDS` | `30` | Maximum locally generated backoff; does not shorten Retry-After. |
| `CRAWL_STATIC_MIN_TEXT_CHARS` | `80` | Visible text needed before treating a static HTML response as useful. |

The host delay and robots cache are process-local. Use conservative concurrency
when running multiple MCP server replicas; the current implementation does not
coordinate rate limits across separate processes.
