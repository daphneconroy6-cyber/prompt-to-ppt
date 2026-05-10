"""API response models."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from .slide_models import DeckContent as _DeckContent
from .slide_models import SlideOutline


# Re-export for convenience (routes use `from .response_models import DeckContent`)
DeckContent = _DeckContent


class HealthResponse(BaseModel):
    status: str = "ok"
    app_name: str
    app_env: str
    version: str
    xai_key_configured: bool
    image_providers_configured: List[str] = Field(default_factory=list)
    directories: Dict[str, bool] = Field(default_factory=dict)


class PresentationResponse(BaseModel):
    filename: str
    download_url: str
    slide_count: int
    generation_time_seconds: float
    used_research: bool
    used_images: bool
    warnings: List[str] = Field(default_factory=list)
    style: Optional[str] = None
    title: Optional[str] = None


class OutlinePreviewResponse(BaseModel):
    topic: str
    title: str
    slide_count: int
    outline: List[SlideOutline]
    strategy: Optional[Dict[str, Any]] = None
    generation_time_seconds: float
