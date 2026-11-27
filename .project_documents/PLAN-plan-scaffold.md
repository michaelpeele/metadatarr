# Plan scaffold — implementation plan

Status: draft — implementation plan.
Plan item: Add lowercase plan, directives, linked plans.

## Goal
Create a Looparr-style lowercase `plan.md` index with linked context files.

## Requirements
- Root file is `plan.md`, not `PLAN.md`.
- Root file is a short checklist/index.
- Long tasks use `- [ ] (plan) [sprint:<id>] <title> — see [PLAN-<slug>.md](.project_documents/PLAN-<slug>.md).`
- Validation tasks use `(validation: <Type>)`.
- Production gate appears at the top.
- Steps 9-12 appear at the very end.

## File map
- `plan.md` — task index.
- `.project_documents/PROMPT-sandbox-first.md` — standing workflow directive.
- `.project_documents/PROMPT-develop-tests.md` — standing test directive.
- `.project_documents/PLAN-*.md` — linked context files.

## Acceptance criteria
- [ ] Every root pointer target exists.
- [ ] All pointer basenames start with accepted prefix `PLAN` or `PROMPT`.
- [ ] No implementation detail lives only in root `plan.md`.
- [ ] Steps 9-12 are last.
