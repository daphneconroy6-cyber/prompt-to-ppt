"""
Top-level slide renderer: creates a python-pptx Presentation, applies theme,
and renders each slide via the layouts registry.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from pptx import Presentation
from pptx.util import Emu

from ..core.logging import get_logger
from ..models.slide_models import DeckContent, ImageResult, ThemeConfig
from .components import SLIDE_HEIGHT_EMU, SLIDE_WIDTH_EMU, SlideComponents
from .layouts import RenderContext, pick_layout_for_slide, render_layout
from .notes import set_speaker_notes


logger = get_logger("slide_renderer")


class SlideRenderer:
    def __init__(self, theme: ThemeConfig, temp_dir: Path) -> None:
        self.theme = theme
        self.temp_dir = Path(temp_dir)
        self.components = SlideComponents(theme, self.temp_dir)

    def render(
        self,
        deck: DeckContent,
        *,
        output_path: Path,
        images: Optional[Dict[int, Optional[ImageResult]]] = None,
        include_speaker_notes: bool = True,
        include_references_slide: bool = True,
    ) -> Path:
        prs = Presentation()
        prs.slide_width = Emu(SLIDE_WIDTH_EMU)
        prs.slide_height = Emu(SLIDE_HEIGHT_EMU)

        images = images or {}
        total = len(deck.slides)
        deck_title = deck.title or (deck.slides[0].title if deck.slides else "Presentation")
        deck_subtitle = deck.subtitle

        # If we need a references slide but don't have one and citations exist, add it.
        need_refs = (
            include_references_slide
            and any(s.citations for s in deck.slides)
            and not any(
                (s.slide_type == "references") or (s.layout_name == "references")
                for s in deck.slides
            )
        )

        slides_to_render = list(deck.slides)
        if need_refs:
            from ..models.slide_models import SlideContent
            slides_to_render.append(
                SlideContent(
                    slide_number=len(slides_to_render) + 1,
                    slide_type="references",
                    title="References",
                    layout_name="references",
                    footer_text=deck.brand_name,
                )
            )
            total = len(slides_to_render)

        # Re-number to be consistent with rendered order.
        for i, s in enumerate(slides_to_render, start=1):
            s.slide_number = i

        blank_layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[5]

        for idx, slide_content in enumerate(slides_to_render, start=1):
            pptx_slide = prs.slides.add_slide(blank_layout)

            # Background
            self.components.add_gradient_background(
                pptx_slide, variant=slide_content.slide_type or str(idx)
            )

            layout_name = pick_layout_for_slide(
                slide_content,
                is_first=(idx == 1),
                is_last=(idx == total),
            )
            slide_content.layout_name = layout_name

            image = images.get(slide_content.slide_number)

            ctx = RenderContext(
                components=self.components,
                slide_content=slide_content,
                theme=self.theme,
                image=image,
                brand_name=deck.brand_name,
                slide_number=idx,
                total_slides=total,
                include_speaker_notes=include_speaker_notes,
                all_slides=slides_to_render,
                deck_title=deck_title,
                deck_subtitle=deck_subtitle,
            )

            try:
                render_layout(layout_name, pptx_slide, ctx)
            except Exception as exc:  # noqa: BLE001
                logger.error(
                    "Layout {l} failed on slide #{n}: {e}. Falling back.",
                    l=layout_name,
                    n=idx,
                    e=str(exc)[:200],
                )
                # Minimal recovery: draw a title-only variant.
                try:
                    render_layout("image_left_text_right", pptx_slide, ctx)
                except Exception as exc2:  # noqa: BLE001
                    logger.error("Fallback layout also failed on #{n}: {e}", n=idx, e=str(exc2))

            if include_speaker_notes:
                set_speaker_notes(pptx_slide, slide_content.speaker_notes)

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        prs.save(str(output_path))
        return output_path
