---
name: interview-prep-md
description: Create a customized, high-signal Markdown technical interview preparation guide using company interview evidence, the user's role and stack, a job description, and their available preparation time. Invoke only after the user requests or accepts a document.
---

# Interview Prep MD Maker

Create a practical, customized Markdown interview guide for the user's target company and role. This is an independent document-generation skill. It is not an MCP tool and must not be folded into the `prepare-for-company` skill.

## 1. Activation and context gathering

### Activation rule

- Invoke this skill only when the user explicitly asks for a preparation document or accepts the offer to create one after receiving a company-preparation brief.
- If the user only asked for a company-preparation brief and has not accepted the document offer, do not create a file.
- Reuse the current conversation, the completed preparation brief, and the original `prepare_for_company` evidence pack. Do not repeat retrieval or ask the user to provide facts already available.

### Build a context profile

Extract what is already known:

- **Company and target role:** company, role title, level, team/domain if known.
- **Candidate background:** branch/degree, experience level, projects, internships, resume details, and strengths or weak areas explicitly shared by the user.
- **Language and stack:** primary programming language, frameworks, databases, tools, and role-specific technologies.
- **Hiring process:** OA platform, round sequence, format, duration, and assessment topics when supported by the evidence pack, job description, or user-provided information.
- **Preparation window:** target interview date, days remaining, and realistic daily study time.
- **Job description:** responsibilities, required skills, preferred skills, and explicit evaluation areas.
- **Constraints:** exams, classes, work, commute, or other time limitations only when stated by the user and relevant to scheduling.

### Ask only for material missing information

- First inspect the conversation and preparation brief. Never ask the user to repeat known details.
- Ask for missing information only when it materially changes the document. The most useful missing details are usually the target role, job description, interview date/days remaining, or available preparation time.
- Ask one concise follow-up message, grouping only the genuinely necessary missing details. Do not turn this into a long questionnaire.
- If the user does not have a JD or exact interview date, proceed with the available evidence and mark those fields as **Not provided**. Do not block useful document creation.
- Never invent compensation, location, assessment platform, target date, round duration, hiring-loop order, or elimination weight.

## 2. Evidence hierarchy and confidence labels

Use information in this order:

1. **User-provided facts:** current role target, resume, JD, interview invitation, timeline, preferences, and constraints.
2. **Company-specific candidate evidence:** the `prepare_for_company` pack and linked interview experiences.
3. **General preparation recommendations:** your own role-based guidance and curated practice suggestions.

Make the distinction visible in the document:

- **Reported:** explicitly stated in one or more candidate experiences.
- **Repeated pattern:** supported by multiple distinct candidate experiences. State the count where possible.
- **JD requirement:** explicitly required or preferred in the supplied job description.
- **Recommended practice:** suggested by you; not a claim about what the company asked.
- **Unknown / not reported:** unavailable in the sources.

Never convert a single candidate's report into a guaranteed company process. Do not fabricate questions, stages, technologies, cut-offs, duration, elimination weights, or selection criteria. When a value is unavailable, write **Not reported** or omit the field; do not estimate it.

## 3. File naming and creation

- Create a Markdown file in the current workspace, preferably in `interview-prep/`.
- Use a filesystem-safe filename: `<company>-<role>-prep.md`, lowercased and hyphenated. If the role is unknown, use `<company>-interview-prep.md`.
- Do not overwrite an existing file. Add a numeric suffix such as `-2`, unless the user explicitly asks to update a particular existing document.
- Use relative links for workspace files where appropriate and normal source URLs for candidate experiences.
- After creating the file, report the exact workspace-relative path.

## 4. Required document structure

Use the sections below as the default template. Omit a section only when it is genuinely irrelevant to the role. For sections with no evidence, retain a brief **Not reported** note when the absence itself helps set expectations.

# <Company> — <Role> Interview Preparation

> **Purpose:** Customized preparation guide based on the supplied role context, job description, and available candidate-reported interview evidence. This is a study aid, not an official company hiring guide.

## Quick Profile

| Field | Details |
|---|---|
| Company | <company> |
| Target role / level | <role / level or Not provided> |
| Domain / team | <if known> |
| Location / work mode | <if provided> |
| Primary language | <language or To confirm> |
| Key stack | <stack grounded in JD/user context> |
| Interview / target date | <date or Not provided> |
| Time remaining | <days or Not provided> |
| Daily preparation time | <hours or Not provided> |
| Assessment platform | <if reported or supplied> |
| Evidence base | <N candidate experiences; roles/batches if available> |
| JD | <provided / not provided> |

## 1. Hiring Process and OA Breakdown

Provide a table with columns such as:

| Stage | Reported format and topics | Evidence / source | What to prepare | Unknowns |
|---|---|---|---|---|

- Include only stages supported by candidate reports, the supplied JD, or direct user information.
- Preserve differences between candidates; do not force all reports into one linear process.
- Add duration, platform, scoring, cut-off, or elimination weight only when explicitly available.
- When sequence differs across reports, say so.
- Follow with a compact **What is consistent vs. what varies** summary.

## 2. High-Yield DSA and Coding Patterns

Include this section for software, backend, full-stack, and coding-heavy roles. Adapt the number of patterns to the evidence and preparation window; usually prioritize 4–6 rather than listing everything.

For each pattern, include:

- **Priority:** High / Medium / Optional, with a brief reason based on reported topics, JD requirements, or role relevance.
- **Core idea:** what the user should be able to recognize and explain.
- **Expected complexity:** appropriate time and space complexity targets, where relevant.
- **Practice set:** 2–3 representative problems with platform and difficulty labels.
- **Readiness check:** a concrete ability the user should demonstrate.

Separate reported algorithm topics from recommended practice problems. Do not claim that a recommended LeetCode problem was asked by the company. Prefer problems that match the user's stated language and skill level. Do not overload the guide with an unprioritized problem dump.

For non-coding roles, replace this section with the relevant technical problem-solving or domain-practice section.

## 3. Core CS Fundamentals, Databases, and SQL

Tailor to the role and JD. For software/backend roles, include a checklist across applicable areas:

- **OOP and language fundamentals**
- **DBMS and SQL:** joins, grouping, subqueries, normalization, transactions/ACID, indexes, query plans, and query optimization where relevant
- **Operating systems:** processes vs. threads, scheduling, synchronization, memory, and deadlocks
- **Computer networks:** HTTP/HTTPS, TCP/UDP, DNS, TLS, REST, and common networking fundamentals
- **Other role-specific fundamentals:** for example, distributed systems, security, cloud, embedded systems, or electronics when supported by the role/JD/evidence

Include 3–5 rapid-fire revision questions with concise answer cues. Keep full explanations out unless the user requests them. Do not include irrelevant subjects merely to fill the template.

## 4. LLD, System Design, and Stack Deep-Dive

Choose the subsection appropriate to the target role:

- **SDE/backend:** 2–3 relevant LLD prompts (for example, LRU Cache, Parking Lot, Rate Limiter) with core entities/classes, responsibilities, relationships, design principles/patterns, and important edge cases. Add system-design topics only when appropriate for the seniority.
- **Full-stack:** API design, frontend state, component boundaries, authentication/authorization, data flow, caching, and backend integration as relevant.
- **Java/Spring:** collections, JVM basics, concurrency, exceptions, streams, Spring IoC/DI, REST controllers, validation, JPA/Hibernate, transactions, and security as relevant to the JD.
- **Python/backend:** Python data model, iterators/generators, async/concurrency, FastAPI/Flask, validation, ORM, database transactions, and API design as relevant.
- **AI/ML or GenAI:** model/evaluation fundamentals, data pipeline, embeddings/retrieval, RAG evaluation, inference trade-offs, deployment, and safety/reliability where relevant.
- **Embedded/electronics:** microcontrollers, interfaces/protocols, sensors/actuators, real-time constraints, debugging, and software-electronics integration as relevant.

Do not include every stack track. Select only the one(s) justified by the role and JD.

## 5. Resume and Project Deep-Dive

Use the user's actual resume, projects, internships, and prior statements only when available in the conversation or supplied files. Do not invent project details.

For each relevant project or internship, prepare:

- **30-second pitch:** problem, solution, contribution, result.
- **Architecture walkthrough:** components, data flow, API/database/model choices as applicable.
- **Technical decisions:** why the stack was selected and what alternatives were considered.
- **Trade-offs and limitations:** scalability, latency, reliability, cost, security, maintainability, or accuracy as applicable.
- **Ownership questions:** what the user personally implemented, debugged, measured, or learned.
- **Likely follow-ups:** clearly label as recommended practice questions, not reported company questions.

Use STAR (Situation, Task, Action, Result) for experience and behavioral stories. If no resume or project details are available, provide a fill-in template instead of fabricating a pitch.

## 6. Company, Domain, and Behavioral Preparation

Include questions explicitly reported in candidate experiences, grouped by round/topic and linked to their sources. Then add a separate set of suggested practice prompts tailored to the role and supplied context.

Cover relevant areas such as:

- Why this company and why this role?
- Motivation for the domain and understanding of the role.
- Strengths, development areas, ownership, conflict, leadership, teamwork, and failure.
- Flexibility, work location, relocation, and cross-functional work only when relevant or reported.
- Five-year direction and career goals.

Provide answer frameworks or concise answer cues, not fabricated personal stories. Use the user's real background where available; otherwise leave prompts for the user to fill in.

## 7. Day-by-Day Revision Plan

Create a realistic schedule using the actual time remaining and daily availability.

- Prioritize high-yield topics and the user's known weak areas.
- Allocate time for coding practice, core subjects, role-specific deep dives, resume walkthroughs, and mock interviews as relevant.
- Add a final revision / interview-eve plan when appropriate.
- Use checkboxes for actionable tasks: `- [ ]`.
- Do not assume a seven-day window. If the date is unknown, provide a flexible sequence (Session 1, Session 2, etc.) rather than inventing calendar dates.
- Keep the workload plausible. Do not schedule more time than the user says is available.

## 8. Final Readiness Checklist

Use grouped checkboxes for:

- Coding / problem solving
- Core CS / role-specific fundamentals
- Project and resume explanations
- Company/domain understanding
- Behavioral answers
- Interview logistics and questions for the interviewer

Initially leave every checkbox unchecked. Do not mark anything complete on the user's behalf.

## 9. Sources and Evidence Notes

- List all candidate-experience source URLs used.
- List the supplied JD or user-provided materials when appropriate.
- Clearly state the number and scope of candidate reports.
- Note important evidence limitations and discrepancies.
- Keep citations close to company-specific claims, not only at the bottom.

## 5. Customization rules

- The document must be tailored, not a generic interview-preparation article. Prioritize the actual evidence, role, JD, user background, preparation time, and known weak areas.
- Do not blindly include every suggested section or subject from this template. Remove irrelevant material and deepen the areas that matter.
- Put the highest-priority items first. Explain why each major priority is high-yield.
- Keep explanations concise but sufficiently actionable: tables, short explanations, checklists, examples, and complexity notes are preferred over walls of text.
- Use consistent labels to distinguish **Reported**, **Repeated pattern**, **JD requirement**, **Recommended practice**, and **Not reported**.
- GFM-compliant Markdown only: one H1 title, H2 section headings, tables, task-list checkboxes, links, and fenced code blocks with language tags when code is useful.
- Avoid emojis, decorative badges, filler introductions, and fake certainty.
- Do not produce full coding solutions unless the user specifically asks for them. Provide hints, approaches, and representative problem links/titles instead.
- Ensure the output can be used as a living revision tracker. If the user later asks to update it, preserve completed checklist states, update only the requested items, and do not reset progress.
