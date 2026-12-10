# PICT Live MCP

A source-grounded interview intelligence service for PICT Live. The repository separates **Python batch ingestion** from the **remotely hosted MCP runtime**.

- Python + Crawl4AI discovers, fetches and parses PICT Live interview experiences.
- Supabase PostgreSQL stores the normalized interview records, page state and full-text search index.
- A Deno Edge Function exposes seven MCP tools over Streamable HTTP.
- MCP clients perform the final natural-language synthesis from returned evidence.

The online MCP path never crawls PICT Live. A user search reads Supabase only.

## Architecture

```text
                 BATCH INGESTION (Python)
 PICT Live -> discovery -> Crawl4AI -> parser -> ingest
                                                   |
                                                   v
                                      Supabase PostgreSQL
                                   pages + interviews + FTS
                                                   ^
                                                   |
                   ONLINE MCP (Deno)               |
 VS Code / ChatGPT -> Supabase Edge Function ------+
                      Streamable HTTP
                             |
                       seven MCP tools
                             |
                    structured source evidence
                             |
                         client LLM
```

One full ingestion **run** is a batch job, not one HTTP request. The job makes the requests needed to discover and fetch all eligible pages. After the data is stored, MCP calls do not access PICT Live.

## Current supported dataset

The active Python parser and the seven MCP tools currently cover PICT Live interview experiences under `/single/<slug>`, discovered through the sitemap and company directory.

Placement-year tables, feed-specific records and standalone company-page metadata are not yet separate parsed datasets. They should be added as distinct domain models and tables rather than mixed into the interview record.

Candidate profile fields such as email and CGPA are intentionally not extracted.

## Repository layout

```text
src/pict_mcp/
  crawler.py                 # Crawl4AI lifecycle, pacing, retries
  discovery.py               # Sitemap and company-directory discovery
  parser.py                  # PICT article -> Interview
  parser_helpers.py
  ingest.py                  # Fetch, parse, persist each page
  cli.py                     # Batch ingestion entry point
  models.py                  # Pydantic domain models
  store.py                   # SQLite store + backend factory
  store_core.py              # SQLite schema and writes
  store_queries.py            # SQLite queries
  store_postgres.py           # Supabase Postgres ingestion adapter
  store_utils.py
  seen.py                    # SQLite, Postgres and optional Redis seen-state
  analytics.py
  prep.py                     # Existing Python evidence-pack implementation
  server.py                   # Local Python FastMCP server

supabase/
  config.toml
  migrations/
  functions/pict-live-mcp/
    deno.json
    index.ts                  # Deno Edge Function + Streamable HTTP
    tools.ts                  # Port of the seven MCP tools

tests/
.github/workflows/ci.yml
.github/workflows/ingest-pict.yml
.env.example
pyproject.toml
requirements.txt
```

## Data model

The Supabase migration creates `pages` and `interviews` tables. Page state records canonical URL, crawl status, content hash, failure count, last error and crawl timestamps. Interview records store the source URL, company, role, batch, branch, interview date, publication date and the complete structured interview JSON.

A generated `tsvector` column indexes company, role and the extracted JSON record. GIN indexes support full-text lookup; `pg_trgm` supports fuzzy company-name matching. Read-only RPCs provide search, company listing, company records, company counts and data status.

## Storage backends

The Python crawler supports two storage modes:

| Mode | Configuration | Use |
|---|---|---|
| SQLite | `DATABASE_URL` unset | Local development and tests |
| Supabase Postgres | `DATABASE_URL` set | Shared ingestion database |

The `PostgresStore` adapter implements the ingestion-facing operations required by the crawler. The crawler, discovery and parser remain Python modules and do not need to know which storage backend is active.

The database connection string is used only by the Python ingestion worker and the optional local Python FastMCP server. Use the Supabase **Session Pooler** connection string for IPv4-only runners such as GitHub Actions. Keep the database password in a local `.env` file or GitHub Actions secret; never commit it.

### Install Python dependencies

```bash
pip install -r requirements.txt
pip install -e ".[dev]"
crawl4ai-setup
```

For Postgres ingestion:

```bash
pip install -e ".[postgres]"
```

The retained LangGraph experiment is optional:

```bash
pip install -e ".[agent]"
```

LangGraph and LangChain are not required by the active Deno MCP runtime or the core crawler installation.

## Configure and run Python ingestion

Copy `.env.example` to `.env`. For local SQLite, leave `DATABASE_URL` unset.

For Supabase Postgres, set:

```env
DATABASE_URL=postgresql://postgres.<project-ref>:<password>@<session-pooler-host>:5432/postgres
```

Use the exact connection string from Supabase Dashboard → Connect → Session Pooler. URL-encode special characters in the password.

Use an owner-provided API, signed webhook, or export for production. Import an approved JSONL export (one Interview-shaped JSON object per line):

    python -m pict_mcp.cli import-jsonl ./approved-export.jsonl
    python -m pict_mcp.cli stats

The importer validates each row with the Interview model, removes comments, redacts email and Indian phone patterns, and upserts each record independently. Re-running the same export is safe. Malformed records are reported by line number without echoing their content, and the command exits non-zero if any rows fail.

The online MCP tools never start ingestion. The existing browser crawler is disabled by default and requires explicit source-owner authorization.
## Supabase setup

### Prerequisites

- A Supabase project.
- Supabase CLI.
- Deno 2.
- Docker or a compatible runtime for local Supabase development.
- Node.js 20+ for the Supabase CLI.

Authenticate and link the repository:

```bash
supabase login
supabase link --project-ref <your-project-ref>
```

Apply the schema:

```bash
supabase db push
```

For local development:

```bash
supabase start
supabase db reset
```

The migration enables RLS and denies direct table access to `anon` and `authenticated`. Only bounded, read-only `SECURITY DEFINER` RPCs expose sanitized projections using a fixed `search_path`; client roles cannot query `pages`, `interviews` or `crawl_runs` directly. The Python ingestion connection writes directly using the database credentials.

### Run the Edge Function locally

```bash
supabase functions serve pict-live-mcp
```

Local MCP endpoint:

```text
http://localhost:54321/functions/v1/pict-live-mcp
```

The function expects the Supabase project URL and anon/publishable key in its Edge Function environment. Supabase supplies project values to hosted functions; check the local function environment when running the local stack.

### Deploy

```bash
supabase functions deploy pict-live-mcp
```

Deployed endpoint:

```text
https://<project-ref>.supabase.co/functions/v1/pict-live-mcp
```

The function uses the official MCP TypeScript SDK and a stateless Streamable HTTP transport. It creates a server and transport per request, avoiding in-memory sessions across Edge Function invocations.

**Authentication is required.** Clients must sign in through Supabase Auth and send the short-lived access token as `Authorization: Bearer <access_token>`. The Edge Function verifies it with Supabase Auth on each request and forwards the same JWT to Postgres RPCs. The anon/publishable key identifies the project; it is not a user credential. Never put the service-role key or database password in Edge Function configuration.

## Authentication and operational controls\n\nCreate users in Supabase Auth or configure an approved sign-in provider. Clients must obtain a Supabase Auth session and present its access token. Set `MCP_ALLOWED_ORIGINS` to a comma-separated browser-origin allowlist. The function applies a process-local per-user throttle and request-size cap as defense in depth. Process-local limits are not distributed across Edge isolates; configure Supabase gateway-level rate limiting for production. Health checks are unauthenticated and disclose no data-store details.\n\n## MCP tools

The Deno server ports the existing seven tools:

| Tool | Purpose |
|---|---|
| `search_experiences` | Full-text search with company, role-family and batch filters |
| `get_experience` | Retrieve a complete record by ID or URL |
| `list_companies` | List companies and stored experience counts |
| `company_overview` | Aggregate up to the 50 most recent company experiences |
| `compare_companies` | Compare company interview patterns |
| `data_status` | Report stored record count, page statuses and last crawl time |
| `prepare_for_company` | Build a deterministic, source-linked evidence pack |

PostgreSQL `websearch_to_tsquery` provides web-style boolean syntax and English stemming; `ts_rank_cd` ranks matches; `pg_trgm` supports fuzzy company-name matching. Search is bounded to 50 results and preparation to eight experiences. Company overview and comparison use up to the 50 most recent experiences.

The Deno tools do not call an LLM or access the PICT website. Public payloads omit free-text comments, which the ingestion parser no longer collects.

## Local Python FastMCP server

The Python FastMCP server remains available for local development. It uses SQLite by default, or the same Supabase Postgres backend when `DATABASE_URL` is configured:

```bash
python -m pict_mcp.server
```

It is not the deployed Supabase endpoint. The Deno Edge Function is the remote MCP entry point.

## Tests and validation

Run Python tests:

```bash
pytest -q
```

CI also type-checks the Deno Edge Function with `deno check`.

The current tests are offline. A green CI run does not prove that a remote Supabase project has been linked, that its migration has been applied, that a live PICT crawl succeeded, or that an external MCP client has completed an end-to-end session. Those deployment checks must be run against the configured project.

## Next scope extension

The active parser currently handles interview experiences. Placement-year statistics should be modeled as separate data (for example, academic year, company, branch-wise offers and package data), with their own parser, database migration and MCP tools. Do not store placement statistics as fake interview experiences.

## Design principles

1. Ingestion and serving are separate workloads.
2. Python owns browser-based crawling and parsing.
3. Supabase Postgres is the shared source of truth.
4. The Deno MCP runtime is read-only and stateless.
5. Search and evidence construction are deterministic.
6. Every interview claim should remain attributable to its source URL.
7. Missing information is reported as missing, not fabricated.
