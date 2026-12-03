import importlib

from fastapi import APIRouter

from app.api.v1 import (
    auth, sources, metadata, matches, settings as settings_router, images, plex,
    cache_refresh, request_log, webhooks as webhooks_router,
)

# ``import`` is a Python keyword, so the router must be loaded by module name.
import_router = importlib.import_module("app.api.v1.import")

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(sources.router, prefix="/sources", tags=["sources"])
api_router.include_router(metadata.router, prefix="/metadata", tags=["metadata"])
api_router.include_router(matches.router, prefix="/matches", tags=["matches"])
api_router.include_router(settings_router.router, prefix="/settings", tags=["settings"])
api_router.include_router(images.router, prefix="/images", tags=["images"])
api_router.include_router(plex.router, prefix="/plex", tags=["plex"])
api_router.include_router(import_router.router, prefix="/import", tags=["import"])
api_router.include_router(cache_refresh.router, prefix="/cache-refresh", tags=["cache-refresh"])
api_router.include_router(request_log.router, prefix="/request-log", tags=["request-log"])
api_router.include_router(webhooks_router.router, prefix="/webhooks", tags=["webhooks"])
