# Provider adapter abstraction (BaseProvider + TMDB adapter) — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for provider adapter abstraction (BaseProvider + TMDB adapter).

## Goal
Capture the existing provider abstraction as an explicit, linked plan. This is a documentation-only change: no source or runtime code is modified.

## Requirements
- Provider contract: async `search(query, media_type, year=None)`, `get_details(tmdb_id, media_type)`, `get_images(tmdb_id, media_type)`, plus provider identity (`tmdb`). Future adapters (TVDB, OMDb, AniList) implement the same contract; `.project_documents/DESIGN.md` §14 names this contract `BaseProvider`.
- TMDB adapter `TMDBProvider` in `code/backend/app/services/metadata.py` is the concrete implementation: `TMDB_BASE_URL = "https://api.themoviedb.org/3"`, `TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p"`, `Authorization: Bearer <key>` header, `httpx.AsyncClient(timeout=30.0)`, API key taken from `settings.INITIAL_API_KEY`.
- Dependency-injection boundary `get_tmdb_provider` (defined in `code/backend/app/api/v1/metadata.py` and `code/backend/app/api/v1/matches.py`) builds `TMDBProvider(settings.INITIAL_API_KEY)` and raises HTTP 503 when the key is missing; endpoints receive it via `Depends(get_tmdb_provider)`.
- `code/backend/tests/conftest.py` defines `StubTMDBProvider` and overrides `get_tmdb_provider` on both routers through `app.dependency_overrides`, so tests exercise the provider boundary without network calls.
- Extension path: add TVDB / OMDb / AniList adapters implementing the same async contract and merge multi-provider search results (ROADMAP Phase 2).

## File map
- `code/backend/app/services/metadata.py` — `TMDBProvider` (`search` / `get_details` / `get_images`, TMDB base + image base URLs).
- `code/backend/app/api/v1/metadata.py` — `get_tmdb_provider` dependency; search, detail, and images endpoints consume it.
- `code/backend/app/api/v1/matches.py` — `get_tmdb_provider` dependency; match-candidate search consumes it.
- `code/backend/tests/conftest.py` — `StubTMDBProvider` at the dependency boundary.
- `.project_documents/DESIGN.md` and `.project_documents/ROADMAP.md` — provider roadmap intent.

## Acceptance criteria
- [ ] `services/metadata.py` defines `TMDBProvider` with async `search`, `get_details`, `get_images` and TMDB base/image URLs.
- [ ] `metadata.py` and `matches.py` each define `get_tmdb_provider` returning `TMDBProvider(settings.INITIAL_API_KEY)` and raising 503 when unset.
- [ ] Endpoints depend on the provider via `Depends(get_tmdb_provider)`.
- [ ] `tests/conftest.py` defines `StubTMDBProvider` and overrides `get_tmdb_provider` for both routers.
- [ ] Future adapters (TVDB, OMDb, AniList) and multi-provider merge are described as the extension path.