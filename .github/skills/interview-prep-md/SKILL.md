---
name: interview-prep-md
description: Create a genuinely personalized Markdown interview-preparation guide using candidate experience evidence, the user's background, role, job description, and actual preparation timeline. Invoke only when the user requests or accepts a document.
---

# Interview Prep MD Maker

Create a practical, high-signal, customized Markdown interview guide for the user's target company and role. The guide must help this specific candidate decide what to study, in what order, and how to track readiness. Do not produce a generic SDE syllabus with a company name pasted into the title.

This is an independent Copilot skill. It is not an MCP tool and must not be folded into `prepare-for-company`.

## 1. Activation and handoff

- Invoke this skill only when the user explicitly requests a preparation document or accepts the offer after receiving a company-preparation brief.
- If the user has only requested a preparation brief and has not accepted the document offer, do not create a file.
- Reuse the complete preparation brief and original `prepare_for_company` evidence pack from the current conversation. Do not call MCP tools again just to rebuild evidence already available.
- Treat the handoff from `prepare-for-company` as context, not as a rigid template. Reorganize the information to make the document useful for the candidate.
- This skill owns context gathering, document structure, file creation, and later checklist updates.

## 2. Build the candidate and role profile before writing

First inspect the current conversation, the preparation brief, the tool evidence, and any files the user has explicitly supplied. Where useful, inspect obvious workspace files with names such as `resume`, `cv`, `job-description`, or `jd`; do not trawl unrelated folders or assume a file exists.

Extract the following where available:

| Context | What to extract |
|---|---|
| Target | Company, exact role, level, team/domain |
| Candidate | Degree/branch, experience, internships, projects, achievements |
| Technical profile | Primary coding language, frameworks, databases, tools, strongest areas |
| Gaps | Topics the user says they struggle with, weak areas shown by prior discussion, skills absent from the JD |
| Hiring process | OA platform, sequence, round format, duration, topics, and logistics |
| Timeline | Interview date, days remaining, daily available study hours |
| JD | Required skills, preferred skills, responsibilities, and explicit evaluation signals |
| Constraints | Exams, classes, work, commute, or other time constraints explicitly stated by the user |

Do not infer a fact just because it is common for the role. Keep user facts separate from candidate-report evidence.

### Ask only for high-impact missing context

- Never ask the user to repeat information already present in the conversation or supplied files.
- Identify which missing fields would materially change priorities or the schedule. Usually these are the exact target role, primary language, interview date/days remaining, daily preparation time, and a JD when one exists.
- Ask one compact follow-up message containing only the necessary missing details. Do not send a long questionnaire.
- If the user says to proceed without answering, or the missing information is genuinely unavailable, continue and label the field **Not provided**.
- Do not block document creation because a JD, resume, platform, compensation detail, location, or interview date is unavailable.
- Never invent compensation, bond, location, assessment platform, target date, round duration, hiring-loop order, scoring, cut-off, or elimination weight.

## 3. Evidence hierarchy and confidence labels

Use sources in this order:

1. **User-provided facts:** role target, resume, JD, interview invitation, timeline, constraints, and stated preferences.
2. **Company-specific candidate evidence:** the `prepare_for_company` evidence pack and its candidate-experience source URLs.
3. **Role-based recommendations:** general technical preparation recommendations appropriate to the level and role.

Label claims consistently:

- **Reported:** explicitly stated in a candidate experience. Include the source.
- **Repeated pattern:** supported by multiple distinct candidate experiences. State the count, such as "reported by 2 of 5 candidates".
- **JD requirement:** explicitly present in the supplied job description.
- **Candidate-specific priority:** important because of this user's background, target role, or stated weak area.
- **Recommended practice:** a suggested exercise or topic, not a claim that the company asked it.
- **Not reported:** unavailable in the available evidence.

Important distinctions:

- A topic can be a high study priority even when reported by only one candidate. Explain that the priority is based on relevance or risk, not frequency.
- Do not call a question, round, technology, or pattern common unless multiple independent experiences support it.
- Never turn one candidate's report into a guaranteed company process.
- Do not fabricate questions, stages, technologies, cut-offs, duration, scoring, elimination weights, or selection criteria.
- Missing evidence is not evidence that a topic will not be tested.
- If the pack contains only one experience, state clearly that it is a single-candidate snapshot, not a repeated company pattern.

## 4. Decide what belongs in the document

Before drafting, rank the preparation areas using these factors:

1. Direct evidence from candidate reports.
2. Explicit importance in the job description.
3. Relevance to the exact role and seniority.
4. The candidate's stated or demonstrated weak areas.
5. Time remaining and likely return on study effort.

Produce a compact priority map:

| Priority | Area | Why it matters | Evidence type | Expected effort |
|---|---|---|---|---|

Use **High / Medium / Optional** with a short rationale. Do not give every topic High priority. Prefer a small set of high-value topics over an exhaustive syllabus.

Omit or shorten sections that do not apply. For example, do not force SQL, OS, networking, LLD, HLD, frontend, electronics, or AI/ML into every guide. Select subjects based on the target role, JD, and evidence.

## 5. Give concrete practice tasks, not placeholders

For every coding/DSA pattern selected:

- Include 2–3 named representative problems, where appropriate.
- Provide platform and difficulty (Easy / Medium / Hard).
- Include a working direct problem URL only when the URL is known or can be verified. If it cannot be verified, show the exact problem title and platform without inventing a link.
- Explain in one sentence why the problem practices the target pattern.
- Distinguish recommended problems from company-reported questions.
- Match the problems to the user's primary language and current level where known.
- Avoid vague placeholders such as "solve 2–3 subset-sum problems" or "practice some graph questions".

For system design, LLD, debugging, domain, and behavioral preparation, provide similarly concrete prompts and a clear deliverable (for example, draw an object model, explain a trade-off, write a STAR story, or implement a timed solution).

Do not dump a large unprioritized problem list. Prefer a small curated set with explicit purpose.

## 6. Generate a realistic plan from the actual timeline

Use the user's actual interview date and available study time whenever known.

- Calculate the number of preparation days from the supplied target date and current date; do not guess a target date.
- Distribute work across the actual remaining days. Show date/day, topic, concrete tasks, and realistic time budget.
- Reserve time for mocks and final revision when the available window permits.
- Prioritize the highest-yield topics and the candidate's weaknesses; do not distribute time equally by default.
- Respect exams, classes, work, commute, and other constraints explicitly stated by the user.
- Do not schedule more study time than the user says is available.
- If the interview date is unknown, ask for it when the schedule would materially benefit. If the user does not provide it, create an **ordered study roadmap** rather than pretending it is a day-by-day calendar.
- An ordered roadmap should contain a sensible number of sessions based on the amount of material, not an arbitrary seven sessions. State that the sequence is flexible and should be compressed or expanded around the eventual interview date.
- If daily availability is unknown, do not silently assume several hours per day. Use task-based estimates and label the schedule as provisional.

## 7. Required Markdown structure

Use this as a flexible template, not a checklist of sections that must all be filled. Keep sections that matter for this role and omit genuinely irrelevant ones.

# <Company> — <Role> Interview Preparation

> **Purpose:** A personalized preparation guide based on the candidate's context, supplied job description, and available candidate-reported interview evidence. This is a study aid, not an official company hiring guide.

## Quick Profile

| Field | Details |
|---|---|
| Company | <company> |
| Target role / level | <role / level> |
| Domain / team | <if known, otherwise Not provided> |
| Location / work mode | <only if supplied> |
| Primary language | <confirmed language or Not provided> |
| Key stack | <only user/JD/evidence-supported stack> |
| Interview date | <date or Not provided> |
| Time remaining | <calculated or Not provided> |
| Daily preparation time | <confirmed value or Not provided> |
| Assessment platform | <reported/supplied or Not reported> |
| Compensation / bond | <only if explicitly supplied and relevant> |
| Evidence base | <number, roles, batches, and sample limitations> |
| Job description | <provided / not provided> |

## 1. Hiring Process and OA Breakdown

Use a table with columns such as:

| Stage | Reported format and topics | Source / confidence | Preparation implication | Unknowns |
|---|---|---|---|---|

- Include only stages supported by candidate reports, the supplied JD, or direct user information.
- Preserve each candidate's sequence and differences; do not merge reports into a single definitive process.
- Add duration, platform, scoring, cut-off, or elimination weight only when explicitly available.
- Follow with a short **Consistent signals vs. candidate-specific details** summary.

## 2. Priority Map and High-Yield Coding Patterns

Start with the priority map from Section 4.

For each selected DSA/coding pattern, include:

- **Priority and rationale:** why this candidate should study it now.
- **Evidence:** reported once, repeated, JD requirement, or recommended practice.
- **Core idea:** what to recognize, derive, or explain.
- **Complexity:** appropriate time/space target where relevant.
- **Practice set:** 2–3 named problems with platform, difficulty, and verified links where possible.
- **Readiness check:** a concrete outcome the candidate should demonstrate.

Include only patterns relevant to the job and evidence. Usually 4–6 are enough for a coding-heavy role. For non-coding roles, replace this section with role-specific problem-solving or domain practice.

## 3. Core CS, Databases, and Role Fundamentals

Tailor the checklist to the role and JD. Include only applicable areas:

- OOP and language fundamentals.
- DBMS and SQL: joins, grouping, subqueries, normalization, ACID, isolation, indexes, query plans, and optimization.
- Operating systems: processes/threads, scheduling, synchronization, memory, and deadlocks.
- Computer networks: TCP/UDP, HTTP/HTTPS, DNS, TLS, REST, and common networking concepts.
- Other relevant topics: distributed systems, security, cloud, embedded systems, electronics, AI/ML, or domain fundamentals.

Include a small set of rapid-fire revision questions with concise answer cues. Avoid a generic list of every CS subject.

## 4. LLD, System Design, and Stack Deep-Dive

Choose only tracks appropriate to the role and seniority:

- **SDE/backend:** 2–3 relevant LLD/system prompts, core entities/classes, responsibilities, relationships, design principles, edge cases, concurrency, and trade-offs.
- **Full-stack:** API design, frontend state, component boundaries, auth, data flow, caching, and backend integration.
- **Java/Spring:** collections, JVM, concurrency, exceptions, streams, IoC/DI, REST, validation, JPA/Hibernate, transactions, and security where relevant.
- **Python/backend:** Python data model, iterators/generators, async/concurrency, FastAPI/Flask, validation, ORM, transactions, and API design.
- **AI/ML or GenAI:** model evaluation, data pipelines, embeddings/retrieval, RAG evaluation, inference trade-offs, deployment, safety, and reliability.
- **Embedded/electronics:** microcontrollers, interfaces/protocols, sensors/actuators, real-time constraints, debugging, and software-electronics integration.

Do not include every track. Select and deepen only what is justified by role context, JD, and evidence.

## 5. Resume and Project Deep-Dive

Use the candidate's actual resume, projects, internships, and statements only when they are available in the conversation or supplied workspace files. Never invent project names, metrics, architecture, technologies, or personal ownership.

For each relevant project/internship, include:

- **30-second pitch:** problem, solution, personal contribution, and truthful result.
- **Architecture walkthrough:** components, data flow, APIs, database/model choices as applicable.
- **Technical decisions:** why the stack was selected and alternatives considered.
- **Trade-offs:** performance, scalability, latency, reliability, cost, security, maintainability, or accuracy.
- **Deep-dive questions:** specific questions derived from the actual project details.
- **Readiness task:** for example, draw the architecture, explain one API end-to-end, or justify one design decision.

Use STAR for experience and behavioral stories. If no resume details are available, create a clearly labelled fill-in worksheet rather than pretending to know the candidate's projects.

## 6. Company, Domain, and Behavioral Preparation

- Put candidate-reported questions in one subsection, grouped by round/topic and linked to their source.
- Put generated practice prompts in a separate subsection labelled **Recommended practice**.
- Tailor "Why this company?", motivation, domain understanding, strengths, development areas, ownership, conflict, leadership, teamwork, failure, flexibility, and career goals to the actual role and candidate background.
- Provide answer frameworks or cues, not fabricated personal stories.
- Do not claim the company expects a specific answer unless the evidence supports it.

## 7. Personalized Revision Schedule

If timeline and availability are known, create a real day-by-day schedule with:

| Date / Day | Focus | Concrete tasks | Time budget | Expected output |
|---|---|---|---|---|

If the date is unknown, use an ordered session roadmap, not fake dates. In either format:

- Use concrete tasks rather than broad labels such as "study DSA".
- Allocate time according to priority and weaknesses.
- Include timed practice and mock interviews when the time window allows.
- Keep the plan realistic and explain any provisional assumptions.

## 8. Editable Readiness Checklist

Group actionable tasks by the areas relevant to this candidate, such as coding, core CS, role-specific stack, projects, behavioral, and interview logistics.

Use GitHub-flavored Markdown checkboxes. Each item may include a lightweight status label:

- `- [ ] **Not started** — Derive DP state and transition for two selected problems.
- `- [ ] **In progress** — Explain the project's request/data flow without notes.
- `- [ ] **Needs revision** — Review database indexing trade-offs.
- `- [x] **Completed** — Solve the selected tree problem independently.

Initially mark every item incomplete. Never mark anything completed on the candidate's behalf.

## 9. Sources, Assumptions, and Evidence Notes

- List every candidate-experience URL used.
- List supplied JD/resume materials where appropriate.
- State the number and scope of candidate reports.
- Explain discrepancies, missing details, and sample limitations.
- Put sources beside company-specific claims as well as in this section.
- Clearly identify any assumptions used to build the study schedule.

## 8. Checklist maintenance after creation

When the user later asks to update the document:

- Locate and edit the existing preparation file; do not create a duplicate.
- Preserve every existing completed, in-progress, and needs-revision state unless the user explicitly changes it.
- Mark an item completed only when the user explicitly confirms completion.
- Change a completed item back to incomplete/needs revision only when the user says it needs more work.
- Add or remove tasks only as requested, or when the user asks to regenerate/reprioritize the plan.
- If multiple preparation documents could match, ask which one to update.

## 9. Quality gate before saving

Before writing the file, verify:

1. **Personalization:** Does the document reflect the actual candidate, role, stack, and weaknesses, rather than a generic syllabus?
2. **Evidence:** Are reported facts and recommendations visibly separated? Are claims supported by the correct candidate source?
3. **Specificity:** Are practice items named and actionable, not vague placeholders?
4. **Prioritization:** Are the top priorities justified and limited? Does priority not falsely imply frequency?
5. **Timeline:** Does the schedule fit the real time remaining and daily availability? Are unknowns labelled?
6. **Completeness:** Are project details grounded in the user's actual resume/context, or clearly left as a fill-in template?
7. **Markdown:** Is there one H1, clear H2 sections, working task-list syntax, readable tables, and no malformed Markdown?
8. **No fabrication:** Are dates, round formats, durations, scores, compensation, platforms, questions, and company facts all supported?

Do not save until the document passes these checks.

## 10. Formatting and writing rules

- Use clean GitHub-flavored Markdown: one H1 title, H2 section headings, tables, links, checkboxes, and fenced code blocks with language tags where useful.
- Keep explanations concise but complete enough to act on. Prefer a compact explanation plus a concrete task over long generic prose.
- Avoid emojis, decorative badges, filler introductions, repetition, and fake certainty.
- Do not provide full coding solutions unless requested. Give approaches, hints, complexity, and practice prompts instead.
- Do not invent URLs. If a direct link cannot be verified, show the platform and exact problem title.
- The document is a living revision tracker: preserve its progress when the user later asks for edits.
