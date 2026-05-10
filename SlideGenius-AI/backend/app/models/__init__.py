"""Pydantic models used across the SlideGenius AI API and pipeline."""

from .request_models import (
    DetailLevel,
    ImproveOutlineRequest,
    PresentationRequest,
    PresentationStyle,
)
from .response_models import (
    DeckContent,
    HealthResponse,
    OutlinePreviewResponse,
    PresentationResponse,
)
from .slide_models import (
    CriticReview,
    DeckStrategy,
    ImageResult,
    ResearchResult,
    ResearchSource,
    SlideCitation,
    SlideContent,
    SlideOutline,
    ThemeConfig,
)

__all__ = [
    # requests
    "DetailLevel",
    "ImproveOutlineRequest",
    "PresentationRequest",
    "PresentationStyle",
    # responses
    "DeckContent",
    "HealthResponse",
    "OutlinePreviewResponse",
    "PresentationResponse",
    # domain
    "CriticReview",
    "DeckStrategy",
    "ImageResult",
    "ResearchResult",
    "ResearchSource",
    "SlideCitation",
    "SlideContent",
    "SlideOutline",
    "ThemeConfig",
]
