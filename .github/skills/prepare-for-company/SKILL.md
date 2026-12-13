---
name: prepare-for-company
description: Build a source-grounded PICT interview preparation brief and preparation plan from stored company experiences; not for raw experience search or listing.
---

# PICT company interview preparation

Use this skill only when a user asks to prepare for a company interview, create a preparation plan, or synthesize stored interview evidence into a preparation brief. Do not use it for ordinary requests to find, search, list, show, or retrieve raw interview experiences; use the find-company-experiences skill for those requests.

## Workflow

1. For a direct preparation request, call `prepare_for_company` first. Pass the company and any role or focus the user supplied. Do not ask the user to repeat information already present in the conversation.
2. Check the returned `status`.
   - If it is `not_found`, say that no local interview evidence was found. Show the returned `next_step` as an optional way to refresh the local database. Do not claim the company has no interviews or start a crawl yourself.
   - If it is `ok`, use the returned `evidence` entries as the source of truth for interview-by-interview details. Use the aggregated fields to identify patterns across those entries.
3. Write the brief in a useful order: evidence coverage, observed rounds, recurring question themes, technologies, preparation priorities, and source links.
4. Distinguish repeated patterns from one-off reports. Use `technology_frequency` as a count of distinct experiences, not raw mentions. Do not describe a question as frequently asked unless the evidence supports that claim.
5. Attach source URLs to the claims they support. The evidence is candidate-reported experience, not an official company interview plan or a guarantee of future questions.
6. After presenting the complete preparation brief, ask the user exactly once:
   **"Would you like me to create an MD file with an editable preparation checklist?"**
   - Do not create a file, draft the full Markdown document, or invoke the Markdown skill before the user explicitly agrees.
   - If the user says yes, use the `create-preparation-md` skill. The local Copilot workspace creates the file; this MCP server does not write files.
   - If the user says no, do not create a file. Continue normally.
   - Do not ask this question again for the same preparation brief after the user has answered.

## Choosing the right tool

- Use `prepare_for_company` for a complete preparation request. It returns a bounded, source-linked evidence pack and does not call an LLM or access the network.
- Use `search_experiences` for a targeted lookup by keywords, company, role family, or batch. Search results are compact cards.
- Use `get_experience` with exactly one returned experience id or source URL when full details are needed.
- Use `list_companies` to discover which companies have local records after a search miss.
- Use `company_overview` for aggregate company trends. Its `experience_count` is the total stored count, while its aggregates analyze at most the 50 most recent records. State this scope when it matters.
- Use `compare_companies` for side-by-side technology and interview-data comparisons. Each company overview reports its sample scope.
- Use `data_status` only for questions about the local database or crawl status, not as interview evidence.

## Evidence and writing rules

- Keep rounds and questions associated with their own interview when using the `evidence` array. Do not merge questions from different rounds and then imply they came from the same interview.
- The top-level `rounds`, `questions`, and `tips` fields are deduplicated aggregates. Their `source_urls` identify every supplied experience supporting that item.
- Mention the number of experiences included. The preparation pack includes at most eight distinct interviews.
- Use only returned facts. Do not invent company details, question wording, interview rounds, selection criteria, dates, or likely outcomes.
- Separate candidate-reported questions from additional suggested practice questions. Clearly label any generated plan or study advice as a suggestion, not as something candidates reported.
- Missing evidence is not evidence that a topic will not be asked.
- Do not infer a candidate's personal details. Do not claim that PICT experiences are verified by the employer.
- If the evidence is thin, old, or limited to one interview, say so plainly instead of overstating a trend.
