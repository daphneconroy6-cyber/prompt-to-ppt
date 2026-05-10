"""Slide writer: fills each slide with title, bullets, speaker notes, citations."""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from ..core.config import Settings, get_settings
from ..core.logging import get_logger
from ..models.request_models import PresentationRequest
from ..models.slide_models import (
    DeckStrategy,
    ResearchResult,
    SlideCitation,
    SlideContent,
    SlideOutline,
)
from ..utils.text_utils import clamp_bullets, shorten, truncate_words
from .ai_json import call_grok_json, ensure_dict
from .grok_client import GrokClient
from .model_router import ModelRouter, get_model_router
from .prompt_factory import build_slide_writer_prompt


logger = get_logger("slide_writer")


# Maximum number of concurrent slide writes. Keeps API usage civilized.
_DEFAULT_CONCURRENCY = 3


class SlideWriterService:
    def __init__(
        self,
        client: Optional[GrokClient] = None,
        router: Optional[ModelRouter] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client or GrokClient(self.settings)
        self.router = router or get_model_router()

    async def write_deck(
        self,
        req: PresentationRequest,
        outline: List[SlideOutline],
        *,
        strategy: Optional[DeckStrategy] = None,
        research: Optional[ResearchResult] = None,
        per_slide_research: Optional[Dict[int, Dict[str, Any]]] = None,
        concurrency: int = _DEFAULT_CONCURRENCY,
    ) -> List[SlideContent]:
        """Write every slide in parallel (bounded)."""
        sem = asyncio.Semaphore(max(1, concurrency))
        per_slide_research = per_slide_research or {}

        async def _one(slide: SlideOutline) -> SlideContent:
            async with sem:
                return await self.write_slide(
                    req,
                    slide,
                    strategy=strategy,
                    research=research,
                    per_slide=per_slide_research.get(slide.slide_number),
                )

        results = await asyncio.gather(*(_one(s) for s in outline), return_exceptions=True)
        slides: List[SlideContent] = []
        for outline_slide, res in zip(outline, results):
            if isinstance(res, Exception):
                logger.warning(
                    "Slide writer failed on #{n}: {e}",
                    n=outline_slide.slide_number,
                    e=str(res)[:200],
                )
                slides.append(_fallback_slide(outline_slide, req))
            else:
                slides.append(res)
        # Re-number to stay consistent.
        for i, s in enumerate(slides, start=1):
            s.slide_number = i
        return slides

    async def write_slide(
        self,
        req: PresentationRequest,
        slide: SlideOutline,
        *,
        strategy: Optional[DeckStrategy] = None,
        research: Optional[ResearchResult] = None,
        per_slide: Optional[Dict[str, Any]] = None,
    ) -> SlideContent:
        prompt = build_slide_writer_prompt(
            req,
            slide,
            strategy=strategy,
            research=research,
            per_slide_research=per_slide,
        )
        try:
            data = await call_grok_json(
                self.client,
                self.router,
                model=self.router.writer_model(),
                system_prompt=prompt["system"],
                user_prompt=prompt["user"],
                purpose=f"slide_writer_#{slide.slide_number}",
                temperature=0.55,
                max_tokens=3500,
                schema_hint=(
                    "slide_number, slide_type, title, subtitle, bullets[], body_text, "
                    "speaker_notes, visual_prompt, image_search_query, layout_name, "
                    "emphasis_phrase, footer_text, citations[]"
                ),
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Writer fallback on slide #{n}: {e}", n=slide.slide_number, e=str(exc))
            return _fallback_slide(slide, req)

        return self._parse(slide, data, req, research=research)

    # ---- Parsing ----

    def _parse(
        self,
        outline: SlideOutline,
        data: Any,
        req: PresentationRequest,
        *,
        research: Optional[ResearchResult] = None,
    ) -> SlideContent:
        d = ensure_dict(data)

        title = _clean(d.get("title")) or outline.title or f"Slide {outline.slide_number}"
        title = truncate_words(title, 12).rstrip(".")

        subtitle = _clean(d.get("subtitle"))
        subtitle = truncate_words(subtitle, 16) if subtitle else None

        bullets_raw = d.get("bullets") or []
        if isinstance(bullets_raw, str):
            bullets_raw = [b.strip("-• ") for b in bullets_raw.split("\n") if b.strip()]
        if not isinstance(bullets_raw, list):
            bullets_raw = []
        bullets = clamp_bullets(bullets_raw, max_bullets=4, max_words_per_bullet=14)

        body_text = _clean(d.get("body_text"))
        body_text = shorten(body_text, 480) if body_text else None

        speaker_notes = _clean(d.get("speaker_notes"))
        if req.include_speaker_notes and not speaker_notes:
            speaker_notes = _default_speaker_notes(outline, title)
        if not req.include_speaker_notes:
            speaker_notes = None

        visual_prompt = _clean(d.get("visual_prompt"))
        image_search_query = _clean(d.get("image_search_query")) or (
            ", ".join(outline.image_keywords[:3]) if outline.image_keywords else title
        )

        layout_name = _clean(d.get("layout_name")) or ""
        emphasis_phrase = _clean(d.get("emphasis_phrase")) or None
        if emphasis_phrase:
            emphasis_phrase = truncate_words(emphasis_phrase, 8)

        footer_text = _clean(d.get("footer_text")) or (req.brand_name or "")

        citations = _parse_citations(d.get("citations"), req, research)

        return SlideContent(
            slide_number=outline.slide_number,
            slide_type=outline.slide_type or "content",
            title=title,
            subtitle=subtitle,
            bullets=bullets,
            body_text=body_text,
            speaker_notes=speaker_notes,
            visual_prompt=visual_prompt,
            image_search_query=image_search_query,
            layout_name=layout_name,
            emphasis_phrase=emphasis_phrase,
            footer_text=footer_text,
            citations=citations,
        )


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _clean(v: Any) -> str:
    if isinstance(v, str):
        return v.strip()
    return ""


def _default_speaker_notes(outline: SlideOutline, title: str) -> str:
    bits = [
        outline.key_message or f"Emphasize why '{title}' matters to the audience.",
        outline.content_angle or "Use a concrete, recent example to land the point.",
        outline.speaker_note_intent or "End by connecting this slide to the overall story.",
    ]
    return " ".join(b for b in bits if b)


def _parse_citations(
    raw: Any,
    req: PresentationRequest,
    research: Optional[ResearchResult],
) -> List[SlideCitation]:
    if not req.include_citations:
        return []
    if not isinstance(raw, list):
        return []
    allowed_urls = set()
    if research and research.sources:
        for s in research.sources:
            if s.url:
                allowed_urls.add(s.url.strip())
    citations: List[SlideCitation] = []
    for c in raw:
        if not isinstance(c, dict):
            continue
        url = str(c.get("url") or "").strip()
        title = str(c.get("source_title") or c.get("title") or "").strip()
        if not url or not url.lower().startswith(("http://", "https://")):
            continue
        # If we have a research source list, only allow URLs that appear there.
        if allowed_urls and url not in allowed_urls:
            continue
        if not title:
            title = url
        citations.append(SlideCitation(source_title=title, url=url))
    return citations[:5]


def _fallback_slide(outline: SlideOutline, req: PresentationRequest) -> SlideContent:
    """Produce a safe slide when the writer model fails for this slide."""
    title = outline.title or f"Slide {outline.slide_number}"
    bullets_source = [
        outline.key_message,
        outline.content_angle,
        outline.objective,
        outline.suggested_visual,
    ]
    bullets = clamp_bullets([b for b in bullets_source if b], max_bullets=4, max_words_per_bullet=14)
    if not bullets:
        bullets = [f"Key point about {req.topic}"]
    return SlideContent(
        slide_number=outline.slide_number,
        slide_type=outline.slide_type or "content",
        title=truncate_words(title, 12),
        subtitle=None,
        bullets=bullets,
        body_text=None,
        speaker_notes=(
            _default_speaker_notes(outline, title) if req.include_speaker_notes else None
        ),
        visual_prompt=outline.suggested_visual or None,
        image_search_query=", ".join(outline.image_keywords[:3]) if outline.image_keywords else title,
        layout_name="",
        emphasis_phrase=None,
        footer_text=req.brand_name or "",
        citations=[],
    )
