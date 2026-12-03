# Mobile layout — implementation plan

Status: not started.
Plan items: `Sprint: mobile layout` in `plan.md`.
Found while reviewing splitarr's mobile/iPad pass against this frontend.

## Goal

The MetaDatarr UI is usable on a desktop and on a phone-sized browser as long as
you only need to *add* matches. Two things break on touch: the unmatch action,
and the header. Add the iOS install metadata and touch sizing while the layout is
being touched, so the UI is testable from a phone on the tailnet.

## Task 1 — Poster card actions reachable without hover

**Problem.** `code/frontend/src/components/PosterGrid.jsx:170` puts both card
actions inside `absolute inset-0 ... opacity-0 group-hover:opacity-100`. A touch
device never fires hover, so the overlay never appears and **Unmatch cannot be
reached at all on an iPhone or iPad**. Only the "Click to match" text link
(line 206) survives, and that exists for unmatched items only.

**Change.** Make the overlay visible whenever the pointer cannot hover:

- Add a class to the overlay (`poster-actions`) and keep the existing Tailwind
  classes.
- In `code/frontend/src/index.css` add
  `@media (hover: none) { .poster-actions { opacity: 1; background: rgba(0,0,0,.45); } }`
  so touch keeps a visible action bar over the poster while mouse users keep the
  hover reveal.
- Keep the buttons at `min-h-[44px] min-w-[44px]` on touch so they match Task 4.

**Test.** Extend `scripts/test-poster-grid.js` with a static guard that the
overlay carries the class and that `index.css` contains the `(hover: none)` rule,
and extend `code/frontend/tests/responsive.test.jsx` to assert the unmatch
control is present (not only hover-reachable) at 390px.

## Task 2 — Compact the header so the nav fits a phone

**Problem.** `code/frontend/src/App.jsx` header is
`flex items-center justify-between` with a 32px logo plus `text-2xl` title and a
`nav` of three icon-and-label buttons at `px-4 py-2`. At 390px that is roughly
430px of content in a 358px content box, so the page overflows horizontally.

**Change.** Below `sm`: drop the `Phase 1 MVP` line and the `Online` pill, reduce
the title to `text-lg`, and render the three nav buttons icon-only (`sm:hidden`
labels, `aria-label` kept). Allow the header row to `flex-wrap` as a last resort.

**Test.** Extend `code/frontend/tests/responsive.test.jsx` to render `App` at
390px and assert the nav has three `aria-label`ed buttons and the document has no
horizontal overflow (`scrollWidth <= clientWidth`).

## Task 3 — iOS install metadata and safe areas

**Problem.** `code/frontend/index.html` has only the viewport meta and
`favicon.svg`; there is no `apple-touch-icon`, no `theme-color`, no
`apple-mobile-web-app-*` meta and no `viewport-fit=cover`. Adding to the home
screen falls back to a screenshot icon and the app letterboxes in landscape.

**Change.** Add `viewport-fit=cover` to the viewport meta, `theme-color`
`#0f172a`, `apple-mobile-web-app-capable`, `apple-mobile-web-app-status-bar-style`
`black-translucent`, `apple-mobile-web-app-title` `MetaDatarr`, and an
`apple-touch-icon` (180×180 PNG in `code/frontend/public/`, generated from
`favicon.svg`). Then add `env(safe-area-inset-*)` padding to the header and the
`main` container so the installed app clears the notch and home indicator.

**Test.** Add static assertions to `scripts/test-icon.js` (or a new
`scripts/test-mobile-meta.js` registered in the root `test` chain) for each meta
tag and for the icon file's presence.

## Task 4 — 44px touch targets below `md`

**Problem.** Primary controls are `py-2` (~36px) and filter chips `py-1.5`
(~30px); iOS wants 44px for reliable taps.

**Change.** In `code/frontend/src/index.css`, under
`@media (max-width: 767px)`, give `button`, `select` and `input` a
`min-height: 44px`, with the filter chips and the refresh icon button at
`min-width: 44px` as well. Do not enlarge table or badge text.

**Test.** Extend the responsive DOM test to assert `minHeight` is 44px on a
rendered primary button and on the media-type toggle at 390px.

## Verification

- `npm --prefix code/frontend test` (Vitest + jsdom) and the root `npm test`
  chain green, including `node scripts/test-plan-links.js`.
- `cd code/frontend && npm run build` from final source.
- Manual pass at 390×844 and 820×1180: unmatch a matched poster, switch
  sources/media/filter, open and close the match modal.
- Production promotion follows the gate at the top of `plan.md` — promote with
  the documented injector, never a raw compose command — before ticking an item.

## Risks

- The hover-free overlay changes what a mouse user sees only if the media query
  is wrong; keep `(hover: none)` rather than a width breakpoint, because an iPad
  with a trackpad reports hover.
- Icon-only nav shrinks the tap targets but removes labels; the `aria-label`s and
  `title` attributes must stay or the controls become unlabeled for screen
  readers.
