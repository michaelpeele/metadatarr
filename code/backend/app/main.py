from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.core.config import settings
from app.core.database import init_db, engine
from app.api.v1 import api_router
from app.services.auth import AuthService
from app.services.rate_limit import RateLimitMiddleware
from app.services.request_log import RequestLogMiddleware
import logging

logger = logging.getLogger(__name__)

async def seed_initial_api_key() -> str | None:
    """Seed initial API key from env var if provided. Returns plaintext key if generated."""
    if not settings.INITIAL_API_KEY:
        return None
    
    # Import here to avoid circular imports
    from app.core.database import async_session_maker
    async with async_session_maker() as db:
        active_key = await AuthService.get_active_key(db)
        if not active_key:
            plaintext_key, _ = await AuthService.create_api_key(db, initial_key=settings.INITIAL_API_KEY)
            await db.commit()  # persist the new key
            logger.info("Initial API key generated during startup.")
            logger.info("Save this key securely - it will not be shown again.")
            return plaintext_key
        return None

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    # Import here to avoid circular imports, matching seed_initial_api_key style
    from app.core.database import async_session_maker
    from app.services.plex import PlexService
    async with async_session_maker() as db:
        await PlexService(db).get_client_identity()
    initial_key = await seed_initial_api_key()
    if initial_key:
        print(f"\n{'='*60}")
        print("MetaDatarr initial API key was seeded during startup.")
        print(f"Save this key - it will not be shown again!")
        print(f"{'='*60}\n")

    # Start after init_db without awaiting a refresh cycle or any network call.
    from app.services.cache_refresh import start_scheduler, stop_scheduler
    from app.services import request_log
    start_scheduler(app)
    try:
        await request_log.run_startup_purge()
    except Exception as exc:
        logger.warning("Request log startup purge failed (%s)", type(exc).__name__)
    request_log.start_request_log_sweeper(app)
    try:
        yield
    finally:
        # Shutdown: cancel/await the loops before the engine is disposed.
        await request_log.stop_request_log_sweeper(app)
        await stop_scheduler(app)
        await engine.dispose()

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan
)

def _parse_cors_origins(raw: str) -> list[str]:
    origins = [origin.strip() for origin in raw.split(",")]
    origins = [origin for origin in origins if origin]
    if not origins:
        raise ValueError(
            "CORS_ALLOWED_ORIGINS is empty; refusing to start with an empty allow-list "
            "(wildcard '*' is not permitted)."
        )
    return origins

# Per-client rate limiting. Added first so it is the innermost middleware: the
# resulting stack is RequestLogMiddleware -> CORSMiddleware -> RateLimitMiddleware
# -> routes, which lets 429 responses still carry CORS headers.
app.add_middleware(RateLimitMiddleware)

# CORS for local development / UI access, restricted to explicit allowed origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_cors_origins(settings.CORS_ALLOWED_ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request logging is fail-open: a logging failure never turns a request into a 500.
app.add_middleware(RequestLogMiddleware)

app.include_router(api_router, prefix=settings.API_V1_STR)

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": settings.PROJECT_NAME}