---
name: interview-prep-md
description: Write or update a personalized Markdown interview-preparation guide when the user requests a document or accepts the offer.
---

# Write a Markdown interview prep guide

Read [guardrails.md](guardrails.md). Reuse the `prepare_for_company` pack for the current target. If there is no pack, call that tool before building the guide.

**Before drafting a new guide**, ask for the next assessment date (including year) and current preparation level in one message. Ask for the interview date if different. Reuse explicit answers already supplied and present any missing level with these choices:

- **Beginner** — build prerequisites and fundamentals.
- **Intermediate** — close gaps and practice independently with timed sets.
- **Advanced** — work on harder problems, optimization, design trade-offs, and mocks.
- **Revision mode** — focus on recall, weak areas, and simulation.
- **Not sure — assess me** — give a short role-relevant diagnostic before assigning a level.

If the user explicitly skips an input, proceed and label the plan provisional. For an unscheduled assessment, use an undated roadmap. Ask about available study time, language, or a JD only when it materially changes the guide.

## Write the applicable sections in full

- **Quick profile and evidence coverage.** Record the target, confirmed dates, readiness, relevant background, and how they affect priorities. Cite sources and explain evidence gaps.
- **Hiring process and reported questions.** Give the actual reported sequences, questions, and differences by candidate. Identify unknowns and cite each source.
- **Priority map and practice.** Explain why each topic matters to this candidate. For each, give a concrete task, a difficulty or deliverable, and a readiness check. For coding-heavy roles, usually cover four to six relevant patterns and give two or three named problems per selected pattern, with verified links when available.
- **Role fundamentals, projects, and behavioral work.** Cover the role and stack in depth where relevant. Include answer cues, realistic scenarios, and project walkthroughs based on user-provided facts. Use a fill-in worksheet when no projects are supplied.
- **Revision schedule and editable checklist.** Fit concrete tasks and time budgets to the actual milestone and availability. Include timed practice or mocks when feasible. Start every checklist item incomplete and preserve progress on updates.
- **Sources and assumptions.** List the evidence URLs and identify unconfirmed facts or scheduling assumptions. Clearly label generated practice and general recommendations.

Before saving, check that each applicable section has usable detail, the schedule fits the timeline, and the guide uses one H1, clear sections, source links, and valid Markdown checkboxes. Identify the actual file after writing.
