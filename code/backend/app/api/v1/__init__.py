from fastapi import APIRouter

from app.api.v1 import auth, sources, metadata, matches, settings as settings_router, images, plex

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(sources.router, prefix="/sources", tags=["sources"])
api_router.include_router(metadata.router, prefix="/metadata", tags=["metadata"])
api_router.include_router(matches.router, prefix="/matches", tags=["matches"])
api_router.include_router(settings_router.router, prefix="/settings", tags=["settings"])
api_router.include_router(images.router, prefix="/images", tags=["images"])
api_router.include_router(plex.router, prefix="/plex", tags=["plex"])