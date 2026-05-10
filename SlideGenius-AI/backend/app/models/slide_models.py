"""Domain models used inside the generation pipeline."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- #
# Strategy
# --------------------------------------------------------------------------- #


class DeckStrategy(BaseModel):
    """Output of the planner's strategy pass."""

    audience_profile: str = ""
    presentation_goal: str = ""
    story_arc: str = ""
    tone_map: str = ""
    key_message: str = ""
    call_to_action: str = ""
    visual_direction: str = ""
    slide_category_plan: List[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Research
# --------------------------------------------------------------------------- #


class ResearchSource(BaseModel):
    title: str = ""
    url: str = ""
    publisher: Optional[str] = None
    date: Optional[str] = None
    summary: Optional[str] = None


class ResearchResult(BaseModel):
    topic_summary: str = ""
    key_facts: List[str] = Field(default_factory=list)
    statistics: List[str] = Field(default_factory=list)
    trends: List[str] = Field(default_factory=list)
    sources: List[ResearchSource] = Field(default_factory=list)
    per_slide: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Outline
# --------------------------------------------------------------------------- #


class SlideOutline(BaseModel):
    slide_number: int
    slide_type: str = "content"
    title: str = ""
    objective: str = ""
    key_message: str = ""
    content_angle: str = ""
    suggested_visual: str = ""
    image_keywords: List[str] = Field(default_factory=list)
    chart_needed: bool = False
    speaker_note_intent: str = ""


# --------------------------------------------------------------------------- #
# Slide content
# --------------------------------------------------------------------------- #


class SlideCitation(BaseModel):
    source_title: str
    url: str


class SlideContent(BaseModel):
    slide_number: int
    slide_type: str = "content"
    title: str = ""
    subtitle: Optional[str] = None
    bullets: List[str] = Field(default_factory=list)
    body_text: Optional[str] = None
    speaker_notes: Optional[str] = None
    visual_prompt: Optional[str] = None
    image_search_query: Optional[str] = None
    layout_name: str = "image_left_text_right"
    emphasis_phrase: Optional[str] = None
    footer_text: Optional[str] = None
    citations: List[SlideCitation] = Field(default_factory=list)
    # Populated by image_service / ppt_service after rendering
    image_path: Optional[str] = None
    image_provider: Optional[str] = None
    image_attribution: Optional[str] = None


class DeckContent(BaseModel):
    title: str
    subtitle: Optional[str] = None
    brand_name: str = "SlideGenius AI"
    language: str = "English"
    style: str = "liquid_glass"
    slides: List[SlideContent] = Field(default_factory=list)
    strategy: Optional[DeckStrategy] = None
    research: Optional[ResearchResult] = None


# --------------------------------------------------------------------------- #
# Critic
# --------------------------------------------------------------------------- #


class CriticReview(BaseModel):
    overall_score: float = 0.0
    is_compelling: bool = True
    issues: List[str] = Field(default_factory=list)
    suggested_edits: List[Dict[str, Any]] = Field(default_factory=list)
    revise: bool = False


# --------------------------------------------------------------------------- #
# Theme
# --------------------------------------------------------------------------- #


class ThemeConfig(BaseModel):
    name: str
    background: str = "#050816"
    background_secondary: str = "#0F172A"
    primary: str = "#7C3AED"
    secondary: str = "#06B6D4"
    accent: str = "#F8FAFC"
    muted_text: str = "#CBD5E1"
    card_fill: str = "#0B1225"
    card_border: str = "#94A3B8"
    title_font: str = "Aptos"
    body_font: str = "Aptos"
    fallback_fonts: List[str] = Field(default_factory=lambda: ["Calibri", "Arial"])
    dark: bool = True


# --------------------------------------------------------------------------- #
# Image result
# --------------------------------------------------------------------------- #


class ImageResult(BaseModel):
    path: str
    provider: str
    author: Optional[str] = None
    author_url: Optional[str] = None
    source_url: Optional[str] = None
    query: Optional[str] = None
    is_placeholder: bool = False
    width: Optional[int] = None
    height: Optional[int] = None
