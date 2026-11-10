# PICT Live MCP Server

An independent Python MCP server for searching public PICT interview experiences and crawling the public Placed-27 placement-information site. It exposes **30 MCP tools** through FastMCP over stdio and combines source-aware retrieval with stateful LangGraph crawling workflows.

The project is designed around backend engineering concerns: tool interfaces, bounded crawling, durable work queues, source indexing, checkpointed workflows, retry and recovery paths, and observable coverage reports.

> **Project status and attribution**
>
> This is an independent hobby/learning project. It is not owned, operated, sponsored, or endorsed by PICT or pict.live. Interview experiences, questions, profile details, comments, company names, branding, and other source content belong to pict.live and the people who published them. The project does not claim ownership of that content.
>
> Treat each original source page as authoritative. Follow the source site's terms, robots.txt rules, usage policies, and applicable laws. Interview experiences are personal reports, not official company statements or guarantees about future interview processes.

## At a glance

| Area | Implementation |
|---|---|
| MCP runtime | FastMCP, stdio transport |
| Exposed capabilities | **30 tools**: 21 PICT Live + 9 Placed-27 |
| Workflow orchestration | LangGraph state graphs |
| Browser and HTTP fetching | Shared Crawl4AI runtime, Playwright/Chromium, HTTPX |
| PICT data extraction | Deterministic HTML parser and Pydantic models |
| Placed-27 extraction | Generic page extraction: text, headings, links, tables, JSON-LD |
| Search | Persistent source projections and BM25 retrieval |
| Durable crawl queue | Redis-backed priority frontier with leases |
| Source index | Redis-backed URL registry and searchable projections; optional Upstash Search integration |
| Workflow checkpoints | SQLite through LangGraph checkpointing |
| Cache | Redis TTL cache when configured; in-memory fallback |
| Optional local model | Ollama through LangChain; no hosted-model fallback is configured |

## What the server does

The server has two source workflows:

### PICT Live

The PICT workflow discovers public experience URLs, checks source freshness, prioritizes URLs, processes bounded crawl batches, extracts interview metadata, indexes successful records, and reports crawl coverage.

The deterministic parser is the primary extraction path. When enabled, a local Ollama fallback may attempt metadata extraction for pages rejected by the deterministic parser. The fallback is bounded and its extracted fields must be supported by source evidence; it is not intended to invent interview rounds, questions, or outcomes.

PICT Live data tools search compact indexed projections first. A client can request a compact result list and then fetch a selected full experience when round details, questions, or comments are needed.

### Placed-27

The Placed-27 workflow crawls a configurable same-host site using LangGraph. It discovers navigation and sitemap URLs, processes pages under a page budget, expands the frontier, retries failed pages, and records a coverage report.

The generic extractor preserves source-visible page content such as text, headings, links, HTML tables, and JSON-LD. Optional local Ollama enrichment can classify and summarize eligible pages and extract evidence-backed facts. BM25 search and local-model question answering operate over the indexed page content.

The Placed-27 tools do not assume undocumented placement, salary, student, eligibility, or company fields. They expose what the source pages actually contain.

## Architecture

~~~mermaid
flowchart TD
    Client["MCP client<br/>VS Code / other MCP host"] -->|stdio| MCP["FastMCP server"]
    MCP --> Tools["30 registered MCP tools"]

    Tools --> PICT["PICT Live service"]
    Tools --> P27["Placed-27 service"]

    subgraph PICTFlow["PICT Live LangGraph workflow"]
        PDiscover["Discover permitted URLs"]
        PFrontier["Prioritize and claim URLs"]
        PCrawl["Fetch in bounded batches"]
        PParse["Deterministic extraction"]
        PFallback["Optional local LLM fallback"]
        PIndex["Update source projections"]
        PReport["Coverage and failure report"]
        PDiscover --> PFrontier --> PCrawl --> PParse --> PFallback --> PIndex --> PReport
    end

    subgraph P27Flow["Placed-27 LangGraph workflow"]
        DDiscover["Discover root, links and sitemap"]
        DCrawl["Crawl bounded batches"]
        DExpand["Expand frontier"]
        DRecover["Retry failed pages"]
        DAssess["Assess pages"]
        DEnrich["Optional local LLM enrichment"]
        DCoverage["Coverage report"]
        DDiscover --> DCrawl --> DExpand --> DRecover --> DAssess --> DEnrich --> DCoverage
    end

    PICT --> PDiscover
    P27 --> DDiscover

    PCrawl --> Runtime["Shared HTTP-first Crawl4AI runtime"]
    DCrawl --> Runtime
    Runtime --> Source["Public websites"]

    PIndex --> Index[("Redis SourceIndex")]
    PFrontier --> Frontier[("Redis CrawlFrontier")]
    Tools --> Cache[("TTL cache: Redis or memory")]
    PDiscover --> Checkpoint[("SQLite LangGraph checkpoints")]
    DDiscover --> Checkpoint
~~~

The diagram is a logical view. The PICT and Placed-27 graphs have their own state and workflow nodes, while sharing the browser runtime and configured infrastructure components.

## Agentic crawling and backend design

### 1. LangGraph orchestration

Both crawling workflows are represented as LangGraph state graphs rather than one long synchronous scraping loop.

The workflows maintain state such as discovered URLs, crawl progress, extracted documents or records, failures, recovery attempts, and coverage metrics. Each run receives a run ID that is used to identify its checkpoint thread.

The PICT Live workflow includes discovery, URL scheduling, bounded crawling, deterministic parsing, optional local-model fallback for eligible parser rejections, recovery, and coverage reporting.

The Placed-27 workflow includes root and sitemap discovery, batch crawling, frontier expansion, failed-page recovery, assessment, optional local-model enrichment, and coverage reporting.

### 2. Redis-backed CrawlFrontier

The crawl frontier is separate from the content cache and the source index.

It stores prioritized URLs and tracks claimed work using processing leases. Claims are performed atomically in Redis. Expired claims can be reclaimed and returned to the pending frontier, allowing interrupted work to become eligible for processing again.

Configure a dedicated, persistent Redis/Upstash database through **CRAWL_REDIS_URL**. Use a no-eviction policy because pending URLs and active leases are operational state, not disposable cache entries.

When a persistent Redis URL is not configured or Redis is unavailable, the implementation can fall back to process-local in-memory state. That fallback is useful for development, but it does not provide shared durability across processes.

### 3. Persistent SourceIndex

The SourceIndex stores compact metadata projections for canonical source URLs, not a permanent archive of complete source HTML.

The projections support company, role, batch, employment type, technology, and keyword-oriented retrieval. The source registry tracks observations such as freshness, content fingerprints, extraction status, and HTTP validators.

The index can be configured with a separate Redis/Upstash database using **INDEX_REDIS_URL**. Optional Upstash Search integration can be enabled with **INDEX_SEARCH_ENABLED** where that service is available.

Use **search_source_index** for compact PICT Live discovery and **source_index_status** to inspect the configured index, frontier, cache, and runtime state. **source_index_reconcile** repairs derived mappings from the durable page projections.

### 4. LangGraph checkpoint persistence

LangGraph checkpoints are stored in SQLite by default. The path is configured through **LANGGRAPH_CHECKPOINT_DB** and defaults to:

    data/checkpoints/langgraph.sqlite3

The PICT Live and Placed-27 resume tools accept a run ID and use the corresponding workflow checkpoint. Keep the checkpoint database between process restarts when a run must be resumed. The database is runtime state and should not be committed to Git.

SQLite persistence proves that graph state can be recovered; it does not by itself prove that a crawl has finished or that a source was successfully reachable. Check the run's coverage report and source-access status as well.

### 5. Separate cache

The TTL cache is an optimization for HTML and query results. It is intentionally separate from both the durable source index and the crawl frontier.

Configure **CACHE_REDIS_URL** for a separate evictable Redis database. If no cache URL is configured, the application can use the local Redis host/database configuration or an in-memory fallback, depending on the runtime settings.

Do not point the cache, source-index, and crawl-frontier variables at the same Redis database with incompatible eviction requirements.

## Exposed MCP tools

The current server registers **30 tools** in [app/tools/mcp_tools.py](./app/tools/mcp_tools.py). The list below follows the actual tool registrations rather than the older README inventory.

### PICT Live — 21 tools

| # | Tool | Arguments | Purpose |
|---:|---|---|---|
| 1 | **refresh_live_data** | max_pages, run_id, priority_company | Start a checkpointed PICT Live crawl; optionally prioritize a company and return the crawl report and run ID. |
| 2 | **search_source_index** | query; optional company, role_family, employment_type, batch, limit, recover_on_miss | Search compact persistent experience projections. A company-scoped miss can trigger bounded targeted recovery when enabled. |
| 3 | **get_interview_experience** | source_url | Fetch the full indexed experience for a source URL, including its detailed extracted content. |
| 4 | **source_index_status** | none | Report SourceIndex, CrawlFrontier, cache, runtime metrics, and the latest PICT crawl report. |
| 5 | **source_index_reconcile** | none | Repair derived source-index mappings from durable page projections. |
| 6 | **pict_live_resume** | run_id | Resume a checkpointed PICT Live crawl using its run ID. |
| 7 | **search_company** | company | Search PICT Live experiences for a company. |
| 8 | **get_candidate_interviews** | candidate_name | Find indexed experiences authored by a candidate. |
| 9 | **get_company_questions_by_topic** | company, topic | Return questions matching both the requested company and topic. |
| 10 | **check_company_experience** | company | Check whether a company appears in the indexed experience data and return observed roles/authors. |
| 11 | **get_interview** | company, role | Find the newest experience matching the requested company and role; does not substitute an unrelated role. |
| 12 | **get_profile** | username_or_email | Build a candidate profile from available live/indexed source data. |
| 13 | **get_comments** | interview_id | Return comments associated with an indexed experience. |
| 14 | **search_role** | role | Search indexed experiences by role. |
| 15 | **search_technology** | tech | Search technology/topic content, including extracted round and tip text. |
| 16 | **compare_interviews** | company_a, company_b | Compare two companies using observed interview-experience data. |
| 17 | **latest_experiences** | optional limit | Return the newest indexed experiences. |
| 18 | **company_statistics** | company | Calculate statistics from observed experiences for a company. |
| 19 | **search_keyword** | query | Run BM25 keyword ranking over indexed source content. |
| 20 | **summarize_interview** | interview_id | Produce a deterministic, source-grounded summary of one experience. |
| 21 | **extract_questions** | interview_id | Return questions extracted from one experience. |

### Placed-27 — 9 tools

| # | Tool | Arguments | Purpose |
|---:|---|---|---|
| 22 | **placed27_refresh** | optional force, max_pages, run_id | Start a checkpointed Placed-27 crawl and index a bounded set of pages. |
| 23 | **placed27_resume** | run_id | Resume an interrupted Placed-27 workflow using its checkpoint. |
| 24 | **placed27_status** | none | Report the Placed-27 index and local LLM configuration/status. |
| 25 | **placed27_search** | query; optional limit | Search indexed Placed-27 page content with BM25 and return source URLs/snippets. |
| 26 | **placed27_get_page** | path_or_url | Retrieve one page from the configured Placed-27 host. |
| 27 | **placed27_ask** | question; optional limit | Answer from retrieved Placed-27 pages using local Ollama and return source URLs. |
| 28 | **placed27_inventory** | optional refresh_first | Inspect indexed site structure, routes, page types, HTML tables, and JSON-LD types. |
| 29 | **placed27_list_pages** | optional limit, path_prefix | List indexed pages with route, title, headings, and structured-data metadata. |
| 30 | **placed27_list_tables** | path_or_url | Inspect HTML tables and observed columns on a specific page. |

Tool count is based on the 30 functions decorated with **@mcp.tool()** in the current registration module. Internal Python functions, LangGraph nodes, parser helpers, and MCP server resources are not included in that count.

## Data retrieval patterns

### PICT Live: search first, fetch details second

For efficient use, start with **search_source_index** when looking for experiences. It returns compact cards containing fields such as source URL, company, role, role family, employment type, batch, branch, technologies, and last-check time.

Call **get_interview_experience** with a returned source URL when the full experience is needed. This two-step pattern avoids returning large page payloads for broad searches.

### Placed-27: crawl, inspect, then query

For a new or changed Placed-27 source, call **placed27_refresh** with a bounded page budget. Use **placed27_inventory**, **placed27_list_pages**, and **placed27_list_tables** to understand what the site actually publishes. Then use **placed27_search** or **placed27_ask** for retrieval over indexed content.

### Source-grounded outputs

The tools should report observed data, not invent missing fields. Unknown values should remain absent, null, or explicitly unavailable. Interview experiences are user-submitted accounts and should be read with that context.

## Responsible crawling and source availability

The crawler respects the configured source policy:

- It uses a descriptive User-Agent.
- It checks robots.txt and does not intentionally fetch paths disallowed for the crawler.
- It restricts navigation to the configured source host.
- It applies per-host request spacing and observes applicable Crawl-delay, Request-rate, and Retry-After information.
- It uses bounded concurrency and retries transient fetch failures within configured limits.
- HTTP is attempted before using the shared Crawl4AI/Chromium browser path when appropriate.

**A source being down or disallowing crawling is not evidence that the parser works or fails.** If discovery is blocked and zero URLs are discovered, the workflow has not meaningfully tested extraction. Inspect the discovery report, access-policy messages, and coverage fields before interpreting a zero-record result.

The crawler must not bypass robots.txt restrictions, access controls, or source-site policies. When a source does not permit automated access, use an authorized API/feed or obtain permission rather than trying to evade the restriction.

## Requirements

- Python 3.12 or newer.
- An MCP-compatible client.
- Dependencies from **requirements.txt**.
- Crawl4AI browser setup for browser-backed fetching.
- Redis 7 or compatible Redis/Upstash services for shared durable index/frontier/cache backends. Redis is optional for local development.
- SQLite for local LangGraph checkpoints.
- Ollama only when using local-model QA or optional enrichment/fallback.

## Local setup

### Windows PowerShell

From the repository root:

~~~powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
crawl4ai-setup
python main.py
~~~

The server uses stdio. It is normally launched and managed by an MCP client, rather than run as a public HTTP service.

### VS Code MCP configuration

Add a server entry to your workspace or user MCP configuration. Replace the paths with the local project and virtual-environment paths:

~~~json
{
  "mcpServers": {
    "pict-live": {
      "type": "stdio",
      "command": "D:/projects/pict-live-mcp/venv/Scripts/python.exe",
      "args": [
        "D:/projects/pict-live-mcp/main.py"
      ]
    }
  }
}
~~~

The repository contains a local **.mcp.json** example with machine-specific paths. Update it for your environment before using it on another machine.

### Optional Redis with Docker Compose

Start the Redis service:

~~~powershell
docker compose up redis -d
~~~

To start the Compose services together:

~~~powershell
docker compose up --build
~~~

See **docker-compose.yml** for the service definitions. The application uses the Compose Redis hostname when running inside the Compose network.

## Local LLM configuration

The project uses Ollama through the local LangChain integration. It does not configure a hosted model provider as a fallback.

Install Ollama separately and pull the configured model, for example:

~~~powershell
ollama pull qwen3.5:0.8b
~~~

Example .env settings:

~~~dotenv
LOCAL_LLM_ENABLED=true
LOCAL_LLM_ENRICHMENT_ENABLED=false
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:0.8b
OLLAMA_NUM_CTX=4096
~~~

Local model use is optional:

- PICT's deterministic parser and ordinary search do not require Ollama.
- PICT's parser fallback is limited to eligible rejected pages and is controlled by local LLM configuration and the fallback page budget.
- Placed-27 crawl enrichment is disabled by default.
- **placed27_ask** requires a working local Ollama service.
- When Ollama is unavailable, ordinary crawling and deterministic retrieval should remain usable; model-dependent tools report that the local model is unavailable.

The local-model adapter is designed for loopback Ollama use. Do not expose an unauthenticated local model endpoint to the public internet.

## Configuration

Copy **.env.example** to **.env** and change values for your environment. Keep credentials out of Git. The following are the main settings currently provided by the example file.

### Source and browser

| Variable | Example/default | Purpose |
|---|---|---|
| PICT_LIVE_BASE_URL | https://www.pict.live | PICT Live source base URL. |
| PLACED27_BASE_URL | https://placed-27.pages.dev | Placed-27 source base URL. |
| HEADLESS | true | Run Chromium headlessly. |
| BROWSER_TIMEOUT_MS | 30000 | Browser navigation timeout in milliseconds. |
| MAX_CONCURRENT_TABS | 5 | Legacy PICT fetch setting. |
| CRAWL_CONCURRENCY | 2 | Shared browser/page-fetch concurrency. |
| CRAWL_USER_AGENT | PICTLiveMCPBot/1.0 | Descriptive crawler User-Agent. |
| CRAWL_MIN_HOST_DELAY_SECONDS | 0.5 | Minimum request spacing per host within one process. |
| CRAWL_ROBOTS_CACHE_SECONDS | 86400 | Robots policy cache duration. |
| CRAWL_HTTP_FIRST_ENABLED | true | Try HTTP before browser rendering. |
| CRAWL_MAX_RETRIES | 3 | Transient HTTP retry limit. |
| CRAWL_RETRY_BACKOFF_SECONDS | 0.5 | Retry backoff base. |
| CRAWL_RETRY_MAX_DELAY_SECONDS | 30 | Maximum locally generated retry delay. |
| CRAWL_STATIC_MIN_TEXT_CHARS | 80 | Minimum visible text for a useful static response. |

### Workflow and recovery

| Variable | Example/default | Purpose |
|---|---|---|
| AGENT_MAX_PAGES | 25 | Default Placed-27 page budget. |
| PICT_AGENT_MAX_PAGES | 1000 | Maximum PICT Live URLs accepted by one agentic refresh. |
| CRAWL_BATCH_SIZE | 10 | URLs processed per PICT crawl batch. |
| LLM_FALLBACK_MAX_PAGES | 10 | Maximum PICT parser rejections eligible for local-model fallback per run. |
| COVERAGE_RETRY_LIMIT | 1 | Bounded company-coverage rediscovery passes. |
| LANGGRAPH_CHECKPOINT_DB | data/checkpoints/langgraph.sqlite3 | SQLite checkpoint database path. |
| SITE_CACHE_TTL_SECONDS | 3600 | Placed-27 site-index cache lifetime. |
| SOURCE_REVISIT_SECONDS | 86400 | Source freshness/revisit interval. |

### Redis, index, and cache

| Variable | Example/default | Purpose |
|---|---|---|
| REDIS_HOST | localhost | Local Redis hostname. |
| REDIS_PORT | 6379 | Local Redis port. |
| REDIS_DB | 0 | Local Redis database number. |
| CACHE_TTL_SECONDS | 900 | General cache TTL. |
| CACHE_STALE_TTL_SECONDS | 3600 | Additional retention for the last locally observed good value. |
| PAGE_CACHE_TTL_SECONDS | 900 | Cached page HTML TTL. |
| QUERY_CACHE_TTL_SECONDS | 600 | Query-result cache TTL. |
| REFRESH_LOCK_SECONDS | 120 | Refresh-lock duration. |
| REDIS_RETRY_SECONDS | 10 | Delay before retrying an unavailable Redis connection. |
| INDEX_REDIS_URL | unset | Dedicated durable SourceIndex Redis/Upstash URL. |
| INDEX_KEY_PREFIX | pict-index:v1 | Source-index key namespace. |
| INDEX_SEARCH_NAME | pict_source_pages_v1 | Upstash Search index name. |
| INDEX_SEARCH_ENABLED | false | Enable provider-specific Upstash Search integration. |
| CRAWL_REDIS_URL | unset | Dedicated persistent Redis/Upstash database for frontier and leases. |
| CACHE_REDIS_URL | unset | Separate evictable Redis database for TTL cache data. |
| CRAWL_KEY_PREFIX | pict-crawl:v1 | Crawl-frontier key namespace. |
| CRAWL_LEASE_SECONDS | 300 | Processing lease duration. |
| LOG_LEVEL | INFO | Application log level. |

### Local model

| Variable | Example/default | Purpose |
|---|---|---|
| LOCAL_LLM_ENABLED | true | Enable local Ollama-dependent features. |
| LOCAL_LLM_ENRICHMENT_ENABLED | false | Opt in to Placed-27 crawl enrichment. |
| OLLAMA_BASE_URL | http://127.0.0.1:11434 | Local Ollama endpoint. |
| OLLAMA_MODEL | qwen3.5:0.8b | Ollama model name. |
| OLLAMA_NUM_CTX | 4096 | Configured model context window. |

For durable multi-process use, configure separate Redis deployments or databases for the SourceIndex, CrawlFrontier, and TTL cache. Use an eviction-disabled policy for the index and frontier stores. A cache is allowed to evict expired or less valuable entries; a frontier must not lose pending work or active lease state through cache eviction.

## Running and resuming crawls

### PICT Live

From an MCP client:

- Call **refresh_live_data** to start a crawl and capture the returned run ID.
- Call **source_index_status** to inspect the source index, frontier, cache, runtime metrics, and latest crawl report.
- Call **pict_live_resume** with the run ID to resume a checkpointed workflow.

### Placed-27

From an MCP client:

- Call **placed27_refresh** with a bounded page budget.
- Inspect the returned run ID and coverage report.
- Call **placed27_status**, **placed27_inventory**, **placed27_list_pages**, or **placed27_list_tables** to inspect the index.
- Call **placed27_resume** with the run ID to resume a checkpointed workflow.

A terminal LangGraph execution state means the graph invocation ended. It does not necessarily mean every discovered page was crawled. Check pending URLs, remaining failures, coverage ratio, page-budget exhaustion, and the report's completion field.

## Testing and evaluation

Run the unit suite from the repository root:

~~~powershell
python -m pytest tests/ -v
~~~

For a concise run:

~~~powershell
python -m pytest -q
~~~

The test suite includes parser and tool-registration tests. Redis integration tests can be enabled by starting Redis and setting TEST_REDIS_URL:

~~~powershell
$env:TEST_REDIS_URL = "redis://localhost:6379/15"
python -m pytest -q
~~~

Without TEST_REDIS_URL, tests requiring a real Redis service are skipped.

### Live evaluation

The live evaluation harness exercises source discovery and crawling. Example:

~~~powershell
python scripts/evaluate_live_crawls.py --source pict --pict-max-pages 100
~~~

The offline parser replay can be run without contacting the source site or using Ollama:

~~~powershell
python scripts/evaluate_live_crawls.py --offline-only --pict-html-zip reports/pict-rejected-html.zip
~~~

The rejected-page archive may contain user-submitted public interview content. Keep it local and do not commit it unless you have verified that redistribution is permitted.

Live evaluation results depend on source availability, robots policy, network conditions, rate limits, and the current structure of the source site. Do not treat an inaccessible source as a successful crawler extraction test.

## Project structure

    main.py                         FastMCP stdio entrypoint
    app/tools/mcp_tools.py          30 MCP tool registrations and handlers
    app/agent/                      PICT and Placed-27 LangGraph workflows
    app/agent/checkpointing.py      SQLite LangGraph checkpoint setup
    app/agent/local_llm.py          Local Ollama integration
    app/services/live_client.py     PICT discovery, crawl, index and profile access
    app/services/placed27_client.py Placed-27 crawl, search and page access
    app/browser/                    HTTP-first fetch, robots policy and shared browser runtime
    app/parser/                     PICT interview and generic page extraction
    app/source_index.py             Persistent source projections and registry
    app/crawl_frontier.py            Redis-backed prioritized crawl queue and leases
    app/cache/manager.py             TTL cache with Redis/memory fallback
    app/models/schemas.py           Pydantic source and result models
    tests/                           Unit and integration tests
    scripts/                         Evaluation and maintenance scripts
    docker-compose.yml               Optional server and Redis services

## Troubleshooting

### PICT Live returns zero discovered URLs

Check the source site in a normal browser and inspect the server's robots/access-policy logs. A discovery failure because robots.txt disallows the crawler is an access-policy outcome; it is not a parser failure. The crawler must not bypass that restriction. Use an authorized feed/API or obtain permission if automated access is not allowed.

### Redis is unavailable

The application can fall back to in-memory cache/frontier behavior for local development. Check the relevant Redis URL and connectivity. Remember that in-memory state is process-local and is not a substitute for persistent Redis across process restarts.

### A resume operation cannot find a run

Confirm that the run ID is exactly the one returned by the original refresh and that the configured SQLite checkpoint database still exists at the same path. A new database path means a different checkpoint store.

### Local-model tools report unavailable

Confirm Ollama is running at the configured loopback endpoint and that the configured model has been pulled. Model-dependent enrichment and Q&A are optional; deterministic crawling and retrieval do not require the model.

## License and source content

This repository is an independent educational/hobby integration and is not affiliated with PICT or pict.live. Source content remains the property of pict.live and its original contributors. Do not redistribute scraped content as your own dataset. When sharing findings, link to and credit the original source pages.
