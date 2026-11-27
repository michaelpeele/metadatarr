# Sandbox-first directive

Status: standing directive. Applies to every source-changing task.
Model: [Looparr workflow](file:///home/michaelpeele/ai-projects/looparr/workflow.md).

## Rule
Build once. Verify in sandbox first. Promote only after sandbox passes. Production verification stays separate from sandbox verification.

## Ordered steps
1. Work on a task branch in local git.
2. Change source in one tree. Do not keep a second source tree.
3. Build in sandbox:
   - Frontend: `cd code/frontend && npm run build`.
   - Backend: run the focused pytest target in `code/backend`.
4. Run the focused test for the concern.
5. Run the affected layer suite.
6. Run full `npm test`.
7. Promote via the documented injector or promotion script. Never raw `docker compose`.
8. Verify production with [PLAN-production-verification.md](PLAN-production-verification.md).
9. Only then mark the task `[x]` and write handoff.

## Stop conditions
- Focused test fails: stop. Fix source. Rerun from step 3.
- Full suite fails: stop. Do not promote.
- Production verification fails: roll back or repair before marking complete.
- Missing promotion evidence: task stays unchecked.

## Never
- Never use raw `docker compose` for production promotion.
- Never mark a task complete on sandbox pass alone.
- Never push to GitHub before the release backlog at the end of `plan.md`.
