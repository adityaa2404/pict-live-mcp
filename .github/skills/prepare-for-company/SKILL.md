---
name: prepare-for-company
description: Build a source-grounded PICT interview preparation brief and preparation plan from stored company experiences; not for raw experience search or listing.
---

# PICT company interview preparation

Use this skill when the user asks to prepare for a company interview, create a preparation plan, or synthesize stored interview evidence into a preparation brief. Do not use it for ordinary requests to find, search, list, show, or retrieve raw interview experiences; use the find-company-experiences skill for those requests.

## Workflow

1. For a direct preparation request, call `prepare_for_company` first. Pass the company and any role or focus the user supplied. Do not ask the user to repeat information already present in the conversation.
2. Check the returned `status`.
   - If it is `not_found`, state clearly that no local candidate-reported interview evidence is available for this company. **Do not call `crawl_company`, do not offer a database refresh, and do not ask the user to approve crawling in this preparation flow.** Do not show CLI commands or a crawl action. Continue with a concise preparation brief based only on the user's stated target role and clearly labeled general role-based recommendations. Do not invent company-specific rounds, questions, technologies, or hiring practices. If the role is not known, keep recommendations role-agnostic rather than interrupting this flow to ask for a role just to run a crawl.
   - If it is `ok`, use the returned `evidence` entries as the source of truth for interview-by-interview details. Use aggregated fields to identify patterns across those entries.
3. Write the preparation brief in a useful order: evidence coverage, observed hiring stages (only when reported), round-by-round details (only when reported), question themes, technologies, preparation priorities, and source links. When status is `not_found`, make the lack of company-specific evidence prominent and keep the rest explicitly labeled as general preparation advice.
4. Keep each candidate's rounds and questions associated with that candidate's experience. Do not merge details across candidates in a way that implies they came from the same interview.
5. Distinguish repeated patterns from one-off reports. Use `technology_frequency` as a count of distinct experiences, not raw mentions. Do not describe a question or stage as common unless the evidence supports that claim.
6. Separate three categories clearly:
   - **Candidate-reported evidence:** details explicitly present in the returned records.
   - **Patterns across reports:** themes supported by more than one distinct experience.
   - **Preparation suggestions:** your own recommendations based on the evidence and the user's stated role or goals.
7. Attach source URLs to the claims they support. Explain that the records are candidate-reported experiences, not an official company interview plan or a guarantee of future questions.
8. After the complete brief, offer the optional document as a separate next step:
   **"Would you like me to create a customized Markdown interview-preparation guide with an editable checklist?"**
   - Ask this only when the user has not already requested a Markdown/document export or answered this offer for the current preparation brief.
   - Do not create or draft the document in this skill.
   - If the user says yes, invoke the independent `interview-prep-md` skill. Pass it the company, role/focus, the complete preparation brief, the original `prepare_for_company` evidence pack, and relevant context already supplied in the conversation.
   - If the user says no, do not invoke the document skill.
   - The `interview-prep-md` skill owns any further context gathering, document structure, file creation, and later checklist maintenance. It is not a subroutine or MCP tool of this preparation skill.

## Choosing the right MCP tool

- Use `prepare_for_company` for a complete preparation request. It returns a bounded, source-linked evidence pack and does not call an LLM or access the network. A `not_found` result is not a crawl request; only the separate raw-search skill may initiate a company refresh after an empty `search_experiences` result.
- Use `search_experiences` for a targeted lookup by keywords, company, role family, or batch. Search results are compact cards.
- Use `get_experience` with exactly one returned experience id or source URL when full details are needed.
- Use `list_companies` to discover which companies have local records after a search miss.
- Use `company_overview` for aggregate company trends. Its `experience_count` is the total stored count, while its aggregates analyze at most the 50 most recent records. State this scope when it matters.
- Use `compare_companies` for side-by-side technology and interview-data comparisons. Each company overview reports its sample scope.
- Use `data_status` only for questions about the local database or crawl status, not as interview evidence.

## Evidence and writing rules

- Keep rounds and questions associated with their own interview when using the `evidence` array.
- The top-level `rounds`, `questions`, and `tips` fields are deduplicated aggregates. Their `source_urls` identify every supplied experience supporting that item.
- Mention the number of experiences included. The preparation pack includes at most eight distinct interviews.
- Use only returned facts for claims about company-specific interview stages, questions, technologies, selection criteria, dates, or outcomes.
- Do not invent company facts, question wording, interview rounds, selection criteria, dates, or likely outcomes.
- Missing evidence is not evidence that a topic will not be asked.
- Do not infer candidate personal details. Do not claim that PICT experiences are verified by the employer.
- If evidence is thin, old, or limited to one interview, say so plainly instead of overstating a trend.
- A preparation plan may go beyond reported facts, but label it as a suggested plan and explain the basis for prioritization.
