# Docs and code reconciliation — implementation plan

Status: planned.
Plan item: Reconcile docs with source of truth.
Input: [DESIGN.md](DESIGN.md), [PROGRESS.md](PROGRESS.md), [PENDING_TESTS.md](PENDING_TESTS.md), [CHECKPOINT.md](CHECKPOINT.md), `libre-chat-session-notes.md`.

## Goal
Make documentation match shipped source. Code wins on conflict.

## Current verified state
- `README.md` says Phase: Design — awaiting approval.
- `PENDING_TESTS.md` says No implementation yet — design phase only.
- `PROGRESS.md` and `CHECKPOINT.md` say backend done, frontend next.
- `libre-chat-session-notes.md` lists frontend gaps already fixed in source.
- Source has real API-driven `PosterGrid.jsx`, status filter in `MatchesPage.jsx`, Generate key in `SettingsPage.jsx`, and clearer `ApiKeySetup.jsx`.

## Scope
- Update status lines in `README.md`, `PROGRESS.md`, `PENDING_TESTS.md`, `CHECKPOINT.md`, and `libre-chat-session-notes.md`.
- Record API drift as accepted alpha contract or move to backlog.
- Keep design intent, but mark deferred items explicitly.

## Out of scope
- New features.
- Production deployment.

## Ordered steps
1. Mark source as source of truth for current behavior.
2. Update stale status text.
3. Replace stale frontend gap list with verified current state.
4. Record known drift in [PLAN-api-contract.md](PLAN-api-contract.md).
5. Add handoff note with changed files.

## Acceptance criteria
- [ ] No doc says implementation has not started.
- [ ] No doc claims missing frontend features present in source.
- [ ] Deferred design items are labelled backlog.
- [ ] Every changed doc has a current date.
