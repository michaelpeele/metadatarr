# Icon #1 — implementation plan

Status: done.
Plan item: Pick icon #1.

## Goal
Use the user's film-frame-with-note idea as the MetaDatarr card and favicon identity.

## Design
- Dark rounded film frame.
- Sprocket holes on left and right edges.
- White folded note card in upper-right corner.
- Three cyan metadata lines on the note.
- Two small slate lines inside lower frame area.

## Files changed
- `code/frontend/public/favicon.svg` — created.
- `code/frontend/index.html` — `/vite.svg` changed to `/favicon.svg`.

## Acceptance criteria
- [x] SVG renders at small sizes.
- [x] Looparr icon discovery can find `public/favicon.svg`.
- [x] `index.html` links the local icon.
