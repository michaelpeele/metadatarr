# Local testing without the API key gate — implementation plan

Status: not started.
Plan items: `Sprint: local testing` in `plan.md`.

## Problem

Every UI test starts at `ApiKeySetup` (`code/frontend/src/App.jsx` renders it
whenever `getApiKey()` returns nothing). `api.js` stores the key in
`localStorage['metadatarr_api_key']`, which is **origin-scoped**: a key saved at
`https://metadatarr.tail0307d.ts.net` does nothing at `http://localhost:5253`, and
a key revoked from Settings clears it everywhere on the next 401. That makes a
rebuild-and-test cycle on a different host or port start at the gate again.

The key itself is recoverable — `code/.env:4` `METADATARR_INITIAL_API_KEY` was
verified against the live container (`GET /v1/auth/keys/status` → `active: true`,
prefix `metadatarr-initi`). The gate, not the key, is the friction.

## Task 1 — `?key=` bootstrap link (small)

**Files:** `code/frontend/src/App.jsx`.

- On mount, before reading `localStorage`, check `window.location.search` for
  `key`; if present, `setApiKey(value.trim())` and
  `window.history.replaceState` the URL with the parameter removed.
- Continue to the normal gate check. An invalid pasted key just shows the
  existing error when the first request 401s.

**Why this and not a bypass:** no server change and no auth change. The key is
only in the URL the operator pastes, and it is stripped from the address bar and
history on the first load. Works on any origin, including a fresh private window.

**Test.** Add `code/frontend/tests/key-flows.test.jsx` coverage: a render with
`?key=abc` stores `abc`, strips the query string, and renders the app instead of
the setup screen.

## Task 2 — `AUTH_DISABLED` switch with a status endpoint

**Files:** `code/backend/app/core/config.py`, `code/backend/app/core/security.py`,
`code/backend/app/api/v1/auth.py`, `code/frontend/src/api.js`,
`code/frontend/src/App.jsx`, `code/frontend/src/pages/SettingsPage.jsx`,
`code/.env.example`.

1. `config.py`: `AUTH_DISABLED: bool = False` (next to `INITIAL_API_KEY`).
2. `security.py`: in `get_current_api_key` return a constant placeholder
   (`"disabled"`) and in `optional_api_key` return `None` before touching the DB
   when `settings.AUTH_DISABLED`, skipping the per-key quota. `request.state`
   stays unset; `request_log.py:278` already reads it with `getattr(..., None)`,
   so logging records a NULL identity and nothing else changes.
3. `auth.py`: add `GET /auth/status` (unauthenticated, like `/health`) returning
   `{ "auth_required": not settings.AUTH_DISABLED }`.
4. `api.js`: fetch that once at startup; when `auth_required` is false, omit the
   `Authorization` header and do not clear on 401.
5. `App.jsx`: gate on `auth_required` instead of "a key is stored", and render a
   small `Auth disabled` badge in the header so the state is never ambiguous.
6. `SettingsPage.jsx` (~lines 248-285): hide the generate/rotate/revoke controls
   when auth is disabled.
7. `.env.example`: document the flag with a warning to keep it off for the
   tailnet deployment.

**Test.** `test_runtime_auth.py`: with the flag on, a request with no
Authorization header succeeds, `GET /auth/status` reports
`auth_required: false`, and per-key quota is not enforced; with the flag off,
both 401 behaviours are unchanged. Frontend: assert `App` renders without the
setup screen when the status endpoint reports `auth_required: false`.

## Risks

- The container is reachable from every tailnet peer, so `AUTH_DISABLED` is a real
  security change. It belongs in a local dev copy of `code/.env` only; the gate at
  the top of `plan.md` must still be run with the flag off.
- Task 2 touches the auth path the whole API depends on; if it is started, finish
  it (both flag states tested) rather than leaving a partial branch.
- If only one of these is wanted, Task 1 alone removes most of the friction and
  carries no security trade-off.
