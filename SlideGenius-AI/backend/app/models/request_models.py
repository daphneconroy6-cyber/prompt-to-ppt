"""API request models."""
from __future__ import annotations

import re
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


class PresentationStyle(str, Enum):
    """Theme/style identifiers for the deck."""

    liquid_glass = "liquid_glass"
    corporate_blue = "corporate_blue"
    startup_dark = "startup_dark"
    minimal_white = "minimal_white"
    premium_gradient = "premium_gradient"
    education_clean = "education_clean"
    investor_pitch = "investor_pitch"


class DetailLevel(str, Enum):
    concise = "concise"
    standard = "standard"
    premium = "premium"


class PresentationRequest(BaseModel):
    """Input for `/api/generate-ppt`."""

    topic: str = Field(..., min_length=3, max_length=500)
    title: Optional[str] = Field(default=None, max_length=200)
    audience: Optional[str] = Field(default=None, max_length=200)
    tone: Optional[str] = Field(default=None, max_length=200)
    slide_count: Optional[int] = Field(default=None, ge=1, le=100)
    language: Optional[str] = Field(default=None, max_length=40)
    style: PresentationStyle = Field(default=PresentationStyle.liquid_glass)
    brand_name: Optional[str] = Field(default=None, max_length=80)
    brand_colors: Optional[List[str]] = Field(default=None, max_length=6)

    include_images: bool = Field(default=True)
    include_speaker_notes: bool = Field(default=True)
    include_research: bool = Field(default=True)
    include_citations: bool = Field(default=True)
    output_filename: Optional[str] = Field(default=None, max_length=120)
    detail_level: DetailLevel = Field(default=DetailLevel.premium)

    # Deck aspect ratio is fixed to 16:9 per spec, but allow overriding later.
    slide_format: str = Field(default="16:9")

    @field_validator("brand_colors")
    @classmethod
    def _validate_colors(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return v
        cleaned: List[str] = []
        for c in v:
            if not isinstance(c, str):
                raise ValueError("brand_colors must be a list of hex strings like '#7C3AED'")
            s = c.strip()
            if not _HEX_COLOR_RE.match(s):
                raise ValueError(f"Invalid hex color: {c!r}")
            cleaned.append(s)
        return cleaned

    @field_validator("topic", "title", "audience", "tone", "language", "brand_name")
    @classmethod
    def _strip(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        return v.strip()


class ImproveOutlineRequest(BaseModel):
    """Input for `/api/improve-outline`."""

    topic: str = Field(..., min_length=3, max_length=500)
    audience: Optional[str] = Field(default=None, max_length=200)
    tone: Optional[str] = Field(default=None, max_length=200)
    outline: List[dict] = Field(..., min_length=1, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=2000)
