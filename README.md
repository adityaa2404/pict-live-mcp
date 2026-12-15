# PL MCP

> **An educational hobby project.** PL MCP is an independent MCP wrapper for pict.live, built for learning and interview preparation. We own none of the interview data or original content. All credit goes to the owners and developers of pict.live and the contributors who posted their interview experiences. The content belongs to its original rights holders.

PL MCP lets you find PICT Live interview experiences, compare companies, and build source-linked interview prep inside an MCP client.

**Website** [pict-live-mcp.vercel.app](https://pict-live-mcp.vercel.app/)

**MCP endpoint** `https://cpiwdkmlzxzugmqdypim.supabase.co/functions/v1/pict-live-mcp`

## Architecture

[Open the editable draw.io diagram](PL-MCP-Architecture.drawio)

![PL MCP overview showing the MCP client, Vercel consent page, Supabase Auth, Supabase Edge Function and Postgres, and the GitHub Actions ingestion worker with headless Chromium](docs/architecture.png)

### How it works

1. **Connect.** Sign in through Supabase Auth and approve the MCP client on the Vercel consent page.
2. **Search.** The hosted MCP reads interviews from Postgres and returns the results with links to the original reports.
3. **Refresh.** When a crawl is requested, GitHub Actions runs the Python worker. Crawl4AI drives headless Chromium to load PICT Live pages. Python extracts and saves the interview records to Postgres.

## Connect an MCP client

1. Add the MCP endpoint above to a client that supports remote MCP over HTTP and OAuth. Start the connection from the client to open a consent request.
2. Sign in with your PL MCP account, create one with your email and a password, or request a magic link. Open email links in the same browser to return to the pending request.
3. Approve access, then click **Continue to MCP client** on the approval screen.

For VS Code, add this to `.vscode/mcp.json` or use its MCP Servers UI:

~~~json
{
  "servers": {
    "pl-mcp": {
      "type": "http",
      "url": "https://cpiwdkmlzxzugmqdypim.supabase.co/functions/v1/pict-live-mcp"
    }
  }
}
~~~

Try asking, "Find Amazon internship interview experiences from batch 2027 and link me to the original reports."

## MCP tools

PL MCP has a [hosted TypeScript server](supabase/functions/pict-live-mcp/tools.ts) and a [local Python server](src/pict_mcp/server.py). The availability column shows where each tool can be called.

| Tool | Availability | Inputs | What it does |
| --- | --- | --- | --- |
| `search_experiences` | Both | `query`, `company`, `role_family`, `batch`, `limit` (1-50, default 10). All optional. | Returns matching interviews with source URLs. A hosted miss for an unindexed company can queue a refresh. |
| `get_experience` | Both | One of `id` or `url`. Optional `include` accepts `rounds`, `questions`, `tips`, and `comments`. | Returns one stored interview or the requested sections. |
| `list_companies` | Both | Optional `min_count` (default 1). | Lists companies and stored interview counts. |
| `company_overview` | Both | `company`, optional `topic`. | Summarizes up to 50 recent stored interviews. |
| `compare_companies` | Both | `company_a` and `company_b`. | Compares two companies using stored reports. |
| `data_status` | Both | No inputs. | Shows interview counts, page statuses, and crawl timing. |
| `prepare_for_company` | Both | `company`, optional `role`, `focus`, and `max_experiences` (1-8, default 5). | Builds a source-linked prep pack from stored reports. |
| `request_company_refresh` | Hosted | `company`, `repeated_request: true`. | Requests a bounded crawl after the user asks again for more or newer reports. Works for indexed companies too. |
| `company_refresh_status` | Hosted | `company`. | Checks the latest tracked refresh. Search again once it finishes. |
| `crawl_company` | Local | `company`, optional `max_pages` (1-20, default 20). | Runs the Python crawler directly for one company. |

## Skills

Skills are instructions that guide the client on when to call MCP tools and how to present the results.

| Skill | When it runs | What it does |
| --- | --- | --- |
| [`pl-mcp-welcome`](.github/skills/pl-mcp-welcome/SKILL.md) | First greeting or a question about PL MCP | Introduces the project and suggests a starter prompt. |
| [`find-company-experiences`](.github/skills/find-company-experiences/SKILL.md) | Request for a company's interview reports | Guides the search and refresh, then presents reports with source links. |
| [`prepare-for-company`](.github/skills/prepare-for-company/SKILL.md) | Request for company interview prep | Builds an interview prep brief from stored reports. |
| [`interview-prep-md`](.github/skills/interview-prep-md/SKILL.md) | Request for a Markdown prep guide | Writes a personalized study plan and checklist. |

## Repository structure

~~~text
.
|-- frontend/                        Website and browser consent
|   `-- src/
|       |-- Home.tsx
|       `-- OAuthConsent.tsx
|-- src/
|   `-- pict_mcp/                     Python ingestion and local MCP
|       |-- server.py                Local tools
|       |-- cli.py                   Crawl and import commands
|       |-- crawler.py               Crawl4AI and Chromium
|       |-- ingest.py                Fetch, parse, and save
|       |-- parser.py                Interview fields
|       |-- store_postgres.py        Hosted storage adapter
|       `-- agent/                   Optional LangGraph experiment
|-- supabase/
|   |-- functions/
|   |   `-- pict-live-mcp/
|   |       |-- index.ts             Hosted MCP endpoint and auth checks
|   |       |-- tools.ts             Hosted MCP tools
|   |       `-- company-refresh.ts   Crawl requests and status
|   `-- migrations/                  Database schema and permissions
|-- .github/
|   |-- workflows/                   CI, ingestion, and deployment
|   `-- skills/                      Skills for search, onboarding, and prep
|-- tests/                           Python tests and SQL smoke test
|-- eval/                            Interview-prep evaluation
|-- docs/                            Architecture preview
|-- .env.example                     Python configuration example
`-- PL-MCP-Architecture.drawio        Editable diagram
~~~

## Ingestion

GitHub Actions starts the Python worker on demand. The worker finds interview links in PICT Live's sitemap and company listings. During a bulk crawl, it uses the saved page history to skip recently indexed pages and retry eligible failures.

Crawl4AI drives headless Chromium to load the selected pages. The Python worker parses the interview details and saves each record with its source URL in Supabase Postgres. Once the job finishes, MCP searches can find the newly saved reports. [Ingestion workflow](.github/workflows/ingest-pict.yml)

## Database

Postgres stores interviews, crawl history, and refresh requests. The Python worker saves interviews and the hosted MCP reads them. The local Python MCP uses SQLite by default. [Database migrations](supabase/migrations/) · [Interview fields](src/pict_mcp/models.py)

## Configure and deploy

| Where | Settings |
| --- | --- |
| Local Python | Copy [`.env.example`](.env.example) to `.env`. Set `DB_PATH` for SQLite or `DATABASE_URL` for Postgres. |
| Vercel **Production** | Root Directory `frontend`, Vite preset. Set `VITE_SUPABASE_URL` to `https://cpiwdkmlzxzugmqdypim.supabase.co` and `VITE_SUPABASE_PUBLISHABLE_KEY` to that project's `sb_publishable_…` key. Save both as **Config**. |
| GitHub Actions ingestion | Set the repository secret `DATABASE_URL` to the project's Session Pooler URI. Set the repository variable `PICT_LIVE_CRAWL_AUTHORIZED=true` for the approved crawl. |
| Supabase Edge Function | `PICT_REFRESH_GITHUB_TOKEN` for refreshes. `MCP_ALLOWED_ORIGINS` only for browser origins that call the MCP endpoint directly. |
| GitHub Environment `pl-mcp` | Set the environment variable `SUPABASE_PROJECT_REF` to `cpiwdkmlzxzugmqdypim`. Set environment secrets `SUPABASE_DB_URL` to that project's Session Pooler URI and `SUPABASE_ACCESS_TOKEN` to a Supabase token for that project. |

For `SUPABASE_DB_URL` and `DATABASE_URL`, use the same full **Session Pooler** URI from **Supabase → Connect**, on port `5432`. Fill in the database password and percent-encode any reserved characters in it. `SUPABASE_DB_URL` applies migrations. `DATABASE_URL` is where ingestion saves interviews.

The Supabase deployment token needs **Edge Functions → Read and write** and **Edge function secrets → Read and write** for the target project. [Supabase token permissions](https://supabase.com/docs/guides/platform/personal-access-tokens)

### Supabase Auth

Enable the OAuth server, Dynamic Client Registration, and the email provider in Supabase. Set the consent host under **Authentication**:

| Consent host | Site URL | Authorization Path |
| --- | --- | --- |
| Vercel React page | `https://pict-live-mcp.vercel.app` or your frontend origin | `/oauth/consent` |
| Edge Function page | `https://<project-ref>.supabase.co` | `/functions/v1/pict-live-mcp/oauth/consent` |

Add the consent callback to **Redirect URLs** so email sign-in can return the user to the same request. The Vercel example is `https://pict-live-mcp.vercel.app/oauth/consent?authorization_id=*`. [Consent setup](frontend/README.md) · [Supabase OAuth setup](https://supabase.com/docs/guides/auth/oauth-server/getting-started)

For an email-and-password test, you can create and confirm a user in **Authentication → Users**. For self-service signup, enable **Allow new users to sign up**. To deliver confirmation emails and magic links to people outside the Supabase team, configure **Custom SMTP**. [Supabase SMTP setup](https://supabase.com/docs/guides/auth/auth-smtp)

### Deploy and verify

1. Run **Deploy Supabase Staging** from `main`. It applies migrations, deploys the MCP function, and checks health and OAuth. [Deploy workflow](.github/workflows/deploy-supabase-staging.yml)
2. Run **Ingest PICT Live** with a company name, such as `Amazon`. In the same Supabase project, open **Table Editor → public → interviews** and check that reports for that company appear. [Ingestion workflow](.github/workflows/ingest-pict.yml)
3. Redeploy Vercel after setting the Production variables. Connect from an MCP client, complete consent, and search for the company from step 2. [Frontend setup](frontend/README.md)

If ingestion reports `public.interviews does not exist`, check that the deploy workflow applied the migrations and that both database secrets point to the same project. If deployment returns `403` while listing Edge Function secrets, check the project's scope and the token's permissions.

## Tests

- **Python:** `pytest -q`
- **Database and hosted MCP:** CI tests the migrations and runs the Deno checks. [CI workflow](.github/workflows/ci.yml)
- **Frontend:** `npm run build` from `frontend/`.

## Disclaimer

> **An educational hobby project.** PL MCP is an independent MCP wrapper for pict.live, built for learning and interview preparation. We own none of the interview data or original content. All credit goes to the owners and developers of pict.live and the contributors who posted their interview experiences. The content belongs to its original rights holders.
