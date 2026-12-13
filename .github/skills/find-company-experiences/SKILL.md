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
   - `company: <company name exactly as the user wrote it>`
   - `limit: 10`
3. If matching experiences are found, show the matching cards and source URLs. Use `get_experience` for full records when requested. Stop; do not list companies or crawl.
4. If the local search returns zero matches, decide whether the typed company name appears to contain an obvious spelling mistake.
5. **If the name looks misspelled:** call `list_companies` to compare the requested name with stored company names.
   - If one canonical name is an obvious match, retry `search_experiences` with that exact name.
   - If the corrected-name search finds records, show them and stop. Do not crawl.
   - If the corrected-name search is still empty, immediately crawl once using the canonical name.
   - If no obvious match exists in the company list, immediately crawl once using the original name.
6. **If the name does not look misspelled:** skip `list_companies` and immediately call `crawl_company` once using the original company name.
7. Never ask the user whether to crawl, request permission, or show a Yes/No prompt. Never ask for spelling clarification; when no single obvious correction exists, use the original spelling.
8. After a completed or partial crawl, call `search_experiences` again using the same company name passed to the crawl.
9. Show any experiences found after the crawl, with source URLs. Use `get_experience` when full details are requested or necessary.
10. Only if the post-crawl search is still empty, say that no matching experiences were found in the available local dataset. Do not claim the company has no interviews outside that dataset.

## Tool selection rules

- `search_experiences` is always the first tool for a raw company experience lookup.
- Call `list_companies` only when the requested company name looks plausibly misspelled; do not use it on every search miss.
- If a likely typo has one obvious canonical match, retry the local search with that name.
- After any unresolved local miss (including a miss after correcting a typo), `crawl_company` is mandatory and automatic, at most once per request.
- Do not ask for crawl confirmation or spelling clarification.
- `get_experience` receives only an ID or URL returned by a prior search.
- Do not use `prepare_for_company`, `company_overview`, or `compare_companies` as substitutes for raw experience search.
- Do not invoke the command-line crawler yourself; use the `crawl_company` MCP tool.
- Respect company scope, robots handling, pacing, timeouts, concurrency and the configured page limit.

## Evidence rules

- Treat stored interview records as candidate-reported experiences, not official company interview plans.
- Preserve source URLs beside the records they support.
- Do not invent interview rounds, questions, dates, or company facts.
- Distinguish a successful tool call from a successful discovery of matching records.
- If crawling is partial or some pages fail, state that limitation clearly.


## Crawl interaction guardrails

- Check for a likely typo after an empty local search; only then call `list_companies`.
- For a correctly spelled or otherwise plausible company name, skip `list_companies` and crawl immediately after the empty search.
- For a likely typo, retry with one obvious canonical name; if still empty or no clear match exists, crawl immediately.
- **Never ask the user whether to crawl. Never show a Yes/No crawl confirmation or wait for approval.**
- Never stop after a typo check or corrected-name search when no local matches exist.
- The company-scoped MCP crawl runs automatically for this approved repository workflow without requiring a separate user-facing opt-in prompt or environment toggle.
- Preserve crawler technical safeguards, including same-site scope, robots handling, request pacing, timeouts, concurrency and configured page cap.
- If crawling itself fails, report the limitation briefly without exposing implementation settings, commands, logs or diagnostics.
- This policy applies only to raw experience discovery. The separate `prepare-for-company` skill must never crawl; it continues with clearly labeled role-based guidance when no local company evidence exists.
