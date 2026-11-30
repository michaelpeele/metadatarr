from fastapi import APIRouter, Depends, HTTPException, Path, Response
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
import httpx
import os
from pathlib import Path as FilePath

from app.core.database import get_db
from app.core.security import get_current_api_key
from app.core.config import settings
from app.core.validation import (
    MAX_IMAGE_PATH_LENGTH,
    VALID_IMAGE_SIZES,
    is_valid_image_size,
    normalize_image_path,
)
from app.services.metadata import CacheService, TMDB_IMAGE_BASE_URL

router = APIRouter()

async def download_image(image_path: str, size: str) -> tuple[bytes, str]:
    """Download image from TMDB."""
    url = f"{TMDB_IMAGE_BASE_URL}/{size}{image_path}"
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url)
        response.raise_for_status()
        
        content_type = response.headers.get("content-type", "image/jpeg")
        return response.content, content_type

@router.get("/{size}/{image_path:path}")
async def get_image(
    size: str = Path(..., description="Image size (w92, w154, w185, w342, w500, w780, original)"),
    image_path: str = Path(..., min_length=1, max_length=MAX_IMAGE_PATH_LENGTH, description="TMDB image path (e.g., /xBHvZcjRiWyobQ9kxBhO6B2dtRI.jpg)"),
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """
    Proxy and cache images from TMDB.
    
    Example: GET /v1/images/w500/xBHvZcjRiWyobQ9kxBhO6B2dtRI.jpg
    """
    if not is_valid_image_size(size):
        raise HTTPException(status_code=422, detail=f"Invalid size. Valid sizes: {', '.join(sorted(VALID_IMAGE_SIZES))}")

    try:
        image_path = normalize_image_path(image_path)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


    cache_service = CacheService(db)
    
    # Check cache first
    cached_image = await cache_service.get_cached_image_info(image_path)
    if cached_image and os.path.exists(cached_image.file_path):
        return FileResponse(
            path=cached_image.file_path,
            media_type=cached_image.content_type,
            headers={
                "Cache-Control": "public, max-age=86400",
                "X-Cache": "HIT"
            }
        )
    
    # Download from TMDB
    try:
        image_data, content_type = await download_image(image_path, size)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise HTTPException(status_code=404, detail="Image not found")
        raise HTTPException(status_code=502, detail="Failed to fetch image from TMDB")
    
    # Save to disk
    cache_dir = FilePath(settings.IMAGE_CACHE_DIR)
    cache_dir.mkdir(parents=True, exist_ok=True)
    
    # Create subdirectory structure based on image path
    # e.g., /xBHvZcjRiWyobQ9kxBhO6B2dtRI.jpg -> x/xBHvZcjRiWyobQ9kxBhO6B2dtRI.jpg
    sanitized_path = image_path.lstrip("/")
    first_char = sanitized_path[0] if sanitized_path else "misc"
    size_dir = cache_dir / size / first_char
    size_dir.mkdir(parents=True, exist_ok=True)
    
    local_file = size_dir / sanitized_path.replace("/", "_")
    local_file.write_bytes(image_data)
    
    # Cache metadata
    await cache_service.set_cached_image(
        image_path=image_path,
        provider="tmdb",
        content_type=content_type,
        file_size=len(image_data),
        file_path=str(local_file)
    )
    
    return Response(
        content=image_data,
        media_type=content_type,
        headers={
            "Cache-Control": "public, max-age=86400",
            "X-Cache": "MISS"
        }
    )
