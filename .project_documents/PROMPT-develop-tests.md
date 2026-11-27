# Develop tests directive

Status: standing directive. Applies to every source-changing task.
Model: Looparr `package.json` test chain and `scripts/test-*.js` layout.

## Rule
Every source-changing task adds or updates one focused test before the task can be marked `[x]`. Tests are one script per concern. All focused scripts register in the root `npm test` chain.

## Test layers
1. Helper and parser tests: plan parsing, config normalization, icon discovery.
2. Backend contract tests: routes, auth, settings method, metadata aliases, health.
3. Frontend integration tests: API URLs, 401 handling, filters, key flows, unmatch.
4. Workflow tests: source registration, match create/delete, cache cleanup.
5. Asset tests: favicon exists, `index.html` points to it, production marker present.
6. Full suite: root `npm test`.

## Naming
- Use `scripts/test-<concern>.js` for Node tests.
- Use `code/backend/tests/test_<concern>.py` for pytest tests.
- Add a root `package.json` script `test:<concern>` for each focused Node test.
- Append each focused Node test to the root `test` script in dependency order.

## Required evidence in handoff
- Focused command and result.
- Affected layer command and result.
- Full `npm test` command and result.
- Production verification command and result when source changed.

## Done criteria
- Focused test exists before implementation is called done.
- Focused test fails on old source and passes on new source when practical.
- Root `npm test` includes the new script.
- No test depends on live secrets or production writes.
