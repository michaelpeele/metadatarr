# React + Vite + Tailwind frontend scaffold — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for React + Vite + Tailwind scaffold.

## Goal
Capture the existing React + Vite + Tailwind frontend scaffold exactly as it is as an explicit, linked plan (sprint:roadmap-reconciliation). This is a documentation-only change: no source, config, dependencies, or build output under `code/frontend/` is modified.

## Requirements
- `code/frontend/package.json` declares name `metadatarr-frontend`, `"type": "module"`, version `0.1.0`.
- Scripts: `dev` = `vite`, `build` = `vite build`, `preview` = `vite preview`, `test` = `vitest run`.
- Dependencies: `react` `^18.2.0`, `react-dom` `^18.2.0`, `lucide-react` `^0.314.0`.
- Dev dependencies: `@vitejs/plugin-react` `^4.2.1`, `vite` `^5.1.0`, `tailwindcss` `^3.4.1`, `postcss` `^8.4.35`, `autoprefixer` `^10.4.17`, `vitest` `^1.6.0`, `jsdom` `^24.1.0`, `@testing-library/react` `^15.0.7`, `@testing-library/user-event` `^14.5.2`, `@types/react` `^18.2.55`, `@types/react-dom` `^18.2.19`.
- `vite.config.js`: `plugins: [react()]`; dev server `port: 5253`; proxy `'/api'` to `http://localhost:5252` with `changeOrigin: true`; no custom `base` (defaults to `/`).
- `tailwind.config.js`: `content` = `["./index.html", "./src/**/*.{js,ts,jsx,tsx}"]`; empty `theme.extend`; no plugins.
- `postcss.config.js`: plugins `tailwindcss` and `autoprefixer`.
- `index.html`: mounts `#root`, loads `/src/main.jsx` as a module, title `MetaDatarr`, favicon `/favicon.svg`.
- `src/main.jsx`: `ReactDOM.createRoot(...).render(<React.StrictMode><App /></React.StrictMode>)`; imports `./index.css`.
- `src/index.css`: `@tailwind base; @tailwind components; @tailwind utilities;` plus base `:root`/`body` styling (dark background `#0f172a`, text `#e2e8f0`).
- `src/App.jsx`: root component using React 18 hooks and `lucide-react` icons; tab navigation (Matches / Sources / Settings); calls `GET /api/health`; gates on an API key via `./api` (`getApiKey` / `setOnUnauthorized`) and renders `ApiKeySetup` when unset.
- `vitest.config.js`: `plugins: [react()]`, `test.environment: 'jsdom'`, `globals: true`, `setupFiles: ['./tests/setup.js']`, `css: false`.
- Tests under `code/frontend/tests/`: `key-flows.test.jsx`, `plex-settings.test.jsx`, `poster-grid.test.jsx`, `responsive.test.jsx`, `settings.test.jsx`, `setup.js`.

## File map
- `code/frontend/package.json` — package name, ESM flag, version, scripts, dependencies, devDependencies.
- `code/frontend/vite.config.js` — React plugin, dev server port `5253`, `/api` proxy to `http://localhost:5252`.
- `code/frontend/tailwind.config.js` — content globs, empty `theme.extend`, no plugins.
- `code/frontend/postcss.config.js` — `tailwindcss` and `autoprefixer` plugins.
- `code/frontend/index.html` — `#root` mount, module entry `/src/main.jsx`, title, favicon.
- `code/frontend/src/main.jsx` — React root render in `StrictMode`, imports `./index.css`.
- `code/frontend/src/App.jsx` — root component, tab navigation, health check, API-key gate.
- `code/frontend/src/index.css` — Tailwind directives and base dark styling.
- `code/frontend/vitest.config.js` — Vitest config with React plugin and jsdom environment.
- `code/frontend/tests/` — test files and `setup.js`.

## Acceptance criteria
- [ ] `package.json` records name `metadatarr-frontend`, `"type": "module"`, version `0.1.0`, and the listed scripts.
- [ ] `package.json` pins the listed dependencies and dev dependencies at the stated versions.
- [ ] `vite.config.js` configures the React plugin, dev server port `5253`, and `/api` proxy to `http://localhost:5252` with `changeOrigin: true`.
- [ ] `tailwind.config.js` uses the stated `content` globs with empty `theme.extend` and no plugins.
- [ ] `postcss.config.js` enables `tailwindcss` and `autoprefixer`.
- [ ] `index.html` mounts `#root`, loads `/src/main.jsx` as a module, uses title `MetaDatarr`, and favicon `/favicon.svg`.
- [ ] `src/main.jsx` renders `App` in `React.StrictMode` and imports `./index.css`.
- [ ] `src/index.css` includes the three `@tailwind` directives and dark base styling (`#0f172a` background, `#e2e8f0` text).
- [ ] `src/App.jsx` provides Matches / Sources / Settings tab navigation, calls `GET /api/health`, and gates on the API key via `./api`.
- [ ] `vitest.config.js` uses the React plugin, `jsdom` environment, `globals: true`, `setupFiles: ['./tests/setup.js']`, and `css: false`.
- [ ] `code/frontend/tests/` contains `key-flows.test.jsx`, `plex-settings.test.jsx`, `poster-grid.test.jsx`, `responsive.test.jsx`, `settings.test.jsx`, and `setup.js`.