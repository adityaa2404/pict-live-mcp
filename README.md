# PL MCP

**PL MCP** is a source-grounded MCP service for searching and preparing from interview experiences published on PICT Live. It stores parsed interview records in SQLite or Supabase Postgres and exposes search and preparation tools to MCP clients.

The repository contains two separate runtimes:

- **Python ingestion and local MCP:** discovers and parses PICT Live interview pages, imports JSONL exports, and provides a local FastMCP server.
- **Supabase Edge MCP:** serves the records already stored in Postgres through a stateless Streamable HTTP MCP endpoint. It does not crawl the website or call an LLM.

The current data model covers interview-experience pages under `/single/<slug>`. It does not model placement statistics, placement-year tables, job listings, feeds, or standalone company profiles.

## Project status

The repository includes a Supabase migration, a Deno Edge Function, Python ingestion code, and GitHub Actions workflows.

The CI workflow validates the migration against a temporary PostgreSQL 17 service, runs the Python tests and type-checks the Deno function. A successful CI run does **not** prove that a linked Supabase project has applied the migration, that the Edge Function is deployed, that production data has been imported, or that a complete MCP client session has been tested against the hosted endpoint.

The Supabase project is connected to this GitHub repository. The exact automatic-branching and production-deployment options are configured in the Supabase Dashboard, not recorded in this repository; see [Supabase GitHub integration](https://supabase.com/docs/guides/deployment/branching/github-integration).

## Architecture

```text
                         PICT Live
                            |
             sitemap / companies / single pages
                            |
                            v
                  Python ingestion runtime
                Crawl4AI + HTML parser
                            |
                Interview validation/model
                            |
                   SQLite or Postgres
                            |
              Supabase Postgres tables/RPCs
                            |
                            v
                Deno Supabase Edge Function
              MCP Streamable HTTP transport
                            |
                            v
                      MCP clients

  Alternative import path:
  Owner-provided JSONL export -> Pydantic validation -> same store
```

Ingestion and MCP serving are separate operations. The crawler/importer writes records to the configured store. The remote Edge Function only reads stored records through Postgres RPCs.

## Repository structure

```text
src/pict_mcp/
  config.py              Environment-based application settings
  crawler.py             Crawl4AI browser lifecycle, host checks and pacing
  discovery.py            Sitemap and company-directory discovery
  parser.py               HTML-to-Interview parser
  parser_helpers.py       Article metadata parsing helpers
  models.py               Pydantic interview and round models
  ingest.py               Fetch, parse and persist discovered pages
  ingest_export.py        JSONL validation, redaction and import
  cli.py                  Crawl, import and status commands
  store.py                SQLite/Postgres store selection
  store_core.py           SQLite persistence
  store_queries.py        SQLite read queries
  store_postgres.py       PostgreSQL persistence and queries
  seen.py                 SQLite/Postgres/optional Redis crawl state
  analytics.py            Company overview and comparison logic
  prep.py                 Deterministic company evidence-pack builder
  server.py               Local Python FastMCP server and eight local tools

.github/skills/
  guardrails.md                      Shared policy for all Copilot skills
  find-company-experiences/SKILL.md  Search first; crawl once on a raw-search miss
  prepare-for-company/SKILL.md       Build source-grounded preparation briefs; offer optional export
  interview-prep-md/SKILL.md         Create a customized Markdown prep guide and checklist

supabase/
  config.toml
  migrations/
    20261210000100_pict_interviews.sql
    20261214000100_restrict_mcp_rpc_access.sql
  functions/
    pict-live-mcp/
      deno.json
      index.ts             Edge Function, OAuth gate and HTTP transport
      auth-claims.ts       Verified OAuth-only token claim validator
      auth-claims.test.ts  OAuth token-claim gate tests
      oauth-consent.ts     Browser login and OAuth approval page
      oauth-consent.test.ts Consent page security/behavior tests
      tools.ts             Seven remote MCP tools

tests/                     Python and Postgres smoke tests
.github/workflows/
  ci.yml                   Python/Postgres tests and Deno type-check
  ingest-pict.yml          Manual ingestion workflow
  deploy-supabase-staging.yml
                           Optional manual staging deployment
.env.example
pyproject.toml
requirements.txt
```

## Supported interview record

The Pydantic `Interview` model contains:

| Field | Description |
|---|---|
| `id` | Record identifier |
| `source_url` | Source interview page URL |
| `company` | Company name |
| `role`, `location` | Role and location, when parsed |
| `date`, `published_at` | Interview and publication dates, when available |
| `batch`, `branch`, `mode` | Candidate/interview metadata, when available |
| `rounds` | Round number, name, duration, description and questions |
| `technologies` | Technology/skill strings found by the parser |
| `questions`, `tips` | Extracted questions and tips |
| `reads` | Read count, when present |

Not every source page contains every field. Missing information remains absent; the parser does not infer it.

The parser does not collect author/byline names. The current model does not define candidate email or CGPA fields. Comment content is not part of the public remote data: the JSONL importer drops incoming `comments`, and the Postgres read RPCs remove the `comments` key from returned payloads.

## Requirements

- Python 3.11 or later.
- Supabase CLI for database and Edge Function operations.
- Deno 2 for local Edge Function checks.
- Docker for running the local Supabase stack.

## Local Python setup

Create and activate a virtual environment:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
source .venv/bin/activate
```

Install the project, test dependencies and Postgres driver:

```bash
python -m pip install --upgrade pip
pip install -e ".[dev,postgres]"
crawl4ai-setup
```

Optional extras:

```bash
pip install -e ".[redis]"   # Redis crawl-state mirror
pip install -e ".[agent]"   # Retained LangGraph experiment
```

The optional LangGraph extra is not required by the normal ingestion commands, local FastMCP tools, or the Deno Edge Function.

## Configuration

Copy `.env.example` to `.env` and set only the values needed for the selected workflow. Do not commit `.env`, database passwords, access tokens, or Supabase secrets.

| Variable | Default | Purpose |
|---|---|---|
| `PICT_BASE_URL` | `https://www.pict.live` | Crawl target |
| `DB_PATH` | `data/pict.sqlite` | SQLite database path |
| `DATABASE_URL` | Unset | When set, Python uses PostgreSQL instead of SQLite |
| `CRAWL_USER_AGENT` | Project user agent | Browser crawler user agent |
| `CRAWL_CONCURRENCY` | `2` | Maximum concurrent page fetches |
| `CRAWL_MIN_DELAY_SECONDS` | `0.5` | Minimum delay between fetch starts |
| `CRAWL_TIMEOUT_MS` | `30000` | Page timeout |
| `REVISIT_HOURS` | `24` | Revisit interval for successfully parsed pages |
| `PICT_CRAWL_AUTHORIZED` | Unset/false | Required only for manual bulk CLI crawling; automatic company-scoped MCP refresh does not require this flag |
| `REDIS_URL` | Unset | Optional Redis mirror for crawl seen-state |
| `MCP_TRANSPORT` | `stdio` | Local Python FastMCP transport |
| `MCP_AUTH_TOKEN` | Unset | Static token for the optional local HTTP FastMCP mode |
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Local HTTP bind address and port |

`REDIS_URL` is used for crawl seen-state. It is not the remote MCP search database or a replacement for Postgres.

### Select a storage backend

**SQLite (default):**

Leave `DATABASE_URL` unset. The Python tools and ingestion commands use `DB_PATH`.

**Supabase Postgres:**

Set `DATABASE_URL` to a Postgres connection string for the Supabase project. The Python ingestion process connects directly to Postgres using this credential. For GitHub-hosted runners, use the Session Pooler connection string when the runner cannot use the direct IPv6 endpoint. Keep this credential in a secret store.

```env
DATABASE_URL=postgresql://postgres.<project-ref>:<password>@<pooler-host>:5432/postgres
```

URL-encode special characters in the password. Never put this connection string in frontend code or Edge Function secrets.

## Ingestion

### Crawl PICT Live

The repository owner has confirmed permission for this crawler and its company-scoped discovery workflow. For raw company-experience discovery, the local `find-company-experiences` Copilot skill automatically attempts one company-scoped refresh after the local search (and conditional typo correction, when needed) still returns no matches. It never asks the end user for confirmation. The MCP refresh does not require a separate environment opt-in; the crawler's same-site restrictions, robots handling, request pacing, timeouts, concurrency and page cap remain enforced. Manual bulk CLI crawling remains opt-in. No scheduled crawler is configured in this repository.

Set the following in the worker environment or local `.env`:

```env
PICT_CRAWL_AUTHORIZED=true
```

Then run:

```bash
python -m pict_mcp.cli crawl --max 5000
python -m pict_mcp.cli stats
```

To crawl one company:

```bash
python -m pict_mcp.cli crawl-company "Company Name"
```

The crawler implementation:

- Uses Crawl4AI with a headless Chromium browser.
- Starts discovery from `sitemap.xml` and the `/companies` directory.
- Follows same-host links to `/single/` interview pages.
- Checks `robots.txt` through Crawl4AI's `check_robots_txt` option.
- Applies a configurable concurrency limit, minimum request delay, page timeout and retry attempts.
- Stores page status and content hashes so later runs can skip recently checked pages and revisit changed/eligible pages.

The discovery/parser logic is specific to the current PICT Live page structure. It should be rechecked when that site changes.

### Import a JSONL export

The alternative import path accepts one JSON object per line. Each object must validate against the `Interview` model.

```bash
python -m pict_mcp.cli import-jsonl ./approved-export.jsonl
python -m pict_mcp.cli stats
```

The importer:

- Validates each line with Pydantic.
- Drops the `comments` field.
- Applies regex-based redaction for email addresses and Indian mobile-number patterns in string values.
- Limits an individual JSONL line to 2 MB.
- Commits records independently so an interrupted import can be rerun.
- Reports validation failures by line number without printing the record contents, and exits non-zero when rows fail.

The redaction is best-effort pattern matching, not a complete PII detection or anonymization system.

### GitHub Actions ingestion

`.github/workflows/ingest-pict.yml` runs on demand. Leave the optional `company` input blank for bulk ingestion, or supply a company name to run the bounded company crawler.

To use it, configure:

- Repository variable `PICT_LIVE_CRAWL_AUTHORIZED=true`.
- Repository secret `DATABASE_URL` with the Postgres connection string.

The workflow checks the authorization variable and installs the Python crawler. It runs `crawl --max 5000` for a bulk job or `crawl-company` for a company refresh. Company jobs crawl up to 20 interview pages and skip ambiguous directory matches. The worker sets concurrency to 1, request delay to 1 second, and revisit interval to 720 hours. The Python CLI independently checks `PICT_CRAWL_AUTHORIZED=true`.

### Enable automatic hosted company refresh

1. Merge the updated ingestion workflow to `main`, configure the repository variable and secret above for source-owner-approved PICT Live ingestion, and apply the database migrations.
2. Create a fine-grained GitHub token restricted to `adityaa2404/pict-live-mcp` with repository **Actions: Read and write**. Set it as the Supabase Edge Function secret `PICT_REFRESH_GITHUB_TOKEN`, then deploy the updated `pict-live-mcp` function. [GitHub workflow dispatch permissions](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)
3. From the hosted MCP client, call `search_experiences` with an explicit company. When the search misses and Postgres has no records for that company, the server requests the company workflow and returns a refresh status. After **Ingest PICT Live** finishes in GitHub Actions, repeat the search. The refresh can produce zero results if PICT Live has no matching company page or interviews.

When a user asks again for newer or additional reports after a stored search, `request_company_refresh` can queue a bounded refresh even if the company already has records. `company_refresh_status` checks the last tracked run for the company, and the client searches again once the run finishes. Both ways to request a refresh share the same database budget of one dispatch attempt per company, three per authenticated user, and twelve in total in a rolling 24-hour window. A failed or unconfirmed dispatch keeps its reservation for the window so retries cannot start duplicate jobs.

## Supabase database

The migration in `supabase/migrations/` creates:

- `public.pages`: canonical URL, parse status, content hash, failure count, last error and timestamps.
- `public.interviews`: normalized company/role/date fields and the structured interview JSON.
- `public.crawl_runs`: ingestion run status, timestamps and summary counters.

The migration adds a generated PostgreSQL full-text search vector and GIN indexes, plus `pg_trgm` support and a company-name index for fuzzy matching.

### Database access model

The migration enables Row Level Security and revokes direct table access from `anon` and `authenticated`. The six interview-data read RPCs are executable only by Supabase's `service_role`; execution is revoked from `PUBLIC`, `anon` and `authenticated`. Default function privileges are also tightened so newly created public-schema functions do not become callable by API roles automatically.

The remote MCP Edge Function is the only application path to those RPCs:

1. It validates the caller's Supabase Auth access token using the publishable/anon key.
2. It creates a separate database client with the server-only `service_role` key.
3. It executes the read RPCs through that privileged client. The caller's JWT is not forwarded to Postgres.

Direct RPC calls through the Data API fail for both unauthenticated (`anon`) and signed-in (`authenticated`) callers. The RPCs return sanitized projections; returned interview JSON excludes `comments`. The service-role key bypasses RLS, so it must remain inside the Edge Function environment and must never be sent to a browser, MCP client, repository, or log.

The Python ingestion worker uses its separately managed `DATABASE_URL` credential to write records. The Edge Function does not receive the database password. The MCP gate verifies the JWT and requires Supabase's OAuth `client_id` claim, so a normal email/password or magic-link session token cannot be used to bypass the MCP OAuth consent flow. Any user can create their own Supabase Auth account when signups are enabled, then authorize a registered MCP client; a separate per-user email/ID allowlist is not implemented.

## Supabase and GitHub integration

The `supabase/` directory is at the repository root. In the Supabase GitHub integration, the repository **Working directory** should therefore be `.`.

The GitHub integration and the repository's GitHub Actions workflows are separate deployment mechanisms:

- Supabase watches repository commits, branches and pull requests after the integration is enabled.
- If **Automatic branching** is enabled, GitHub branches can be paired with Supabase preview branches. The preview database is built from committed migrations; production database contents are not copied into a preview branch.
- If **Deploy to production** is enabled, pushes/merges to the configured production branch can apply migrations and deploy Edge Functions declared in `supabase/config.toml`.
- These switches are controlled in the Supabase Dashboard. Their state cannot be determined from this repository alone.

See the [Supabase GitHub integration guide](https://supabase.com/docs/guides/deployment/branching/github-integration) for the integration behavior and setup options.

### Optional browser-origin allowlist

The Deno function does not require `MCP_ALLOWED_ORIGINS` for native or server-to-server MCP clients. Requests without an `Origin` header may connect normally, but MCP operations still require a valid Supabase OAuth access token.

When a browser-based client needs direct access, set `MCP_ALLOWED_ORIGINS` as a Supabase Edge Function secret to a comma-separated list of exact HTTP(S) origins, with no path or trailing slash. Requests carrying an unlisted `Origin` header receive HTTP 403; allowed browser origins receive CORS headers. Wildcard origins are rejected.

```bash
supabase secrets set "MCP_ALLOWED_ORIGINS=https://your-frontend.example" --remote=<project-ref> --yes
```

Supabase provides `SUPABASE_URL`, `SUPABASE_ANON_KEY` / `SUPABASE_PUBLISHABLE_KEYS`, and `SUPABASE_SERVICE_ROLE_KEY` / `SUPABASE_SECRET_KEYS` to hosted Edge Functions by default. The code supports the legacy single-key variables and the newer JSON key dictionaries (using the `default` key when present). You do not need to copy the service-role/secret key into GitHub Actions or set it manually. It bypasses RLS and must remain server-side.

### Choose one deployment path per target

**Path A — Supabase GitHub integration**

Use this when the Supabase integration is configured to create preview branches and/or deploy to the production branch. Commit migrations and Edge Function source under `supabase/`; Supabase runs its branching/deployment workflow according to the Dashboard options. Do not also run the manual deployment workflow against the same project/branch for the same commit.

**Path B — Manual staging workflow**

The repository also contains `.github/workflows/deploy-supabase-staging.yml`. This is an alternative staging deployment to the GitHub Environment named `pl-mcp`. It:

1. Applies pending Supabase migrations. Auth OAuth settings are configured once through the Supabase Dashboard; the workflow deliberately does not run `supabase config push` because that command requires unrelated broad configuration-read permissions on scoped PATs.
3. Sets the optional `MCP_ALLOWED_ORIGINS` Edge Function secret when a non-empty GitHub Environment variable is configured, and removes a stale value when it is unset.
4. Deploys `pict-live-mcp`.
5. Checks health, protected-resource metadata, OAuth authorization-server discovery, the consent UI and the unauthenticated OAuth challenge.

Configure these GitHub Environment values before running it:

| Type | Name | Purpose |
|---|---|---|
| Secret | `SUPABASE_ACCESS_TOKEN` | Supabase personal access token |
| Secret | `SUPABASE_DB_URL` | Full shared Session pooler URI from Supabase Connect; session mode, IPv4, port 5432 (contains DB password) |

Copy the complete URI from the **Shared pooler** connection-string field (use the copy icon beside the URI, not the individual connection parameters). Replace the password placeholder before saving it as a GitHub secret. Percent-encode reserved characters in the password. The workflow validates that the parsed host is the pooler host, the username is `postgres.<project-ref>`, the port is `5432`, and the database is `postgres`; it never prints the URI or password.
| Variable | `SUPABASE_PROJECT_REF` | 20-character Supabase project ref |
| Variable (optional) | `MCP_ALLOWED_ORIGINS` | Exact allowed browser origins; omit for origin-less native/server-to-server clients |

For branch-only staging, create and push an explicit tag matching `staging-deploy-*` from the reviewed feature-branch commit. This triggers only the staging deployment workflow; ordinary feature-branch pushes do not deploy. The **Run workflow** button becomes available after the workflow is merged into the default branch. Do not use both this manual workflow and the Supabase GitHub integration to deploy the same target/commit.

### Manual CLI commands

For local/manual administration, install the [Supabase CLI](https://supabase.com/docs/guides/cli) and authenticate:

```bash
supabase login
supabase link --project-ref <project-ref>
supabase config push --remote=<project-ref> --yes
supabase db push --remote
supabase secrets set "MCP_ALLOWED_ORIGINS=https://your-frontend.example" --remote=<project-ref> --yes
supabase functions deploy pict-live-mcp --remote=<project-ref> --use-api --yes
```

Review the target project and migration diff before applying migrations to a hosted database. Supabase CLI's `--remote` target syntax is documented in the [CLI reference](https://supabase.com/docs/reference/cli/supabase-db-remote).

## Remote MCP endpoint

After the Edge Function is deployed, its HTTP endpoint is:

```text
https://<project-ref>.supabase.co/functions/v1/pict-live-mcp
```

The function uses the MCP TypeScript SDK and a stateless Streamable HTTP transport. It creates the MCP server and transport for each request; it does not rely on in-memory MCP sessions.

### OAuth 2.1 authentication

The remote MCP endpoint uses Supabase Auth as its OAuth 2.1 authorization server. The Edge Function uses `@supabase/server`'s `withOAuthProtectedResource` wrapper to publish OAuth Protected Resource Metadata at:

```text
https://<project-ref>.supabase.co/functions/v1/pict-live-mcp/oauth-protected-resource
```

Unauthenticated MCP requests receive HTTP 401 with a `WWW-Authenticate` challenge that points MCP clients to this metadata. The client discovers the Supabase authorization server, registers through Dynamic Client Registration, and runs the Authorization Code + PKCE flow. Supabase issues and refreshes the access tokens. The Edge Function verifies the JWT and requires its OAuth `client_id` claim before accepting MCP requests; ordinary Supabase user-session tokens without that claim are rejected.

After authentication, the Edge Function executes database RPCs with its server-only `service_role` key. The user's token is not forwarded to Postgres. The service-role key is never returned to the browser consent page or MCP client.

#### Configure Supabase Auth once

The OAuth and self-service registration settings are version-controlled in `supabase/config.toml`:

```toml
[auth]
enable_signup = true

[auth.oauth_server]
enabled = true
authorization_url_path = "/functions/v1/pict-live-mcp/oauth/consent"
allow_dynamic_registration = true
```

Configure Supabase Auth once in the Dashboard before the first deployment. Under **Authentication → Settings**, enable new user signups and the email provider. Under **Authentication → OAuth Server**, enable OAuth 2.1 and Dynamic Client Registration, and set the Authorization Path to `/functions/v1/pict-live-mcp/oauth/consent`. The staging workflow intentionally does not run `supabase config push`: the CLI reads unrelated database, storage, realtime and infrastructure configuration when comparing remote config, which requires broader PAT permissions than this deployment needs. The consent screen still requires a signed-in user to explicitly approve each MCP client.

In **Authentication → URL Configuration**, Supabase Auth combines the Site URL with the OAuth Authorization Path. For the current Edge Function-hosted consent page, the Site URL must therefore be:

```text
https://<project-ref>.supabase.co
```

The consent page calls `signInWithOtp` with the current page URL, including the per-request `authorization_id` query parameter. Add this globstar Redirect URL so the dynamic query string is allowed:

```text
https://<project-ref>.supabase.co/functions/v1/pict-live-mcp/oauth/consent**
```

Changing the Site URL can affect other Auth email redirects in the project. Check any existing app before changing it. If the project already uses a separate website as its Site URL, do not change it blindly: host the consent page at that existing origin plus the configured Authorization Path, and update `authorization_url_path` and the redirect allow-list to match. Supabase supports `**` as a globstar in general Auth redirect URL patterns; this is separate from OAuth client redirect URIs, which require exact matches.

The consent page supports public self-service registration and sign-in. New users can create an account with email/password (with password confirmation) or request an email link; the email-link flow uses `shouldCreateUser: true`, so it creates an account when needed. Existing users can sign in using either method. When email confirmation is enabled, the user confirms the address and returns to the pending authorization request before approving the MCP client. The page shows the OAuth client name, redirect destination and requested scopes, and requires an explicit Approve or Deny action. No admin invitation or pre-created account is required.

Supabase OAuth 2.1 Server is currently documented as beta. For production OAuth use, Supabase recommends asymmetric JWT signing keys (RS256 or ES256); evaluate that change in the project's JWT Signing Keys settings before production rollout.

#### Connect from VS Code

Add the hosted endpoint to `.vscode/mcp.json` (or VS Code's MCP Servers UI):

```json
{
  "servers": {
    "pict-live": {
      "type": "http",
      "url": "https://<project-ref>.supabase.co/functions/v1/pict-live-mcp"
    }
  }
}
```

No bearer token or OAuth client ID is hardcoded in this file. On the first connection, VS Code should receive the 401 challenge, open the browser authorization flow, and keep the resulting OAuth credentials in its own credential storage.

The Supabase gateway JWT check is disabled for this function so that `/health` and OAuth discovery/consent routes can be public. The `withOAuthProtectedResource` middleware publishes RFC 9728 metadata and adds the `WWW-Authenticate` challenge. The application itself protects MCP routes, verifies Supabase JWT claims, and requires an OAuth `client_id`. Requests carrying an `Origin` header are accepted only when that exact origin is listed in the optional `MCP_ALLOWED_ORIGINS` allowlist. Requests without an `Origin` header are supported for native and server-to-server clients, but MCP routes still require OAuth authentication.

### Operational limits in the current implementation

- The per-user throttle is 60 requests per 60-second window in a function process. It is in-memory and is not a distributed rate limiter across Edge Function instances.
- The 256 KiB request check uses the declared `Content-Length` header. It is not a streaming body-size enforcement mechanism for requests that omit that header.
- Email/mobile redaction is regex-based and best effort.
- Database read RPCs are restricted to `service_role`; direct `anon` and `authenticated` calls are denied.
- The OAuth flow has not yet been validated end-to-end with a real VS Code MCP client against a deployed Supabase project.

## Remote MCP tools

The Edge Function exposes these tools:

| Tool | What it does |
|---|---|
| `search_experiences` | Full-text search with optional company, role-family and batch filters; can queue a PICT Live refresh for a company absent from the dataset |
| `request_company_refresh` | Queue a refresh after an explicit repeated request for newer or additional reports |
| `company_refresh_status` | Check whether the latest tracked company refresh is pending, finished, or failed |
| `get_experience` | Fetch one stored record by ID or canonical source URL |
| `list_companies` | List stored companies and experience counts |
| `company_overview` | Summarize up to the 50 most recent stored records for a company; optional topic filter |
| `compare_companies` | Compare two companies using their stored recent interview records |
| `data_status` | Return record count, page statuses and latest successful ingestion timestamp |
| `prepare_for_company` | Build a source-linked evidence pack from up to eight stored experiences |

These tools query the Supabase database. The Python worker handles queued website ingestion outside the MCP request. `prepare_for_company` uses stored records, and the MCP client is responsible for any final natural-language synthesis from the returned evidence.

## Local Python MCP server

Run the Python FastMCP server:

```bash
python -m pict_mcp.server
```

It uses SQLite by default or Supabase Postgres when `DATABASE_URL` is set. The default transport is `stdio`, intended for a local MCP client. The optional HTTP transport is configured with `MCP_TRANSPORT=http`; when exposing it beyond loopback, configure `MCP_AUTH_TOKEN` and use TLS at the hosting layer.

The local Python server exposes eight tools: seven local search/read/analytics tools and `crawl_company`. The company-scoped crawl tool reuses the existing Python discovery, Crawl4AI, parser and persistence pipeline. It runs automatically when the raw-search skill needs a refresh; it does not require a separate environment opt-in or user confirmation. Its page count is capped by `AGENT_CRAWL_MAX_PAGES` (maximum 20), and it retains same-site, robots, pacing and timeout safeguards. Manual bulk CLI crawling remains protected by `PICT_CRAWL_AUTHORIZED`. It does not call an LLM.

All three Copilot skills follow the shared policy in `.github/skills/guardrails.md`. For raw company experience lookups, the `find-company-experiences` skill searches local records first. If the typed company name looks misspelled, it calls `list_companies` to find an obvious canonical spelling (for example, "pgonepe" to "PhonePe") and retries with that name. If the name looks correctly spelled, it skips the company list. Whenever the resolved local search is still empty, it immediately attempts one company-scoped refresh and searches again. It never asks for crawl confirmation, uses the automatic MCP refresh path without a manual opt-in flag, and does not expose configuration details. The separate `prepare-for-company` skill is reserved for preparation briefs; if no local evidence exists, it does not crawl and continues with clearly labeled role-based guidance. After presenting a brief, it offers an optional Markdown export. If the user agrees, Copilot activates the independent `interview-prep-md` skill, which gathers the assessment/interview date and preparation level and creates a customized workspace document with an editable checklist. The document skill does not add an MCP tool or write through the server.

## Tests

Run the Python test suite:

```bash
pytest -q
```

The GitHub Actions CI workflow performs the following checks:

1. Starts a temporary PostgreSQL 17 service.
2. Creates Supabase-style `anon`, `authenticated` and `service_role` roles for migration validation.
3. Applies the schema migration and the RPC-access restriction migration.
4. Runs SQL smoke tests proving direct `anon` and `authenticated` RPC calls are denied while `service_role` can read the sanitized records.
5. Runs Python unit and Postgres integration tests.
6. Runs `deno check` for the Edge Function and Deno tests for the OAuth consent page, OAuth-only token-claim validator, and origin policy.

CI does not deploy to your Supabase project, import production records, test a live crawl, configure Supabase Auth users/providers, or prove full remote MCP client compatibility.

## Known scope boundaries

- Only PICT Live `/single/*` interview-experience records are modeled.
- Placement statistics, placement-year tables, feeds, job listings and company profiles are not separate supported datasets.
- The HTML parser depends on the current PICT Live page structure.
- The JSONL importer requires records that match the current `Interview` schema.
- There is no documented source API or webhook adapter in this repository.
- The remote MCP runtime can request a refresh; Python performs ingestion separately.
- There is no general MCP OAuth 2.1 authorization server or distributed rate limiter in the current implementation.
