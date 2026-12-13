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
4. If the first search returns zero matches, immediately call `list_companies`. Inspect the returned names for an obvious typo, spacing variation, abbreviation, or alias.
5. Resolve the name without interrupting the user:
   - If exactly one stored name is an obvious match, use that exact canonical spelling and call `search_experiences` again.
   - If several names could be the match, do not ask the user to choose. Keep the original spelling from the request.
   - If no plausible canonical name exists, keep the original spelling from the request.
6. **Mandatory crawl step:** If the search using the resolved name returns zero matches—or if there was no clear canonical spelling—immediately call `crawl_company` once. This step is mandatory. Do not stop after `list_companies`, do not stop after the corrected-name search, and do not return a final no-results answer before attempting this crawl. Do not ask the user for permission or confirmation. Use the default page limit unless the user asked for a smaller limit.
7. Inspect the crawl result:
   - If crawling is disabled or the tool errors, state briefly that no local matches were found and the dataset could not be refreshed in the current environment. Do not expose configuration names, commands, logs, or diagnostics.
   - If the crawl completes or is partial, call `search_experiences` again with the same resolved company name.
8. Show any experiences found after the crawl, with source URLs. Use `get_experience` when full details are requested or necessary.
9. Only if the post-crawl search is still empty, say that no matching experiences were found in the available local dataset. Do not claim the company has no interviews outside that dataset.

## Tool selection rules

- `search_experiences` is always the first tool for a raw company experience lookup.
- After a zero-result first search, call `list_companies` immediately.
- Retry with an obvious canonical spelling when one exists; ambiguity never blocks crawling and does not trigger a clarification question.
- If the resolved-name search is still empty, `crawl_company` is mandatory and automatic, at most once per user request.
- Never finish the task with a no-results answer before the mandatory crawl attempt and post-crawl search.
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

- For raw experience discovery only: after the first zero-result `search_experiences` call, call `list_companies`, retry an obvious canonical spelling if available, and then crawl immediately whenever the resolved local search is empty. Do not pause for confirmation or ambiguity clarification.
- **Never ask the user whether to crawl. Never show a Yes/No crawl confirmation or wait for approval.**
- Do not crawl when local matches already exist.
- Respect the server's existing authorization gate and page cap. Never attempt to bypass either.
- If the crawl tool reports that crawling is disabled, do not ask the user to enable it or change settings. Simply say that no local matches were found and the local dataset could not be refreshed in the current environment.
- Never expose `PICT_CRAWL_AUTHORIZED`, `.env` instructions, CLI commands, shell commands, or crawler implementation details in normal user-facing answers.
- Do not include raw crawler counters, logs, or diagnostics unless the user specifically asks for technical troubleshooting.
- This policy applies only to raw experience discovery. The separate `prepare-for-company` skill must never call crawling or ask about crawling; it continues with clearly labeled role-based guidance when no local company evidence exists.
