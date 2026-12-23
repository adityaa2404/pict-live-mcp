---
name: prepare-for-company
description: Build a source-linked interview preparation brief or plan for a company using stored PICT Live experiences.
---

# Prepare for a company interview

Call `prepare_for_company` first for any interview preparation request, even if raw reports were already fetched. Pass the target company and any supplied role or focus. Read [guardrails.md](guardrails.md) before writing.

- Use the evidence pack to summarize coverage, reported stages and questions, and preparation priorities. Cite the original URLs beside company claims. Preserve each candidate's round order and differences. Technology frequencies count distinct reports.
- Give an ordinary chat prep brief using the available evidence. Collect the assessment date and preparation level only when the user requests or accepts a document.
- If no stored reports match, state that no candidate-reported experiences are available. Give clearly labeled general preparation for the known role, or role-agnostic guidance when needed. Do not initiate or offer a refresh.
- After a brief, offer a customized Markdown guide with an editable checklist if the user has yet to request or answer the offer. If the user requests it or accepts, use `interview-prep-md` and pass it the evidence pack and known context. Reuse that pack for the same target.
