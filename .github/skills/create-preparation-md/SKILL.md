---
name: create-preparation-md
description: Create and maintain a workspace Markdown interview-preparation document with an editable study checklist, only after the user explicitly agrees to a Markdown export.
---

# Create and maintain an interview preparation Markdown file

Use this skill only after the user explicitly agrees to create a Markdown file following a company-preparation brief, or later asks to update an existing preparation checklist. A brief being generated is not permission to create a file.

## Preconditions

1. For a new file, the user must have answered yes to the offer to create a Markdown preparation file. If the user declined, do nothing.
2. For creation, reuse the preparation brief and the `prepare_for_company` evidence pack already present in the conversation. Do not call `prepare_for_company` again unless the user asks to refresh or regenerate the evidence.
3. Do not add an MCP tool or send the Markdown content back to the MCP server. This is a local Copilot workspace task: create or update the file directly in the user's workspace.

## File creation

- Create the directory `preparation/` if it does not exist.
- Create `preparation/<company>-interview-preparation.md`, using a lowercase, filesystem-safe company slug.
- If that exact file already exists, do not overwrite it. Choose a numbered alternative such as `<company>-interview-preparation-2.md`, unless the user explicitly asks to update the existing file.
- After creating the file, tell the user the exact workspace-relative path.

## Required document structure

Create a useful, editable Markdown document with these sections:

1. **Preparation overview** — company, role/focus if supplied, evidence count, batch coverage, and a clear note that candidate reports are not an official or guaranteed interview process.
2. **Preparation checklist** — actionable Markdown task checkboxes (`- [ ]`) grouped by relevant areas, such as resume/projects, technical topics, aptitude/domain topics, and HR/behavioral preparation. Derive checklist items from the evidence and the preparation brief. Do not invent a company-specific requirement.
3. **Reported interview process** — preserve each candidate experience's rounds and details together. Attribute each report to its source and distinguish missing details from confirmed absence.
4. **Reported questions** — organize questions by round or topic and retain source links. Do not present inferred practice prompts as candidate-reported questions.
5. **Suggested study plan** — include a realistic sequence only when the conversation's preparation brief contains one or the user asks for one. Label it as a suggestion generated for preparation, not as a plan reported by candidates.
6. **My preparation notes** — leave useful blank prompts or space for the user to add answers, weak areas, and questions to revisit.
7. **Sources** — include all relevant candidate-experience URLs.

## Checklist maintenance

- When the user says a task is complete, update only the matching checkbox from `- [ ]` to `- [x]`.
- When the user says a completed task needs more work, change that item back to `- [ ]`.
- Never mark an item complete based only on the assistant's suggestions, a discussion, or an assumption. Completion must be explicitly confirmed by the user.
- Preserve all other checklist states when editing the file.
- When the user asks to add, remove, or reorganize checklist items, make only the requested changes and preserve the rest of the document.
- For later updates, edit the existing file identified in the conversation rather than creating a duplicate. If multiple preparation files could match, ask which one to update.

## Evidence and quality rules

- Keep repeated patterns separate from one-off reports. State the sample size.
- Use only facts supported by the returned evidence pack. Do not invent company facts, interview stages, question wording, selection criteria, or outcomes.
- Clearly label any additional study advice as a suggestion or inference.
- Do not imply that a question is guaranteed to appear.
- Preserve useful source links close to the claims they support.
- Keep checklist items actionable and mark them initially unchecked. Never claim progress on the user's behalf.
- Use standard Markdown headings, links, and task-list checkboxes so the file works in VS Code, GitHub, and common Markdown editors.
