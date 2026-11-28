# FastAPI scaffold with SQLAlchemy + SQLite — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for FastAPI project scaffold with SQLAlchemy + SQLite.

## Goal
Capture the existing FastAPI + async SQLAlchemy 2.x + aiosqlite/SQLite backend scaffold as an explicit, linked plan. This is a documentation-only change: no source or runtime code is modified.

## Requirements
- FastAPI app is created with a `lifespan` that runs `init_db()` on startup and `engine.dispose()` on shutdown.
- Async engine is built from `settings.DATABASE_URL` (default `sqlite+aiosqlite:////data/metadatarr.db`).
- `async_sessionmaker` is configured with `expire_on_commit=False`.
- `get_db` is an async dependency that yields an `AsyncSession`.
- Declarative `Base` is defined in `app/models/__init__.py`.
- Models present: `Setting`, `ApiKey`, `CachedMetadata`, `CachedImage`, `ManualMatch`, `RegisteredSource`.
- pydantic-settings `Settings` reads `.env` (case-sensitive, `extra="ignore"`).
- CORS middleware is added to the app.
- `GET /health` is exposed.
- Router is mounted under `settings.API_V1_STR` (`/v1`).
- Dependencies come from `code/backend/requirements.txt`: fastapi, uvicorn[standard], sqlalchemy, aiosqlite, pydantic, pydantic-settings, httpx, passlib[bcrypt], bcrypt, python-multipart, cryptography.

## File map
- `code/backend/app/main.py` — app factory, lifespan, CORS, router mount, `/health`.
- `code/backend/app/core/config.py` — pydantic-settings `Settings` reading `.env`.
- `code/backend/app/core/database.py` — async engine, session maker, `init_db`, `get_db`.
- `code/backend/app/models/__init__.py` — declarative `Base` and ORM models.
- `code/backend/requirements.txt` — backend dependency pins.

## Acceptance criteria
- [ ] `main.py` creates the FastAPI app with a `lifespan` running `init_db()` on startup and `engine.dispose()` on shutdown.
- [ ] `database.py` builds an async engine from `settings.DATABASE_URL` (default `sqlite+aiosqlite:////data/metadatarr.db`).
- [ ] `database.py` configures `async_sessionmaker` with `expire_on_commit=False`.
- [ ] `database.py` exposes `get_db` as an async dependency yielding an `AsyncSession`.
- [ ] `models/__init__.py` defines declarative `Base` and models `Setting`, `ApiKey`, `CachedMetadata`, `CachedImage`, `ManualMatch`, `RegisteredSource`.
- [ ] `config.py` defines pydantic-settings `Settings` reading `.env` (case-sensitive, `extra="ignore"`).
- [ ] `main.py` adds CORS middleware and exposes `GET /health`.
- [ ] `main.py` mounts the router under `settings.API_V1_STR` (`/v1`).
- [ ] `requirements.txt` pins fastapi, uvicorn[standard], sqlalchemy, aiosqlite, pydantic, pydantic-settings, httpx, passlib[bcrypt], bcrypt, python-multipart, cryptography.