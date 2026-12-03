# Hash routing — implementation plan

Status: not started.
Plan item: `Sprint: navigation` in `plan.md`.

## Problem

The active page lives only in React state: `code/frontend/src/App.jsx:10`
`const [currentPage, setCurrentPage] = useState('matches')`. Nothing reads or
writes `location.hash`, so every refresh, every bookmark and every pasted link
lands on **Matches** — during a test pass that means clicking back to Sources or
Settings after each reload.

Splitarr solved the same problem with `HashRouter` (see
`~/ai-projects/splitarr/.project_documents/PLAN-navigation-and-hidden-panel.md`);
Curatarr solves it with a custom `#view` read/write and a `hashchange` listener
(`Curatarr.Web/src/App.tsx:259-291`). MetaDatarr has three pages and no router
dependency, so the small custom form is the better fit than adding
`react-router-dom` for three links.

## Design

- Page ids: `matches` (default), `sources`, `settings`. A hash that is empty or
  unknown falls back to `matches` without rewriting the URL.
- Read once at mount: `readPageFromHash()` strips a leading `#` and `/`, drops a
  query string, and checks the id against the known page ids.
- `showPage(page)`: sets state, then writes `window.location.hash` only when it
  differs (same guard Curatarr uses), so clicking the active link adds no
  history entry.
- A `hashchange` listener maps the hash back to state, which gives Back/Forward
  for free. Guard it so a `showPage` from the listener does not re-write the hash
  in a loop.
- Ordering with the other plan work: the `?key=` bootstrap from
  `PLAN-local-testing-auth.md` reads `window.location.search`, which sits before
  the `#` and is unaffected by this change. Do this task first if both are
  queued in the same sprint, so the query handling lands on a stable URL shape.
- No server change. Hash fragments are never sent to nginx, and `code/nginx.conf`
  already falls back to `index.html` for any path anyway.

## Files

- `code/frontend/src/App.jsx` — hash read, hash write, `hashchange` listener.
- `code/frontend/tests/navigation.test.jsx` — new focused test.
- Nothing else. No new dependency, no backend, no nginx edit.

## Test

New `code/frontend/tests/navigation.test.jsx` (Vitest + jsdom, the existing
`tests/` setup):

1. Render `App` with a stored key and `window.location.hash = '#sources'` → the
   Sources page heading is rendered, not the Matches toolbar.
2. Click the Settings nav button → `window.location.hash` becomes `#settings`.
3. Set an unknown hash (`#nope`) → Matches renders and the hash is left alone.
4. Dispatch `hashchange` after moving the hash to `#matches` → the page follows.

Add it to the root `test` chain through the existing
`npm --prefix code/frontend test` step; no `package.json` change is needed.

## Acceptance criteria

- Refresh on `#sources` or `#settings` stays on that page.
- Back and Forward move between visited pages.
- An unknown or empty hash shows Matches.
- Both hash and query work together: `?key=…` (when that task lands) followed by
  `#settings` stores the key and opens Settings.
- Matches still loads on a cold start with no hash.

## Risks

- A `hashchange` handler that also writes the hash can loop; write only when the
  target differs from the current hash.
- `window.location.hash` assigns a history entry per page switch — that is the
  intent (Back works), but the default page must not be written on boot or the
  initial Back press has nowhere to go.
