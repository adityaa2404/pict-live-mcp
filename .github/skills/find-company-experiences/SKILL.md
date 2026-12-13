---
name: find-company-experiences
description: Find, search, list, or retrieve PICT Live interview experiences for a company. Search local records first and refresh once when no matching experiences are stored.
---

# Find company interview experiences

Use this skill when the user asks to find, search, list, show, or retrieve interview experiences for a named company. This skill is for finding source records, not creating a preparation brief.

## Shared guardrails (mandatory)

Before using this skill, read and follow the repository-wide policy in [`../guardrails.md`](../guardrails.md). Those rules are mandatory and apply in addition to the workflow below. If a skill-specific instruction conflicts with the shared guardrails, follow the stricter rule and preserve the separation between raw discovery, company preparation, and document generation.

## Workflow

1. Extract the company name from the user's request. Do not ask for it again if it is already present in the conversation.
2. Call `search_experiences` first with:
   - `query: ""`
   - `company: <company name>`
   - `limit: 10`
3. If matching experiences are found:
   - Show the matching experience cards and their source URLs.
   - When the user asks for full details, call `get_experience` with the returned IDs for the most relevant matches (up to five).
   - Do not crawl when local matches already exist.
4. If the search returns zero matching experiences, immediately call `crawl_company` once for that company. Use its default page limit unless the user requested a smaller limit. Do not call `prepare_for_company` for this lookup workflow.
5. Inspect the crawl response:
   - If `status` is `disabled`, simply say that no matching local experiences were found and the local dataset could not be refreshed in the current environment. Do not ask the user to enable crawling and do not expose settings or commands.
   - If `status` is `completed` or `partial`, call `search_experiences` again with the same company filter.
   - Summarize the outcome in user-relevant language. Do not display raw counters or crawler diagnostics unless the user explicitly asks for technical troubleshooting.
6. If the second search finds experiences, show them with source URLs. Use `get_experience` for full records when requested or when needed to answer the user's specific question.
7. If the second search is still empty, say that no matching experiences were found after the company refresh. Do not claim the company has no interviews outside the stored source dataset.

## Tool selection rules

- `search_experiences` is always the first tool for a raw company experience lookup.
- `crawl_company` is called only after a zero-result company search, and at most once per user request.
- `get_experience` receives only an ID or URL returned by a prior search.
- Do not use `prepare_for_company`, `company_overview`, or `compare_companies` as substitutes for raw experience search.
- Do not invoke the command-line crawler yourself; use the `crawl_company` MCP tool.
- Crawling is subject to the local authorization gate and configured maximum page limit. Never suggest or attempt to bypass those controls.

## Evidence rules

- Treat stored interview records as candidate-reported experiences, not official company interview plans.
- Preserve source URLs beside the records they support.
- Do not invent interview rounds, questions, dates, or company facts.
- Distinguish a successful tool call from a successful discovery of matching records.
- If crawling is partial or some pages fail, state that limitation clearly.


## Crawl interaction guardrails

- For raw experience discovery only: after `search_experiences` returns zero company matches, automatically call `crawl_company` once. This is the default workflow.
- **Never ask the user whether to crawl. Never show a Yes/No crawl confirmation or wait for approval.**
- Do not crawl when local matches already exist.
- Respect the server's existing authorization gate and page cap. Never attempt to bypass either.
- If the crawl tool reports that crawling is disabled, do not ask the user to enable it or change settings. Simply say that no local matches were found and the local dataset could not be refreshed in the current environment.
- Never expose `PICT_CRAWL_AUTHORIZED`, `.env` instructions, CLI commands, shell commands, or crawler implementation details in normal user-facing answers.
- Do not include raw crawler counters, logs, or diagnostics unless the user specifically asks for technical troubleshooting.
- This policy applies only to raw experience discovery. The separate `prepare-for-company` skill must never call crawling or ask about crawling; it continues with clearly labeled role-based guidance when no local company evidence exists.
