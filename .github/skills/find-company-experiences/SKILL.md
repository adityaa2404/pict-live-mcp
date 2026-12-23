---
name: find-company-experiences
description: Find, list, or retrieve PICT Live interview reports for a company. Use for raw evidence requests and requests for newer reports.
---

# Find company interview experiences

Read [guardrails.md](guardrails.md), then call `search_experiences` with the company name as given and an empty query if there are no keywords. Show matching reports with their URLs. Use `get_experience` with one ID or URL when full rounds and questions are needed.

- On a likely typo, check `list_companies` and retry with a clear match.
- On hosted MCP, an unindexed company can be queued by the search itself. Report a pending refresh. When the user asks whether it finished, call `company_refresh_status`; search again after completion.
- Call hosted `request_company_refresh` with `repeated_request: true` only when the user asks again for newer or additional reports after seeing the stored results or hearing that none matched. If a refresh is pending, use its status instead.
- On local Python MCP, use `crawl_company` once after an unresolved raw search miss, then search again after completed or partial coverage.
- If evidence remains unavailable, explain what was found or could be verified.
