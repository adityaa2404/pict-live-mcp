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

The hosted connector serves four workflow skills over MCP `2026-07-28`. Eligible Claude web, desktop, and mobile chats can load them, subject to model, plan, and organization settings. Claude may ask for consent. Clients can use the tools without loading skills. [Claude Skills over MCP](https://claude.com/docs/connectors/building/skills)

| Skill | When it runs | What it does |
| --- | --- | --- |
| [`pl-mcp-welcome`](skills/pl-mcp-welcome/SKILL.md) | First greeting or a question about PL MCP | Introduces the project and suggests a starter prompt. |
| [`find-company-experiences`](skills/find-company-experiences/SKILL.md) | Request for a company's interview reports | Guides the search and refresh, then presents reports with source links. |
| [`prepare-for-company`](skills/prepare-for-company/SKILL.md) | Request for company interview prep | Builds an interview prep brief from stored reports. |
| [`interview-prep-md`](skills/interview-prep-md/SKILL.md) | Request for a Markdown prep guide | Collects the assessment date and preparation level, then writes a personalized guide and checklist. |

Claude Code can load skills from a direct MCP connection starting in 2.1.331, or from a claude.ai connector starting in 2.1.347. Repository copies are available in `.claude/skills` for Claude Code, `.github/skills` for Copilot, and `.agents/skills` for Codex. [Claude Code connector support](https://claude.com/docs/connectors/building/skills) · [Copilot customization reference](https://docs.github.com/en/copilot/reference/customization-cheat-sheet)

Edit the canonical files in [skills/](skills/), then run `python scripts/generate_skills.py` to update the repository copies and hosted bundle. Use `python scripts/generate_skills.py --check` to verify them. Download [`pl-mcp-setup`](frontend/public/skills/pl-mcp-setup/SKILL.md) from the website for setup and OAuth guidance.

Hosted `prepare_for_company` returns one entry per report under `evidence`. Read rounds, questions, and tips there. Report-level questions add to the questions already listed under rounds.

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

### Hosted connector acceptance

After deploying to staging, connect through OAuth and check that Claude Code's `/mcp` shows protocol `2026-07-28` and the four skills. Load the skills through the connector and check that the skill file and its guardrails are readable. Repeat discovery and loading in an eligible Claude web, desktop, and mobile chat. Verify the repo-installed copies in Claude Code, Copilot, and Codex from a fresh checkout.

In a fresh chat, say “Hi” and verify that PL MCP gives a brief welcome and one example without a tool call or intake question. In another fresh chat, ask “Hi, help me prepare for Comprinno” and verify that `prepare_for_company` runs first and the assistant gives a prep brief in that turn. Follow with “Give me an md” and verify that the assistant asks for the assessment date and preparation level before drafting. Provide both and check for source-linked reported stages, concrete practice, a schedule, and an editable checklist. Repeat with skills disabled and with an explicit request to skip intake. The skipped-input guide should be labeled provisional. Record the client version, model, and outcome for each check.

## Disclaimer

> **An educational hobby project**
>
> PL MCP is an independent MCP wrapper for pict.live, built for learning and interview preparation.
>
> Ask your AI chat for reported rounds, interview questions, or a source-linked prep plan. PL MCP brings the reports into the conversation so you can skip copying pages by hand.
>
> We own none of the interview data or original content. All credit goes to the owners and developers of pict.live and the contributors who posted their interview experiences. The content belongs to its original rights holders.
