"""`GET /api/health` — liveness + basic config status (no secrets)."""
from __future__ import annotations

from fastapi import APIRouter

from ... import __version__
from ...core.config import get_settings
from ...models.response_models import HealthResponse


router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    dirs = {
        "output": settings.output_path.exists(),
        "uploads": settings.upload_path.exists(),
        "temp_images": settings.temp_image_path.exists(),
        "cache": settings.cache_path.exists(),
    }
    providers = []
    if settings.unsplash_access_key:
        providers.append("unsplash")
    if settings.pexels_api_key:
        providers.append("pexels")
    if settings.pixabay_api_key:
        providers.append("pixabay")
    if settings.openverse_client_id and settings.openverse_client_secret:
        providers.append("openverse")

    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        app_env=settings.app_env,
        version=__version__,
        xai_key_configured=settings.has_xai_key(),
        image_providers_configured=providers,
        directories=dirs,
    )
