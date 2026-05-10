"""Theme definitions for SlideGenius AI."""
from __future__ import annotations

from typing import Dict, List, Optional

from ..models.slide_models import ThemeConfig


# ----------------------------------------------------------------------------
# Base themes
# ----------------------------------------------------------------------------

THEMES: Dict[str, ThemeConfig] = {
    "liquid_glass": ThemeConfig(
        name="liquid_glass",
        background="#050816",
        background_secondary="#0F172A",
        primary="#7C3AED",
        secondary="#06B6D4",
        accent="#F8FAFC",
        muted_text="#CBD5E1",
        card_fill="#0B1225",
        card_border="#334155",
        title_font="Aptos",
        body_font="Aptos",
        fallback_fonts=["Calibri", "Arial"],
        dark=True,
    ),
    "corporate_blue": ThemeConfig(
        name="corporate_blue",
        background="#FFFFFF",
        background_secondary="#EEF2FF",
        primary="#1E3A8A",
        secondary="#2563EB",
        accent="#0F172A",
        muted_text="#475569",
        card_fill="#F8FAFC",
        card_border="#CBD5E1",
        title_font="Aptos",
        body_font="Aptos",
        fallback_fonts=["Calibri", "Arial"],
        dark=False,
    ),
    "startup_dark": ThemeConfig(
        name="startup_dark",
        background="#0A0A0A",
        background_secondary="#111111",
        primary="#10B981",
        secondary="#F59E0B",
        accent="#FFFFFF",
        muted_text="#9CA3AF",
        card_fill="#151515",
        card_border="#2A2A2A",
        title_font="Aptos",
        body_font="Aptos",
        fallback_fonts=["Calibri", "Arial"],
        dark=True,
    ),
    "minimal_white": ThemeConfig(
        name="minimal_white",
        background="#FFFFFF",
        background_secondary="#F8FAFC",
        primary="#111827",
        secondary="#6B7280",
        accent="#111827",
        muted_text="#6B7280",
        card_fill="#F8FAFC",
        card_border="#E5E7EB",
        title_font="Aptos",
        body_font="Aptos",
        fallback_fonts=["Calibri", "Arial"],
        dark=False,
    ),
    "premium_gradient": ThemeConfig(
        name="premium_gradient",
        background="#1E1B4B",
        background_secondary="#312E81",
        primary="#F472B6",
        secondary="#FBBF24",
        accent="#FFFFFF",
        muted_text="#E0E7FF",
        card_fill="#2E1065",
        card_border="#6D28D9",
        title_font="Aptos",
        body_font="Aptos",
        fallback_fonts=["Calibri", "Arial"],
        dark=True,
    ),
    "education_clean": ThemeConfig(
        name="education_clean",
        background="#FFFFFF",
        background_secondary="#F0F9FF",
        primary="#0284C7",
        secondary="#F97316",
        accent="#0F172A",
        muted_text="#475569",
        card_fill="#F0F9FF",
        card_border="#BAE6FD",
        title_font="Aptos",
        body_font="Aptos",
        fallback_fonts=["Calibri", "Arial"],
        dark=False,
    ),
    "investor_pitch": ThemeConfig(
        name="investor_pitch",
        background="#0F172A",
        background_secondary="#1E293B",
        primary="#38BDF8",
        secondary="#F472B6",
        accent="#F8FAFC",
        muted_text="#94A3B8",
        card_fill="#1E293B",
        card_border="#334155",
        title_font="Aptos",
        body_font="Aptos",
        fallback_fonts=["Calibri", "Arial"],
        dark=True,
    ),
}


def get_theme(
    style: str,
    brand_colors: Optional[List[str]] = None,
) -> ThemeConfig:
    """
    Return a theme by name (defaults to liquid_glass) with optional brand-color overrides.
    brand_colors order: [primary, secondary, accent].
    """
    base = THEMES.get(style) or THEMES["liquid_glass"]
    theme = base.model_copy(deep=True)
    if brand_colors:
        if len(brand_colors) >= 1 and brand_colors[0]:
            theme.primary = brand_colors[0]
        if len(brand_colors) >= 2 and brand_colors[1]:
            theme.secondary = brand_colors[1]
        if len(brand_colors) >= 3 and brand_colors[2]:
            # Third brand color overrides background when dark-on-dark is intended.
            theme.background = brand_colors[2]
    return theme
