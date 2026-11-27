# MetaDatarr — Atomic Design Migration Plan

> **Status:** Draft — pending Michael's review before implementation begins.
> **Last updated:** 2026-10-05
> **Scope:** Frontend only (`code/frontend/src/`)
> **Goal:** Restructure from flat components/pages into a clean atomic design hierarchy,
> extracting reusable atoms and establishing a shared theme and hooks layer.

---

## 1. Current Structure

```
src/
├── App.jsx          — root: health check, page routing, API key gate
├── main.jsx         — Vite entry point
├── api.js           — all API functions + key management
├── index.css        — Tailwind imports only
├── components/
│   ├── ApiKeySetup.jsx    — full-page API key login form
│   ├── MatchModal.jsx     — TMDB search + select + confirm modal
│   └── PosterGrid.jsx     — responsive grid of media items with match/unmatch
└── pages/
    ├── MatchesPage.jsx    — source selector + filter bar + PosterGrid
    ├── SettingsPage.jsx   — TTL settings, key management, cache cleanup
    └── SourcesPage.jsx    — source CRUD cards + inline SourceFormModal
```

**Total:** 3 components, 3 pages, 1 API module, 1 CSS file. ~900 lines of JSX.

### Current Pain Points

- Button styles duplicated 15+ times across components (emerald primary, slate ghost, red danger)
- Input field styles duplicated 6 times (same slate-900 bg, border, focus ring)
- Loading spinner duplicated 4 times (identical `animate-spin rounded-full h-12 w-12`)
- Modal overlay pattern duplicated in MatchModal and SourceFormModal (same backdrop + container)
- Badge/tag styles duplicated for match status indicators
- No shared theme tokens — all colors are hardcoded Tailwind classes scattered everywhere

---

## 2. Target Structure

```
src/
├── main.jsx              — unchanged
├── App.jsx               — simplified: uses Layout organism
├── api.js                — unchanged (stays at root level)
├── index.css             — unchanged
│
├── atoms/
│   ├── Button.jsx        — variant prop: primary | ghost | danger | icon
│   ├── Input.jsx         — text + password + number; left icon slot
│   ├── Badge.jsx         — variant: matched | unmatched | neutral; optional icon
│   ├── Spinner.jsx       — centered loading spinner (size prop)
│   ├── AlertMessage.jsx  — success/error banner with auto-dismiss
│   └── EmptyState.jsx    — icon + title + description CTA block
│
├── molecules/
│   ├── SearchBar.jsx     — text input + year input + search button (from MatchModal)
│   ├── FormField.jsx     — label + input + optional hint/error text
│   ├── SourceCard.jsx    — single source display card (from SourcesPage)
│   └── ConfirmDialog.jsx — confirm() replacement: styled modal prompt
│
├── organisms/
│   ├── Header.jsx        — top bar: logo, nav tabs, health indicator
│   ├── Navigation.jsx    — tab buttons (Matches / Sources / Settings)
│   ├── MatchModal.jsx    — search + candidate list + confirm flow
│   ├── SourceFormModal.jsx — add/edit source form modal (extracted from SourcesPage)
│   ├── SourceGrid.jsx    — grid of SourceCards + empty state
│   ├── PosterGrid.jsx    — responsive poster grid (main change: uses atom imports)
│   └── SettingsForm.jsx  — TTL form + key management + cache cleanup
│
├── pages/
│   ├── MatchesPage.jsx   — source selector + filter + PosterGrid
│   ├── SourcesPage.jsx   — page shell wrapping SourceGrid + SourceFormModal
│   └── SettingsPage.jsx  — page shell wrapping SettingsForm
│
├── hooks/
│   └── useApiState.jsx   — shared loading/error/data fetch pattern
│
└── theme/
    └── tokens.js         — exported color constants, spacing scale, typography
```

---

## 3. Component Specifications

### 3.1 Atoms

#### `atoms/Button.jsx`

Extract the repeated button pattern into a single component.

```
Props:
  variant: 'primary' | 'ghost' | 'danger' | 'icon'  (default: 'primary')
  size:    'sm' | 'md' | 'lg'                        (default: 'md')
  disabled: boolean
  loading:  boolean   (shows spinner, disables click)
  icon:     ReactNode (optional leading icon)
  children: ReactNode
  onClick, type, className (rest spread)

Variant mappings:
  primary → bg-emerald-500 hover:bg-emerald-600 text-white
  ghost   → bg-slate-900 hover:bg-slate-700 text-slate-300 border border-slate-700
  danger  → bg-red-500 hover:bg-red-600 text-white
  icon    → p-1 text-slate-400 hover:text-{color}
```

**Replaces:** 15+ inline button blocks across all files.

#### `atoms/Input.jsx`

Standardize the repeated input pattern.

```
Props:
  type:     'text' | 'password' | 'number'  (default: 'text')
  icon:     ReactNode (optional left icon, renders inside relative container)
  placeholder, value, onChange, onKeyDown
  error:    string (optional, adds red border + error message below)
  disabled, autoComplete, spellCheck, className (rest spread)

Base styles: w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg
             text-slate-100 placeholder-slate-500
             focus:outline-none focus:border-emerald-500
```

**Replaces:** 6 inline input blocks (ApiKeySetup, MatchModal search, SourcesPage form, SettingsPage TTL).

#### `atoms/Badge.jsx`

```
Props:
  variant: 'matched' | 'unmatched' | 'neutral'
  icon:    ReactNode
  children: text content
  className: extra classes

Variant mappings:
  matched   → bg-emerald-500/90 text-white
  unmatched → bg-amber-500/90 text-white
  neutral   → bg-slate-700 text-slate-300
```

**Replaces:** Matched/Unmatched badges in PosterGrid, status badges in SourcesPage.

#### `atoms/Spinner.jsx`

```
Props:
  size: 'sm' | 'md' | 'lg' (default: 'md')
  className: extra classes

Size mappings:
  sm → h-4 w-4 border-2
  md → h-8 w-8 border-2
  lg → h-12 w-12 border-b-2

All: animate-spin rounded-full border-emerald-400
```

**Replaces:** 4 identical loading spinners across pages and PosterGrid.

#### `atoms/AlertMessage.jsx`

```
Props:
  type: 'success' | 'error'
  message: string
  onDismiss: () => void (optional, shows close button)
  autoDismiss: number (ms, optional — calls onDismiss after timeout)

Styles:
  success → bg-emerald-500/10 border border-emerald-500/30 text-emerald-400
  error   → bg-red-500/10 border border-red-500/30 text-red-400
```

**Replaces:** Message banner in SettingsPage, inline errors in MatchModal.

#### `atoms/EmptyState.jsx`

```
Props:
  icon: ReactNode
  title: string
  description: string
  action: { label: string, onClick: () => void } (optional CTA button)

Styles: centered py-12, icon in w-16 h-16 rounded-full bg-slate-700
```

**Replaces:** Empty states in SourcesPage (no sources), PosterGrid (no items),
MatchesPage (no sources configured), error fallback states.

---

### 3.2 Molecules

#### `molecules/SearchBar.jsx`

Extract the search header from MatchModal into a reusable search bar.

```
Props:
  query, onQueryChange
  year, onYearChange
  onSearch: () => void
  loading: boolean

Renders: text input (flex-1) + year input (w-28) + Search button
Uses: atoms/Input, atoms/Button
```

#### `molecules/FormField.jsx`

```
Props:
  label: string
  hint:  string (optional, shown below input)
  error: string (optional)
  children: the input/select element
  className

Renders: label block + children + hint/error text
```

**Replaces:** Repeated label+input+hint blocks in SourcesPage form and SettingsPage.

#### `molecules/SourceCard.jsx`

```
Props:
  source: { id, name, source_type, base_path, is_active, item_count, matched_count }
  onEdit: (source) => void
  onDelete: (id) => void

Renders: single source card with icon, name, type badge, stats, edit/delete buttons
Uses: atoms/Badge, atoms/Button
```

**Replaces:** Inline source card rendering in SourcesPage grid.

#### `molecules/ConfirmDialog.jsx`

```
Props:
  open: boolean
  title: string
  message: string
  confirmLabel: string (default: 'Confirm')
  cancelLabel: string (default: 'Cancel')
  variant: 'danger' | 'primary'
  onConfirm: () => void
  onCancel: () => void
  loading: boolean

Renders: modal overlay with title, message, confirm/cancel buttons
Uses: atoms/Button
```

**Replaces:** `window.confirm()` calls scattered across PosterGrid, SourcesPage,
SettingsPage. Provides styled modal confirmation instead of browser default.

---

### 3.3 Organisms

#### `organisms/Header.jsx`

Extract the top bar from App.jsx.

```
Props:
  health: object | null
  currentPage: string
  onNavigate: (page) => void

Renders: logo + title + health indicator + Navigation
Uses: organisms/Navigation, atoms/Badge
```

#### `organisms/Navigation.jsx`

```
Props:
  currentPage: string
  onNavigate: (page) => void

Renders: tab buttons (Matches, Sources, Settings)
Uses: atoms/Button (ghost variant, with active state override)
```

#### `organisms/MatchModal.jsx`

Refactored from current `components/MatchModal.jsx`.

```
Changes:
  - Replace inline search inputs → molecules/SearchBar
  - Replace inline candidate cards → inline sub-component (keep local)
  - Replace inline buttons → atoms/Button
  - Replace inline error → atoms/AlertMessage
  - Replace inline loading → atoms/Spinner
```

#### `organisms/SourceFormModal.jsx`

Extracted from SourcesPage (inline SourceFormModal function component).

```
Changes:
  - Standalone file, not nested inside SourcesPage
  - Replace inline inputs → atoms/Input + molecules/FormField
  - Replace inline buttons → atoms/Button
  - Replace inline error → atoms/AlertMessage
  - Replace inline loading → atoms/Spinner
```

#### `organisms/SourceGrid.jsx`

```
Props:
  sources: array
  loading: boolean
  error: string | null
  onEdit: (source) => void
  onDelete: (id) => void
  onAdd: () => void
  onRetry: () => void

Renders: loading state / error state / empty state / grid of SourceCards
Uses: atoms/Spinner, atoms/EmptyState, atoms/Button, molecules/SourceCard
```

#### `organisms/PosterGrid.jsx`

Refactored from current `components/PosterGrid.jsx`.

```
Changes:
  - Replace inline badge → atoms/Badge
  - Replace inline buttons → atoms/Button
  - Replace inline spinner → atoms/Spinner
  - Replace inline empty state → atoms/EmptyState
  - Replace inline error → atoms/AlertMessage
  - MatchModal import path changes (components/ → organisms/)
```

#### `organisms/SettingsForm.jsx`

Extracted from SettingsPage.

```
Props:
  settings, onSettingsChange
  keyStatus
  onGenerateKey, onRotateKey, onRevokeKey
  onCleanupCache

Renders: TTL form + key management section + cache cleanup section
Uses: atoms/Button, atoms/Input, atoms/AlertMessage, molecules/FormField
```

---

### 3.4 Pages (simplified shells)

#### `pages/MatchesPage.jsx`

```
Changes:
  - Replace inline loading → atoms/Spinner
  - Replace inline controls → local sub-components (keep in file, small)
  - Replace inline buttons → atoms/Button
  - Replace inline select → atoms/Input or atoms/Select (new atom if needed)
  - PosterGrid import path changes (components/ → organisms/)
```

#### `pages/SourcesPage.jsx`

```
Changes:
  - Remove inline SourceFormModal → use organisms/SourceFormModal
  - Remove inline source card rendering → use organisms/SourceGrid
  - Replace inline buttons → atoms/Button
  - Replace inline loading → atoms/Spinner
  - Replace inline error → atoms/AlertMessage
  - Replace inline empty state → atoms/EmptyState
  - Becomes thin orchestrator: state + handlers + renders SourceGrid + SourceFormModal
```

#### `pages/SettingsPage.jsx`

```
Changes:
  - Remove inline form sections → use organisms/SettingsForm
  - Becomes thin orchestrator: state + handlers + renders SettingsForm
```

---

### 3.5 Hooks

#### `hooks/useApiState.jsx`

```js
// Shared loading/error/data pattern used in every page and organism
function useApiState(fetchFn, deps = []) {
  // Returns: { data, loading, error, refetch }
  // Handles try/catch, setLoading, setError automatically
}
```

**Replaces:** The identical `useState + useEffect + try/catch + setLoading + setError` pattern
duplicated in every page component (MatchesPage.loadSources, SettingsPage.loadSettings,
SourcesPage.loadSources, PosterGrid.loadItems).

---

### 3.6 Theme

#### `theme/tokens.js`

```js
// Centralized color/spacing constants for programmatic use
// (Tailwind classes are still used inline, but these tokens
//  provide a single source of truth for dynamic styles)

export const colors = {
  bg: {
    primary:   'bg-slate-900',
    secondary: 'bg-slate-800',
    tertiary:  'bg-slate-700',
  },
  border: {
    default:  'border-slate-700',
    subtle:   'border-slate-600',
    active:   'border-emerald-500/50',
  },
  accent: {
    primary: 'emerald-500',
    hover:   'emerald-600',
    light:   'emerald-400',
  },
  text: {
    primary:   'text-slate-100',
    secondary: 'text-slate-300',
    muted:     'text-slate-400',
    dim:       'text-slate-500',
  },
  status: {
    success:   'emerald-400',
    warning:   'amber-400',
    danger:    'red-400',
  }
}
```

---

## 4. Migration Sequence

Implementation order chosen to minimize breakage — atoms first (no import changes needed),
then molecules (depend only on atoms), then organisms (depend on atoms + molecules),
then pages (swap old imports for new paths), then hooks + theme.

### Phase 1: Foundation (no existing file changes)

| Step | Action | Files Created | Files Changed |
|------|--------|---------------|---------------|
| 1.1 | Create `theme/tokens.js` | 1 | 0 |
| 1.2 | Create all 6 atoms | 6 | 0 |
| 1.3 | Create `hooks/useApiState.jsx` | 1 | 0 |
| **Total** | | **8 new files** | **0** |

### Phase 2: Molecules (no existing file changes)

| Step | Action | Files Created | Files Changed |
|------|--------|---------------|---------------|
| 2.1 | Create all 4 molecules | 4 | 0 |
| **Total** | | **4 new files** | **0** |

### Phase 3: Organisms (refactor existing components)

| Step | Action | Files Created | Files Changed |
|------|--------|---------------|---------------|
| 3.1 | Create `organisms/Header.jsx` + `Navigation.jsx` | 2 | 0 |
| 3.2 | Refactor `components/MatchModal.jsx` → `organisms/MatchModal.jsx` | 1 | 0 (old stays) |
| 3.3 | Extract `SourceFormModal` from SourcesPage → `organisms/SourceFormModal.jsx` | 1 | 0 |
| 3.4 | Create `organisms/SourceGrid.jsx` | 1 | 0 |
| 3.5 | Refactor `components/PosterGrid.jsx` → `organisms/PosterGrid.jsx` | 1 | 0 (old stays) |
| 3.6 | Extract `SettingsForm` from SettingsPage → `organisms/SettingsForm.jsx` | 1 | 0 |
| **Total** | | **7 new files** | **0** |

> Note: Old components remain untouched during this phase. New organisms are built
> alongside them, using atoms + molecules. This means the app still works on old paths.

### Phase 4: Page Rewires (swap imports)

| Step | Action | Files Changed |
|------|--------|---------------|
| 4.1 | Update `App.jsx`: import Header from organisms/, remove inline nav | `App.jsx` |
| 4.2 | Update `pages/MatchesPage.jsx`: import PosterGrid from organisms/ | `MatchesPage.jsx` |
| 4.3 | Update `pages/SourcesPage.jsx`: use SourceGrid + SourceFormModal organisms | `SourcesPage.jsx` |
| 4.4 | Update `pages/SettingsPage.jsx`: use SettingsForm organism | `SettingsPage.jsx` |
| **Total** | | **4 files changed** |

### Phase 5: Cleanup

| Step | Action | Files Removed |
|------|--------|---------------|
| 5.1 | Delete old `components/` directory (ApiKeySetup moves to organisms/ or stays as login page) | 3 old files |
| 5.2 | Optionally refactor `App.jsx` login gate to use atoms | 0 |
| **Total** | | **3 files removed** |

---

## 5. Final Directory Tree

```
src/
├── main.jsx
├── App.jsx
├── api.js
├── index.css
├── atoms/
│   ├── AlertMessage.jsx
│   ├── Badge.jsx
│   ├── Button.jsx
│   ├── EmptyState.jsx
│   ├── Input.jsx
│   └── Spinner.jsx
├── molecules/
│   ├── ConfirmDialog.jsx
│   ├── FormField.jsx
│   ├── SearchBar.jsx
│   └── SourceCard.jsx
├── organisms/
│   ├── Header.jsx
│   ├── MatchModal.jsx
│   ├── Navigation.jsx
│   ├── PosterGrid.jsx
│   ├── SettingsForm.jsx
│   ├── SourceFormModal.jsx
│   └── SourceGrid.jsx
├── pages/
│   ├── MatchesPage.jsx
│   ├── SettingsPage.jsx
│   └── SourcesPage.jsx
├── hooks/
│   └── useApiState.jsx
└── theme/
    └── tokens.js
```

**New files:** 20 | **Changed files:** 5 (App.jsx + 3 pages + optional ApiKeySetup) | **Deleted:** 3 (old components/)

---

## 6. Risk Assessment

| Risk | Mitigation |
|------|-----------|
| Import path breakage | Phase 3 builds alongside old code; Phase 4 switches all at once; single commit |
| Tailwind class duplication persists | tokens.js provides future single-source-of-truth; atoms enforce consistent classes |
| MatchModal state management complexity | Keep modal state local (no context needed); atoms are stateless |
| Vite dev server cache issues | `rm -rf node_modules/.vite` after restructure if HMR misbehaves |
| PostCSS/Tailwind purge misses new paths | Ensure `content` in tailwind.config includes `atoms/`, `molecules/`, `organisms/` |

---

## 7. Verification Checklist

After migration is complete:

- [ ] `npm run dev` starts without errors
- [ ] API key setup page renders and validates
- [ ] Matches page: source selector loads, filter toggles work, poster grid populates
- [ ] Poster hover: Match button opens MatchModal; Unmatch button works
- [ ] MatchModal: search returns candidates, selection + confirm works
- [ ] Sources page: add/edit/delete sources works
- [ ] Settings page: save TTL, generate/rotate/revoke key, cleanup cache all work
- [ ] Health indicator in header shows online status
- [ ] Responsive: grid columns collapse on mobile viewport
- [ ] No console warnings about missing keys or prop types

---

## 8. Commit Strategy

Single atomic commit after Phase 4 (page rewires) is complete:

```
refactor(frontend): atomic design restructure

- Extract 6 atoms: Button, Input, Badge, Spinner, AlertMessage, EmptyState
- Extract 4 molecules: SearchBar, FormField, SourceCard, ConfirmDialog
- Extract 7 organisms: Header, Navigation, MatchModal, PosterGrid,
  SourceFormModal, SourceGrid, SettingsForm
- Add hooks/useApiState for shared fetch pattern
- Add theme/tokens.js for centralized design tokens
- Rewire all pages to import from new hierarchy
- Remove old flat components/ directory
```

Phase 5 (cleanup) can be a separate commit if preferred.
