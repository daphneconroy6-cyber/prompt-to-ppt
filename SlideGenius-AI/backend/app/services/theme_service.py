"""Thin wrapper around the ppt.themes registry."""
from __future__ import annotations

from typing import List, Optional

from ..models.slide_models import ThemeConfig
from ..ppt.themes import THEMES, get_theme


class ThemeService:
    def available_styles(self) -> List[str]:
        return sorted(THEMES.keys())

    def resolve(
        self, style: str, brand_colors: Optional[List[str]] = None
    ) -> ThemeConfig:
        return get_theme(style, brand_colors=brand_colors)
