# Provider adapter abstraction (BaseProvider + TMDB adapter + TVDB adapter + OMDb adapter) — implementation plan

Status: delivered — TMDB adapter extracted behind `BaseProvider`; TVDB and OMDb are delivered extension adapters.
Plan item: Add explicit plan coverage for provider adapter abstraction (BaseProvider + TMDB adapter).

## Goal
Capture the existing provider abstraction as an explicit, linked plan. This started as a documentation-only plan; the shared provider seam has since been implemented and the TVDB and OMDb extension adapters have been delivered.

## Requirements
- Provider contract: async `search(query, media_type, year=None)`, `get_details(tmdb_id, media_type)`, `get_images(tmdb_id, media_type)`, plus provider identity (`tmdb`/`tvdb`/`omdb`). `.project_documents/DESIGN.md` §14 names this contract `BaseProvider`; `app/services/providers/base.py` now defines it.
- TMDB adapter: `TMDBProvider` lives in `code/backend/app/services/providers/tmdb.py` with `provider = "tmdb"`, `TMDB_BASE_URL = "https://api.themoviedb.org/3"`, `TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p"`, `Authorization: Bearer <key>` header and `httpx.AsyncClient(timeout=30.0)`. `app.services.metadata` re-exports both constants and the class so existing imports keep working.
- Dependency-injection boundary `get_tmdb_provider` (defined in `code/backend/app/api/v1/metadata.py` and `code/backend/app/api/v1/matches.py`) builds `TMDBProvider(settings.INITIAL_API_KEY)` and raises HTTP 503 when the key is missing; endpoints receive it via `Depends`. A parallel `get_tvdb_provider` reads `settings.TVDB_API_KEY` first, then the `tvdb_api_key` Setting row, and raises 503 `"TVDB API key not configured"` when unset. A parallel `get_omdb_provider` reads `settings.OMDB_API_KEY` first, then the `omdb_api_key` Setting row, and raises 503 `"OMDb API key not configured"` when unset. TMDB remains the default (`provider=tmdb`).
- OMDb adapter: `OMDBProvider` lives in `code/backend/app/services/providers/omdb.py` with `provider = "omdb"`, `OMDB_BASE_URL = "https://www.omdbapi.com/"`, `apikey` query auth (never placed in a URL string or logged), and `httpx.AsyncClient(timeout=30.0)`. Search/details/images normalize to the TMDB shape with `movie|tv` mapped to OMDb `movie|series`; artwork is posters-only with empty backdrops/logos. IMDb string IDs normalize deterministically to integers and round-trip through the `i=` lookup; cache rows use provider identity `omdb`.
- `code/backend/tests/conftest.py` defines `StubTMDBProvider`, `StubTVDBProvider`, and `StubOMDBProvider`, overriding `get_tmdb_provider` / `get_tvdb_provider` / `get_omdb_provider` on both routers through `app.dependency_overrides`, so tests exercise the provider boundary without network calls.
- Extension path: AniList and multi-provider merge remain future work (ROADMAP Phase 2). TVDB is delivered: `TVDBProvider` logs in to `https://api4.thetvdb.com/v4/login`, sends `Authorization: Bearer <token>`, refreshes once on a 401, normalizes search/detail/image payloads to the TMDB shape, and stores cache rows under provider identity `tvdb`. OMDb is delivered: `OMDBProvider` sends the key as the `apikey` query param, normalizes search/detail/image payloads to the TMDB shape (posters only), maps `movie|tv` to `movie|series`, and stores cache rows under provider identity `omdb`.

## File map
- `code/backend/app/services/providers/base.py` — `BaseProvider` contract.
- `code/backend/app/services/providers/tmdb.py` — `TMDBProvider` (`search` / `get_details` / `get_images`, TMDB base + image base URLs).
- `code/backend/app/services/providers/tvdb.py` — `TVDBProvider` (auth, 401 refresh, normalization).
- `code/backend/app/services/providers/omdb.py` — `OMDBProvider` (`apikey` query auth, normalization, posters-only artwork).
- `code/backend/app/services/metadata.py` — `CacheService` plus TMDB re-exports.
- `code/backend/app/api/v1/metadata.py` and `code/backend/app/api/v1/matches.py` — provider dependencies, resolver, and `provider` query param.
- `code/backend/tests/conftest.py`, `code/backend/tests/test_tvdb_provider.py`, and `code/backend/tests/test_omdb_provider.py` — provider stubs and offline coverage.
- `.project_documents/DESIGN.md` and `.project_documents/ROADMAP.md` — provider roadmap intent.

## Acceptance criteria
- [x] `BaseProvider` defines the async provider contract with a `provider` identity; `TMDBProvider`, `TVDBProvider`, and `OMDBProvider` implement it.
- [x] `TMDBProvider` is behaviorally unchanged in `providers/tmdb.py` and re-exported from `services/metadata.py` with TMDB base/image URLs.
- [x] `metadata.py` and `matches.py` each define `get_tmdb_provider` returning `TMDBProvider(settings.INITIAL_API_KEY)` and raising 503 when unset; parallel `get_tvdb_provider` and `get_omdb_provider` resolve their keys (env, then Setting row).
- [x] Endpoints depend on the resolved provider via `Depends` and keep TMDB as the default.
- [x] `tests/conftest.py` defines `StubTMDBProvider` / `StubTVDBProvider` / `StubOMDBProvider` and overrides all provider dependencies for both routers.
- [x] TVDB and OMDb are delivered extension adapters; AniList and multi-provider merge remain the extension path.
- [x] `OMDBProvider` sends the key only as the `apikey` query param, normalizes search/details/images to the TMDB shape with `movie|tv` → `movie|series`, serves posters-only artwork, and stores cache rows under provider identity `omdb`; `provider=omdb` dispatches on metadata search/detail/images and matches search with masked `omdb_api_key` settings.