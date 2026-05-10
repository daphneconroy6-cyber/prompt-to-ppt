"""
PPT Service — the top-level orchestrator.

Pipeline:
    1. Validate request
    2. Build strategy   (planner model)
    3. Research         (research model, optional web search + per-slide)
    4. Outline          (planner model)
    5. Write slides     (writer model, parallel)
    6. Critic review + one revision pass (critic model)
    7. Design mapping   (deterministic, with design model fallback)
    8. Fetch images     (Unsplash -> Pexels -> Pixabay -> OpenVerse)
    9. Render PPTX      (python-pptx)
   10. Return filename + download URL
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..core.config import Settings, get_settings
from ..core.exceptions import (
    InvalidRequestError,
    MissingAPIKeyError,
    PPTGenerationError,
)
from ..core.logging import get_logger
from ..models.request_models import PresentationRequest
from ..models.response_models import (
    OutlinePreviewResponse,
    PresentationResponse,
)
from ..models.slide_models import (
    DeckContent,
    DeckStrategy,
    ImageResult,
    ResearchResult,
    SlideContent,
    SlideOutline,
)
from ..ppt.layouts import LAYOUTS
from ..ppt.slide_renderer import SlideRenderer
from .ai_json import call_grok_json, ensure_dict, ensure_list
from .critic_service import CriticService
from .export_service import ExportService
from .grok_client import GrokClient
from .image_service import ImageService
from .model_router import ModelRouter, get_model_router
from .outline_service import OutlineService
from .prompt_factory import build_design_prompt
from .research_service import ResearchService
from .slide_writer_service import SlideWriterService
from .theme_service import ThemeService


logger = get_logger("ppt_service")


class PPTService:
    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        client: Optional[GrokClient] = None,
        router: Optional[ModelRouter] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client or GrokClient(self.settings)
        self.router = router or get_model_router()

        self.research_service = ResearchService(self.client, self.router, self.settings)
        self.outline_service = OutlineService(self.client, self.router, self.settings)
        self.slide_writer = SlideWriterService(self.client, self.router, self.settings)
        self.critic_service = CriticService(self.client, self.router, self.settings)
        self.image_service = ImageService(self.client, self.router, self.settings)
        self.theme_service = ThemeService()
        self.export_service = ExportService(self.settings)

    # ------------------------------------------------------------------ #
    # Public: full pipeline
    # ------------------------------------------------------------------ #

    async def generate_presentation(
        self, req: PresentationRequest
    ) -> PresentationResponse:
        start = time.perf_counter()
        warnings: List[str] = []

        # 1. Validate
        self._validate(req)
        slide_count = self._resolve_slide_count(req)
        self.settings.ensure_directories()

        # 2. Strategy
        try:
            strategy = await self.outline_service.build_strategy(req, slide_count)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Strategy pass failed; continuing with defaults. {e}", e=str(exc))
            warnings.append("Strategy pass failed; used defaults.")
            strategy = DeckStrategy()

        # 3. Research (optional)
        research: Optional[ResearchResult] = None
        if req.include_research:
            try:
                research = await self.research_service.research_topic(req)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Research pass failed. {e}", e=str(exc))
                warnings.append("Research failed; continuing without sources.")
                research = None

        # 4. Outline
        try:
            deck_title, deck_subtitle, outline = await self.outline_service.build_outline(
                req, slide_count, strategy, research
            )
        except MissingAPIKeyError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise PPTGenerationError(
                f"Outline generation failed: {exc}", details={"stage": "outline"}
            ) from exc

        # 4b. Per-slide research
        per_slide_research: Dict[int, Dict[str, Any]] = {}
        if (
            req.include_research
            and research is not None
            and self.settings.per_slide_research_enabled
        ):
            for s in outline:
                if s.slide_type in {"title", "thank_you", "references", "agenda", "section_divider"}:
                    continue
                try:
                    data = await self.research_service.research_slide(req, s)
                    if data:
                        per_slide_research[s.slide_number] = data
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Per-slide research skipped for #{n}: {e}",
                                 n=s.slide_number, e=str(exc)[:120])
                    continue

        # 5. Write slides
        try:
            slides = await self.slide_writer.write_deck(
                req,
                outline,
                strategy=strategy,
                research=research,
                per_slide_research=per_slide_research,
            )
        except MissingAPIKeyError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise PPTGenerationError(
                f"Slide writer failed: {exc}", details={"stage": "write"}
            ) from exc

        # 6. Critic review + one revision pass
        try:
            review = await self.critic_service.review(slides)
            if review.revise or review.suggested_edits:
                slides = self.critic_service.apply_edits(slides, review)
                logger.info(
                    "Applied {n} critic edits; overall_score={s}",
                    n=len(review.suggested_edits), s=review.overall_score,
                )
        except Exception as exc:  # noqa: BLE001
            logger.debug("Critic pass skipped: {e}", e=str(exc)[:120])

        # 7. Design mapping (deterministic, AI-assisted fallback)
        await self._assign_layouts(req, slides, warnings)

        # 8. Images
        images: Dict[int, Optional[ImageResult]] = {}
        if req.include_images:
            try:
                images = await self.image_service.fetch_for_deck(slides)
                self._attach_image_meta(slides, images)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Image fetch failed globally: {e}", e=str(exc))
                warnings.append("Images unavailable; placeholders used.")
                images = {}

        # 9. Build deck container
        deck = DeckContent(
            title=deck_title,
            subtitle=deck_subtitle,
            brand_name=req.brand_name or self.settings.default_brand_name,
            language=req.language or self.settings.default_language,
            style=req.style.value if hasattr(req.style, "value") else str(req.style),
            slides=slides,
            strategy=strategy,
            research=research,
        )

        # 10. Render
        try:
            filename = self.export_service.build_filename(
                brand_name=deck.brand_name,
                topic=req.topic,
                override=req.output_filename,
            )
            out_path = self.export_service.output_path_for(filename)
            theme = self.theme_service.resolve(deck.style, brand_colors=req.brand_colors)
            renderer = SlideRenderer(theme, self.settings.temp_image_path)
            renderer.render(
                deck,
                output_path=out_path,
                images=images,
                include_speaker_notes=req.include_speaker_notes,
                include_references_slide=req.include_citations,
            )
        except Exception as exc:  # noqa: BLE001
            raise PPTGenerationError(
                f"PPTX rendering failed: {exc}", details={"stage": "render"}
            ) from exc

        elapsed = round(time.perf_counter() - start, 2)
        return PresentationResponse(
            filename=filename,
            download_url=self.export_service.download_url_for(filename),
            slide_count=len(deck.slides),
            generation_time_seconds=elapsed,
            used_research=bool(research and (research.key_facts or research.sources)),
            used_images=any(
                (img is not None and not img.is_placeholder) for img in images.values()
            ),
            warnings=warnings,
            style=deck.style,
            title=deck.title,
        )

    # ------------------------------------------------------------------ #
    # Public: outline-only preview
    # ------------------------------------------------------------------ #

    async def preview_outline(
        self, req: PresentationRequest
    ) -> OutlinePreviewResponse:
        start = time.perf_counter()
        self._validate(req)
        slide_count = self._resolve_slide_count(req)

        strategy = await self.outline_service.build_strategy(req, slide_count)
        research = None
        if req.include_research:
            try:
                research = await self.research_service.research_topic(req)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Outline preview research failed: {e}", e=str(exc)[:120])
        deck_title, _subtitle, outline = await self.outline_service.build_outline(
            req, slide_count, strategy, research
        )
        return OutlinePreviewResponse(
            topic=req.topic,
            title=deck_title or req.title or req.topic,
            slide_count=len(outline),
            outline=outline,
            strategy=strategy.model_dump() if strategy else None,
            generation_time_seconds=round(time.perf_counter() - start, 2),
        )

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #

    def _validate(self, req: PresentationRequest) -> None:
        if not req.topic or len(req.topic.strip()) < 3:
            raise InvalidRequestError("Topic is required (min 3 chars).")
        if not self.settings.has_xai_key():
            raise MissingAPIKeyError(
                "XAI_API_KEY is missing. Set it in your .env file.",
                details={"env_var": "XAI_API_KEY"},
            )
        # Validate style exists in the registry.
        available = set(self.theme_service.available_styles())
        style_value = req.style.value if hasattr(req.style, "value") else str(req.style)
        if style_value not in available:
            raise InvalidRequestError(
                f"Unknown style {style_value!r}. Available: {sorted(available)}"
            )

    def _resolve_slide_count(self, req: PresentationRequest) -> int:
        target = req.slide_count or self.settings.default_slide_count
        lo = max(1, self.settings.min_slide_count)
        hi = max(lo, self.settings.max_slide_count)
        return max(lo, min(hi, int(target)))

    async def _assign_layouts(
        self,
        req: PresentationRequest,
        slides: List[SlideContent],
        warnings: List[str],
    ) -> None:
        """
        Assign a valid layout_name to each slide.

        Strategy:
        - Keep AI-writer layout if it's valid.
        - Otherwise fill with deterministic mapping.
        - Finally, ask the design model for a second opinion (cheap, best-effort).
        """
        # Deterministic fill
        for idx, s in enumerate(slides, start=1):
            if s.layout_name not in LAYOUTS:
                from ..ppt.layouts import pick_layout_for_slide
                s.layout_name = pick_layout_for_slide(
                    s, is_first=(idx == 1), is_last=(idx == len(slides))
                )

        # Optional AI refinement
        try:
            outline_for_design = [
                {
                    "slide_number": s.slide_number,
                    "slide_type": s.slide_type,
                    "title": s.title,
                    "bullets": s.bullets[:3],
                    "current_layout": s.layout_name,
                }
                for s in slides
            ]
            prompt = build_design_prompt(
                outline_for_design,
                style=req.style.value if hasattr(req.style, "value") else str(req.style),
            )
            data = await call_grok_json(
                self.client,
                self.router,
                model=self.router.design_model(),
                system_prompt=prompt["system"],
                user_prompt=prompt["user"],
                purpose="design_mapping",
                temperature=0.2,
                max_tokens=2500,
                schema_hint="layouts[]",
            )
            d = ensure_dict(data)
            mapping = d.get("layouts") or []
            if not isinstance(mapping, list):
                mapping = []
            by_number = {s.slide_number: s for s in slides}
            for item in mapping:
                if not isinstance(item, dict):
                    continue
                try:
                    n = int(item.get("slide_number"))
                except (TypeError, ValueError):
                    continue
                layout = str(item.get("layout_name") or "").strip()
                if layout in LAYOUTS and n in by_number:
                    by_number[n].layout_name = layout
        except Exception as exc:  # noqa: BLE001
            logger.debug("Design AI pass skipped: {e}", e=str(exc)[:120])
            warnings.append("Design AI pass skipped; deterministic mapping used.")

    def _attach_image_meta(
        self,
        slides: List[SlideContent],
        images: Dict[int, Optional[ImageResult]],
    ) -> None:
        for s in slides:
            img = images.get(s.slide_number)
            if img is None:
                continue
            s.image_path = img.path or None
            s.image_provider = img.provider
            parts = []
            if img.author:
                parts.append(img.author)
            if img.provider and img.provider != "placeholder":
                parts.append(f"via {img.provider.capitalize()}")
            s.image_attribution = " · ".join(parts) if parts else None
