# PL MCP

> **An educational hobby project**
>
> PL MCP is an independent MCP wrapper for pict.live, built for learning and interview preparation.
>
> Ask your AI chat for reported rounds, interview questions, or a source-linked prep plan. PL MCP brings the reports into the conversation so you can skip copying pages by hand.
>
> We own none of the interview data or original content. All credit goes to the owners and developers of pict.live and the contributors who posted their interview experiences. The content belongs to its original rights holders.

Use PL MCP to find PICT Live interview experiences, compare companies, and build source-linked interview prep in your MCP client.

**Website** [pict-live-mcp.vercel.app](https://pict-live-mcp.vercel.app/)

**MCP endpoint** `https://cpiwdkmlzxzugmqdypim.supabase.co/functions/v1/pict-live-mcp`

## Connect an MCP client

[How to use PL MCP](https://pict-live-mcp.vercel.app/how-to) provides manual setup instructions for supported clients and a copyable AI-agent setup prompt.

1. Add the hosted MCP endpoint above to a client that supports remote MCP over HTTP and OAuth. Start the connection from the client to open a consent request.
2. Sign in with your PL MCP account. If you use an email link, open it in the same browser to return to the pending request.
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

## Architecture

[Open the editable draw.io diagram](PL-MCP-Architecture.drawio)

![PL MCP overview showing the MCP client, Vercel consent page, Supabase Auth, Supabase Edge Function and Postgres, and the GitHub Actions ingestion worker with headless Chromium](docs/architecture.png)

### How it works

1. **Connect.** Sign in through Supabase Auth and approve the MCP client on the Vercel consent page.
2. **Search.** The hosted MCP reads interviews from Postgres and returns the results with links to the original reports.
3. **Refresh.** When a crawl is requested, GitHub Actions runs the Python worker. Crawl4AI drives headless Chromium to load PICT Live pages. Python extracts and saves the interview records to Postgres.

## MCP tools

PL MCP provides 9 hosted tools through its [TypeScript server](supabase/functions/pict-live-mcp/tools.ts) and 8 local tools through its [Python server](src/pict_mcp/server.py).

| Tool | Availability | Inputs | What it does |
| --- | --- | --- | --- |
| `search_experiences` | Both | `query`, `company`, `role_family`, `batch`, `limit` (1-50, default 10). All optional. | Returns matching interviews with source URLs. A hosted miss for an unindexed company can queue a refresh. |
| `get_experience` | Both | One of `id` or `url`. Optional `include` selects `rounds`, `questions`, or `tips`. | Returns one stored interview or the requested sections. |
| `list_companies` | Both | Optional `min_count` (default 1). | Lists companies and stored interview counts. |
| `company_overview` | Both | `company`, optional `topic`. | Summarizes up to 50 recent stored interviews. |
| `compare_companies` | Both | `company_a` and `company_b`. | Compares two companies using stored reports. |
| `data_status` | Both | No inputs. | Shows interview counts, page statuses, and crawl timing. |
| `prepare_for_company` | Both | `company`, optional `role`, `focus`, and `max_experiences` (1-8, default 5). | Builds a source-linked prep pack from stored reports. |
| `request_company_refresh` | Hosted | `company`, `repeated_request: true`. | Requests a bounded crawl after the user asks again for more or newer reports. Works for indexed companies too. |
| `company_refresh_status` | Hosted | `company`. | Checks the latest tracked refresh. Search again once it finishes. |
| `crawl_company` | Local | `company`, optional `max_pages` (1-20, default 20). | Runs the Python crawler directly for one company. |

## Skills

Five skills guide client setup, tool usage and interview preparation.

| Skill | When it runs | What it does |
| --- | --- | --- |
| [`pl-mcp-welcome`](.github/skills/pl-mcp-welcome/SKILL.md) | First greeting or a question about PL MCP | Introduces the project and suggests a starter prompt. |
| [`find-company-experiences`](.github/skills/find-company-experiences/SKILL.md) | Request for a company's interview reports | Guides the search and refresh, then presents reports with source links. |
| [`prepare-for-company`](.github/skills/prepare-for-company/SKILL.md) | Request for company interview prep | Builds an interview prep brief from stored reports. |
| [`interview-prep-md`](.github/skills/interview-prep-md/SKILL.md) | Request for a Markdown prep guide | Writes a personalized study plan and checklist. |
| [`pl-mcp-setup`](frontend/public/skills/pl-mcp-setup/SKILL.md) | Request to connect PL MCP | Guides client configuration, OAuth consent, and a connection check. |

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
|       |-- parser_css.py            Structured interview extraction comparison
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

Crawl4AI drives headless Chromium to load the selected pages using a memory-adaptive dispatcher with up to two concurrent sessions and a one-second interval between request starts in hosted ingestion. The Python worker saves each completed interview with its source URL in Supabase Postgres. It also compares structured CSS extraction against the existing parser and reports field differences, crawl duration, retries and recovery counts. Once the job finishes, MCP searches can find the newly saved reports. [Ingestion workflow](.github/workflows/ingest-pict.yml)

## Database

Postgres stores structured interviews in JSONB, alongside indexed company and role metadata. Full-text search and trigram company matching support retrieval. Page history tracks crawl progress and refresh requests enforce cooldowns. The local Python MCP uses SQLite with FTS5 and BM25 ranking. [Database migrations](supabase/migrations/) · [Interview fields](src/pict_mcp/models.py)

## Tests

GitHub Actions checks the Python worker, database migrations, and hosted MCP server. [CI workflow](.github/workflows/ci.yml)

## Disclaimer

> **An educational hobby project**
>
> PL MCP is an independent MCP wrapper for pict.live, built for learning and interview preparation.
>
> Ask your AI chat for reported rounds, interview questions, or a source-linked prep plan. PL MCP brings the reports into the conversation so you can skip copying pages by hand.
>
> We own none of the interview data or original content. All credit goes to the owners and developers of pict.live and the contributors who posted their interview experiences. The content belongs to its original rights holders.
