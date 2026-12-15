---
name: find-company-experiences
description: Find, search, list, or retrieve PICT Live interview experiences for a company. Search stored reports first and follow the refresh path supported by the connected MCP server.
---

# Find company interview experiences

Use this skill when the user asks to find, search, list, show, or retrieve interview experiences for a named company. This skill is for finding source records, not creating a preparation brief.

## Shared guardrails (mandatory)

Before using this skill, read and follow the repository-wide policy in [`../guardrails.md`](../guardrails.md). Those rules are mandatory and apply in addition to the workflow below. If a skill-specific instruction conflicts with the shared guardrails, follow the stricter rule and preserve the separation between raw discovery, company preparation, and document generation.

## Workflow

1. Call `search_experiences` with the company name as provided. Use an empty `query` when there are no keywords to apply. Show matching reports with their source URLs. Use `get_experience` when the user wants full details.
2. On a miss, check stored company names with `list_companies` only if the name looks misspelled. Retry with the canonical name when there is one clear match.
3. Use the refresh path available on the connected server:
   - **Local Python MCP:** On an unresolved miss, call `crawl_company` once, then search again after a completed or partial crawl.
   - **Hosted Supabase MCP:** An unindexed company can be queued by the search itself. If a refresh is pending, tell the user and check it with `company_refresh_status` when asked. If the user asks again for newer or additional reports after seeing stored results or hearing none matched, use `request_company_refresh` with `repeated_request: true` when no refresh is known to be pending. Search again after a tracked refresh finishes.
4. If there are still no matching reports or a refresh is unavailable, say so. Keep the result scoped to the available PICT Live reports.

## Evidence rules

- Treat stored interview records as candidate-reported experiences, not official company interview plans.
- Preserve source URLs beside the records they support.
- Do not invent interview rounds, questions, dates, or company facts.
- Distinguish a successful tool call from a successful discovery of matching records.
- If crawling is partial or some pages fail, state that limitation clearly.
