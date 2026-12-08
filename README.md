# PICT Interview Agent (MCP)

A lean MCP server that stores PICT interview experiences in SQLite, crawls pict.live with Crawl4AI only, and exposes seven focused tools. The preparation tool returns local evidence for the client model to summarize.

This rebuild replaces the old multi-source implementation. PICT is the only source. The old full implementation is preserved on the legacy/full-version branch.

## Design rules

1. The MCP server answers questions from SQLite. Full crawls run from a CLI.
2. SQLite is the source of truth for parsed records, FTS search, and seen-state.
3. Crawl4AI is the only page-fetching implementation.
4. MCP tools are small, bounded, and documented through their docstrings.
5. The MCP preparation tool is deterministic; the client model writes the final brief.
6. Missing source values stay null. Answers cite source URLs.
7. Redis is optional and used only as a shared seen-state mirror.

## Architecture

Offline ingestion:

    python -m pict_mcp.cli crawl
      -> discovery.py (sitemap + company directory)
      -> crawler.py (Crawl4AI)
      -> parser.py (HTML -> Interview)
      -> ingest.py (one page at a time)
      -> store.py (SQLite + FTS5 + seen-state)

Online MCP server:

    VS Code / ChatGPT -> server.py (FastMCP: stdio or HTTP)
      -> 6 database tools + prepare_for_company
      -> prep.py -> SQLite evidence pack

The server does not call an LLM or access the network during tool requests. The client model writes the final preparation brief.

## Project layout

    pyproject.toml
    requirements.txt
    .env.example
    data/                         # local database, gitignored
    src/pict_mcp/
      config.py
      models.py
      parser.py
      parser_helpers.py
      discovery.py
      crawler.py
      store.py
      store_core.py
      store_queries.py
      store_utils.py
      seen.py
      ingest.py
      cli.py
      analytics.py
      agent/
        llm.py
        checkpointing.py
        graph.py
      server.py
    eval/
      questions.yaml
      run_eval.py
    tests/

## SQLite model

The database defaults to data/pict.sqlite.

- pages stores canonical URL, discovered/parsed/rejected/failed status, content hash, failure count, last error, and first/last/changed timestamps.
- experiences stores one complete Interview JSON record per source URL plus company, role, batch, and branch fields.
- exp_fts is an FTS5 virtual table over company, role, technologies, questions, rounds, and tips.

FTS queries are tokenized and quoted before being passed to SQLite. Search results are compact cards; get_experience returns the full stored record without a network request. Content hashes distinguish created, unchanged, and updated records.

The parser retains the existing PICT article-template handling, including current /single/ articles that do not use an h1. Personal profile, email, and CGPA extraction are not part of this product.

## Crawling and discovery

Crawl4AI is the only network fetcher. One AsyncWebCrawler is reused per run. The wrapper enforces:
- HTTP(S) URLs on the configured PICT host only;
- configurable concurrency (default 2);
- minimum spacing between request starts (default 0.5 seconds);
- Crawl4AI robots.txt checking and an identifying User-Agent;
- bounded retries, stopping early for non-retryable 4xx responses.

Discovery checks sitemap.xml and sitemap indexes first, then /companies and each company page for /single/ links. Company cards' advertised interview counts are retained so the CLI can report expected-versus-found coverage. Sitemap omissions do not prevent company-page discovery.

Each parsed page is persisted immediately, so a stopped run keeps completed work. A rerun prioritizes newly discovered pages, retryable failures/rejections, and then stale parsed pages after the revisit interval. Failed/rejected pages are retried up to three times in normal full-site runs. An explicitly requested company crawl can revisit that company's pages.

Robots behaviour must be checked against the installed Crawl4AI version and the site's current policy before increasing crawl rates. Do not bypass robots.txt or increase concurrency simply to improve a benchmark.

## Seen-state and Redis

SqliteSeenStore is the default and uses the pages table. RedisSeenStore is optional: one Redis hash per URL plus one set of URL keys, containing page state only. Searchable interview data always stays in SQLite.

Use SQLite alone on a local laptop. Redis is useful when multiple crawler processes need shared seen-state or a deployment has ephemeral disk. Install the extra with:

    pip install -e ".[redis]"

The SQLite database still needs persistent storage.

## Setup and CLI

    python -m venv .venv
    # Windows PowerShell:
    .venv\Scripts\Activate.ps1
    # macOS/Linux:
    source .venv/bin/activate

    pip install -r requirements.txt
    pip install -e ".[dev]"
    crawl4ai-setup
    # Windows: Copy-Item .env.example .env
    # macOS/Linux: cp .env.example .env

Run:

    python -m pict_mcp.cli crawl --max 100
    python -m pict_mcp.cli crawl-company "Zensar"
    python -m pict_mcp.cli stats

The server never performs a full crawl. The CLI is the normal ingestion entry point.

## MCP tools

Exactly seven tools are exposed:

| Tool | Purpose |
|---|---|
| search_experiences | Search compact cards by query, company, role family, and batch. |
| get_experience | Retrieve full stored data by id or URL, optionally selecting sections. |
| list_companies | List companies and local experience counts. |
| company_overview | Aggregate company interview data; reports the exact stored count and the scope of its recent-record sample. |
| compare_companies | Compare two companies using each company's recent-record sample and expose the sampling scope. |
| data_status | Show experience count, page states, and latest crawl timestamp. |
| prepare_for_company | Return aggregated evidence plus per-interview rounds, questions, and source links from local SQLite records. |

All seven tools read local SQLite data. prepare_for_company returns a compact evidence pack; it does not crawl or call a model.

Run the stdio server:

    python -m pict_mcp.server

For local HTTP testing set MCP_TRANSPORT=http in .env, then run the same command. Set MCP_AUTH_TOKEN to a long random secret; clients must send it as a Bearer token. When binding HOST to a non-loopback interface, startup refuses to proceed without the token. FastMCP's static token verifier is a lightweight personal-development safeguard, not production authentication: do not expose it to untrusted users. For public hosting, configure a proper OAuth/JWT verifier and apply TLS, rate limiting, and access controls at a trusted reverse proxy.

VS Code MCP configuration example (replace the command with the path to your environment's Python executable):

    {
      "servers": {
        "pict-interviews": {
          "type": "stdio",
          "command": "PATH_TO_VENV_PYTHON",
          "args": ["-m", "pict_mcp.server"]
        }
      }
    }

For ChatGPT, use an HTTP deployment only after checking the current custom-connector availability and authentication requirements for the account.

## Client-side preparation

For a direct interview-preparation request, call `prepare_for_company` with the company and any supplied role or focus. The tool searches local SQLite only and returns at most eight experiences. Its `evidence` array keeps each experience's role, batch, date, rounds, round-level questions, top-level questions, technologies, tips, and source URL together. The aggregate `rounds`, `questions`, and `tips` fields are deduplicated and retain all supporting source URLs. `technology_frequency` counts distinct experiences, not repeated mentions inside one record.

The skill at `.github/skills/prepare-for-company/SKILL.md` guides Copilot on tool selection, evidence attribution, handling missing data, and writing a grounded preparation brief. It explicitly distinguishes candidate-reported experiences from official or guaranteed interview questions.

`company_overview` reports the exact total in `experience_count`, but analyzes at most the 50 most recent records. `records_analyzed`, `company_records_analyzed`, and `is_sampled` make that scope explicit. `compare_companies` inherits the same scope in each company result.

## Retained LangGraph experiment (not used by the MCP server)

The agent/ implementation and the evaluation script are retained for reference. The active prepare_for_company tool does not import or call them.


The graph performs:

    plan -> retrieve -> grade
                     | enough -> synthesize -> end
                     | retry  -> rewrite -> retrieve
                     | crawl  -> crawl company -> retrieve
                     | give_up -> honest no-data result -> end

The state tracks company, role, focus, queries, hits, retrieval attempts, whether a crawl ran, verdict, trace, and brief. Retrieval is capped at three attempts. At most one company-specific crawl is allowed, capped at 20 pages and 60 seconds. The graph grades evidence with deterministic rules; it does not ask a small LLM to judge whether evidence is sufficient.

If an LLM provider and model are configured, LangChain structured output creates a Pydantic Brief. The prompt restricts content to supplied records and returned source URLs are filtered to those records. With no LLM configured, the agent still searches, rewrites, crawls within its bounds, and returns grouped source evidence.

Ollama is a separate application, not installed by requirements.txt. langchain-ollama is the Python integration; install and run Ollama separately and pull a model before setting LLM_PROVIDER=ollama and LLM_MODEL. Other providers require their own LangChain integration package.

Each agent invocation gets a unique thread id and a SQLite LangGraph checkpointer.

## Configuration

| Setting | Default | Purpose |
|---|---|---|
| PICT_BASE_URL | https://www.pict.live | Source host |
| CRAWL_USER_AGENT | PICTInterviewMCPBot/0.1 | Crawler identity |
| CRAWL_CONCURRENCY | 2 | Maximum concurrent fetches |
| CRAWL_MIN_DELAY_SECONDS | 0.5 | Spacing between requests |
| CRAWL_TIMEOUT_MS | 30000 | Per-page timeout |
| REVISIT_HOURS | 24 | Revisit interval |
| DB_PATH | data/pict.sqlite | SQLite file |
| REDIS_URL | unset | Optional shared seen-state |
| MCP_TRANSPORT | stdio | stdio or http |
| HOST | 127.0.0.1 | HTTP bind host |
| PORT | 8000 | HTTP port |
| MCP_AUTH_TOKEN | unset | Optional bearer token; required for non-loopback HTTP bind |


## Tests and evaluation

Run offline unit tests:

    pytest -q

Tests cover parser fixtures, URL discovery/canonicalization, content-hash upserts, FTS search, seen-state, analytics totals and sampling scope, prep-pack aggregation and per-interview evidence, import isolation, MCP tool invocation, and exposed input-schema constraints. They do not crawl the live site.

The fixed 11-question set is in eval/questions.yaml. After filling the local database, run:

    python -m eval.run_eval

The report compares plain-search and agent hit rates and includes source counts, average trace steps, and the number of questions that needed a crawl. Do not commit a hit-rate claim until the evaluation has run against a populated, reproducible database.

## Migration and removed components

This branch is a clean rebuild from main; the old application remains on legacy/full-version. Removed from the new runtime: Placed-27, personal-profile tools, multiple Redis stores, Upstash Search, the custom crawl frontier/lease system, the httpx-first fetch path, hand-managed browser/session code, page/query caches, the server-hosted local LLM, and the fixed crawl LangGraph pipeline. The old .mcp.json with local machine paths is not included.

Before production use, verify visible article extraction, robots.txt failure behaviour, SQLite FTS5 availability, and the installed FastMCP transport/endpoint. Ask pict.live's owners for permission before public hosting, keep source links in responses, protect hosted endpoints, persist the database, and avoid collecting unnecessary candidate personal details.

## Resume framing

Only make claims you have actually measured. The active server provides seven FastMCP tools, including deterministic, source-linked interview evidence packs for client-side preparation.
