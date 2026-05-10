"""
Layout renderers — one function per `layout_name`.

Each layout takes the shared rendering context and lays out text + image
panels inside the 13.333" x 7.5" (16:9) canvas defined in components.py.

The router `pick_layout_for_slide` maps a slide to a layout deterministically
when the AI writer didn't supply a `layout_name` (or the name wasn't valid).
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable, Dict, List, Optional

from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Pt

from ..models.slide_models import ImageResult, SlideContent, ThemeConfig
from ..utils.text_utils import truncate_words
from .components import (
    MARGIN_X,
    MARGIN_Y,
    SLIDE_HEIGHT_EMU,
    SLIDE_WIDTH_EMU,
    SlideComponents,
)


# --------------------------------------------------------------------------- #
# Render context
# --------------------------------------------------------------------------- #


class RenderContext:
    """Passed to each layout function."""

    def __init__(
        self,
        *,
        components: SlideComponents,
        slide_content: SlideContent,
        theme: ThemeConfig,
        image: Optional[ImageResult],
        brand_name: str,
        slide_number: int,
        total_slides: int,
        include_speaker_notes: bool,
        all_slides: List[SlideContent],
        deck_title: str,
        deck_subtitle: Optional[str],
    ) -> None:
        self.components = components
        self.slide_content = slide_content
        self.theme = theme
        self.image = image
        self.brand_name = brand_name
        self.slide_number = slide_number
        self.total_slides = total_slides
        self.include_speaker_notes = include_speaker_notes
        self.all_slides = all_slides
        self.deck_title = deck_title
        self.deck_subtitle = deck_subtitle

    @property
    def image_path(self) -> Optional[str]:
        if self.image and self.image.path:
            return self.image.path
        return None

    @property
    def image_provider(self) -> Optional[str]:
        return self.image.provider if self.image else None

    @property
    def image_author(self) -> Optional[str]:
        return self.image.author if self.image else None


LayoutFn = Callable[[object, RenderContext], None]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


_CONTENT_TOP = MARGIN_Y + Emu(180000)  # slight inset after title


def _content_area() -> tuple[int, int, int, int]:
    left = int(MARGIN_X)
    top = int(_CONTENT_TOP + Emu(1200000))  # below a standard title band
    width = int(SLIDE_WIDTH_EMU - 2 * MARGIN_X)
    height = int(SLIDE_HEIGHT_EMU - top - Emu(520000))
    return left, top, width, height


def _draw_standard_title(
    slide,
    ctx: RenderContext,
    *,
    size: int = 36,
    emphasize: bool = True,
) -> None:
    title = ctx.slide_content.title or ""
    ctx.components.add_title(
        slide,
        title,
        left=int(MARGIN_X),
        top=int(MARGIN_Y),
        width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
        height=int(Emu(1100000)),
        size=size,
        bold=True,
    )
    # Subtle accent bar under title
    if emphasize:
        ctx.components.add_accent_bar(
            slide,
            left=int(MARGIN_X),
            top=int(MARGIN_Y + Emu(1050000)),
            width=int(Emu(900000)),
            height=int(Emu(70000)),
        )


def _draw_footer(slide, ctx: RenderContext) -> None:
    footer = ctx.slide_content.footer_text or ctx.brand_name or ""
    ctx.components.add_footer(
        slide,
        footer,
        slide_number=ctx.slide_number,
        total=ctx.total_slides,
    )


# --------------------------------------------------------------------------- #
# Layouts
# --------------------------------------------------------------------------- #


def render_title_hero(slide, ctx: RenderContext) -> None:
    c = ctx.components
    # Big centered title
    title = ctx.deck_title or ctx.slide_content.title
    subtitle = ctx.deck_subtitle or ctx.slide_content.subtitle or ""

    c.add_title(
        slide,
        title,
        left=int(MARGIN_X),
        top=int(Emu(1800000)),
        width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
        height=int(Emu(1700000)),
        size=54,
        bold=True,
        align=PP_ALIGN.LEFT,
    )
    if subtitle:
        c.add_subtitle(
            slide,
            truncate_words(subtitle, 18),
            left=int(MARGIN_X),
            top=int(Emu(3550000)),
            width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
            height=int(Emu(900000)),
            size=24,
        )
    # Accent bar
    c.add_accent_bar(
        slide,
        left=int(MARGIN_X),
        top=int(Emu(1700000)),
        width=int(Emu(1400000)),
        height=int(Emu(80000)),
    )
    # Brand + date at bottom
    date_str = datetime.utcnow().strftime("%B %Y")
    c.safe_add_textbox(
        slide,
        text=f"{ctx.brand_name}   ·   {date_str}",
        left=int(MARGIN_X),
        top=int(SLIDE_HEIGHT_EMU - Emu(700000)),
        width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
        height=int(Emu(300000)),
        size=14,
        color=ctx.theme.muted_text,
        bold=False,
        align=PP_ALIGN.LEFT,
    )


def render_agenda_cards(slide, ctx: RenderContext) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx, size=36)
    items = ctx.slide_content.bullets or []
    if not items:
        # Derive agenda from top-level slide types in deck.
        items = [s.title for s in ctx.all_slides[1:7] if s.slide_type != "agenda"][:6]

    n = max(1, len(items))
    cols = 2 if n >= 4 else 1
    rows = (n + cols - 1) // cols

    left0, top0, w0, h0 = _content_area()
    gap_x = Emu(180000)
    gap_y = Emu(180000)
    card_w = (w0 - (cols - 1) * int(gap_x)) // cols
    card_h = (h0 - (rows - 1) * int(gap_y)) // rows

    for idx, text in enumerate(items[: cols * rows]):
        r, cc = divmod(idx, cols)
        x = left0 + cc * (card_w + int(gap_x))
        y = top0 + r * (card_h + int(gap_y))
        c.add_glass_card(slide, left=x, top=y, width=card_w, height=card_h, opacity=0.35)

        # Number badge
        c.add_accent_bar(
            slide,
            left=x + Emu(120000),
            top=y + Emu(120000),
            width=Emu(280000),
            height=Emu(280000),
        )
        c.safe_add_textbox(
            slide,
            text=str(idx + 1),
            left=x + Emu(120000),
            top=y + Emu(110000),
            width=Emu(280000),
            height=Emu(300000),
            size=16,
            color=ctx.theme.accent,
            bold=True,
            align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.MIDDLE,
        )
        # Text
        c.safe_add_textbox(
            slide,
            text=truncate_words(text, 14),
            left=x + Emu(480000),
            top=y + Emu(110000),
            width=card_w - Emu(600000),
            height=card_h - Emu(220000),
            size=20,
            color=ctx.theme.accent,
            bold=True,
            align=PP_ALIGN.LEFT,
            anchor=MSO_ANCHOR.MIDDLE,
        )


def render_section_divider(slide, ctx: RenderContext) -> None:
    c = ctx.components
    label = (ctx.slide_content.emphasis_phrase or "Section").upper()
    c.safe_add_textbox(
        slide,
        text=label,
        left=int(MARGIN_X),
        top=int(Emu(2700000)),
        width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
        height=int(Emu(400000)),
        size=14,
        color=ctx.theme.primary,
        bold=True,
        align=PP_ALIGN.LEFT,
    )
    c.add_title(
        slide,
        ctx.slide_content.title,
        left=int(MARGIN_X),
        top=int(Emu(3100000)),
        width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
        height=int(Emu(1200000)),
        size=48,
        bold=True,
    )
    if ctx.slide_content.subtitle:
        c.add_subtitle(
            slide,
            ctx.slide_content.subtitle,
            left=int(MARGIN_X),
            top=int(Emu(4400000)),
            width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
            height=int(Emu(600000)),
            size=20,
        )


def _render_image_text(slide, ctx: RenderContext, *, image_on_left: bool) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx)
    left0, top0, w0, h0 = _content_area()
    gap = Emu(260000)
    half = (w0 - int(gap)) // 2

    if image_on_left:
        img_box = (left0, top0, half, h0)
        text_box = (left0 + half + int(gap), top0, half, h0)
    else:
        text_box = (left0, top0, half, h0)
        img_box = (left0 + half + int(gap), top0, half, h0)

    c.add_image(slide, ctx.image_path, left=img_box[0], top=img_box[1], width=img_box[2], height=img_box[3])
    # Body card
    c.add_glass_card(slide, left=text_box[0], top=text_box[1], width=text_box[2], height=text_box[3], opacity=0.25)
    inner_pad = Emu(200000)
    c.add_bullets(
        slide,
        ctx.slide_content.bullets,
        left=text_box[0] + int(inner_pad),
        top=text_box[1] + int(inner_pad),
        width=text_box[2] - 2 * int(inner_pad),
        height=text_box[3] - 2 * int(inner_pad),
        size=20,
    )
    # Image credit
    c.add_image_credit(
        slide,
        left=img_box[0],
        top=img_box[1] + img_box[3] + Emu(40000),
        width=img_box[2],
        provider=ctx.image_provider,
        author=ctx.image_author,
    )


def render_image_left_text_right(slide, ctx: RenderContext) -> None:
    _render_image_text(slide, ctx, image_on_left=True)


def render_image_right_text_left(slide, ctx: RenderContext) -> None:
    _render_image_text(slide, ctx, image_on_left=False)


def render_big_number_stats(slide, ctx: RenderContext) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx)
    left0, top0, w0, h0 = _content_area()

    # Pull up to 3 "numbers" from bullets by extracting first numeric-ish token.
    stats: List[tuple[str, str]] = []
    for b in ctx.slide_content.bullets[:3]:
        number, label = _split_number_label(b)
        stats.append((number, label))
    if not stats:
        stats = [(ctx.slide_content.emphasis_phrase or "★", ctx.slide_content.title or "")]

    cols = len(stats)
    gap_x = Emu(200000)
    card_w = (w0 - (cols - 1) * int(gap_x)) // cols
    card_h = h0

    for i, (num, label) in enumerate(stats):
        x = left0 + i * (card_w + int(gap_x))
        c.add_glass_card(slide, left=x, top=top0, width=card_w, height=card_h, opacity=0.32)
        c.safe_add_textbox(
            slide,
            text=num,
            left=x,
            top=top0 + Emu(260000),
            width=card_w,
            height=Emu(1600000),
            size=72,
            color=ctx.theme.primary,
            bold=True,
            align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.MIDDLE,
        )
        c.safe_add_textbox(
            slide,
            text=truncate_words(label, 14),
            left=x + Emu(140000),
            top=top0 + Emu(2100000),
            width=card_w - Emu(280000),
            height=card_h - Emu(2300000),
            size=18,
            color=ctx.theme.accent,
            bold=False,
            align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.TOP,
        )


def _split_number_label(text: str) -> tuple[str, str]:
    import re
    if not text:
        return ("★", "")
    m = re.match(r"\s*([-+]?\$?\d[\d.,]*%?\s*[A-Za-z]*)\s*[:\-–—]?\s*(.*)", text)
    if m:
        num = m.group(1).strip() or "★"
        label = m.group(2).strip() or text.strip()
        return num, label
    return ("★", text.strip())


def render_three_cards(slide, ctx: RenderContext) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx)
    left0, top0, w0, h0 = _content_area()
    items = (ctx.slide_content.bullets or [])[:3]
    while len(items) < 3:
        items.append("")
    gap = Emu(220000)
    card_w = (w0 - 2 * int(gap)) // 3

    for i, bullet in enumerate(items):
        x = left0 + i * (card_w + int(gap))
        c.add_glass_card(slide, left=x, top=top0, width=card_w, height=h0, opacity=0.3)
        # Top accent stripe
        c.add_accent_bar(
            slide,
            left=x + Emu(200000),
            top=top0 + Emu(200000),
            width=Emu(380000),
            height=Emu(60000),
        )
        c.safe_add_textbox(
            slide,
            text=f"0{i+1}",
            left=x + Emu(200000),
            top=top0 + Emu(280000),
            width=card_w - Emu(400000),
            height=Emu(600000),
            size=22,
            color=ctx.theme.secondary,
            bold=True,
            align=PP_ALIGN.LEFT,
        )
        c.safe_add_textbox(
            slide,
            text=truncate_words(bullet or "—", 18),
            left=x + Emu(200000),
            top=top0 + Emu(900000),
            width=card_w - Emu(400000),
            height=h0 - Emu(1000000),
            size=18,
            color=ctx.theme.accent,
            bold=False,
            align=PP_ALIGN.LEFT,
        )


def render_four_quadrants(slide, ctx: RenderContext) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx)
    left0, top0, w0, h0 = _content_area()
    items = (ctx.slide_content.bullets or [])[:4]
    while len(items) < 4:
        items.append("")
    gap = Emu(200000)
    cw = (w0 - int(gap)) // 2
    ch = (h0 - int(gap)) // 2

    for i, bullet in enumerate(items):
        r, cc = divmod(i, 2)
        x = left0 + cc * (cw + int(gap))
        y = top0 + r * (ch + int(gap))
        c.add_glass_card(slide, left=x, top=y, width=cw, height=ch, opacity=0.3)
        c.safe_add_textbox(
            slide,
            text=truncate_words(bullet or "—", 18),
            left=x + Emu(200000),
            top=y + Emu(200000),
            width=cw - Emu(400000),
            height=ch - Emu(400000),
            size=18,
            color=ctx.theme.accent,
            bold=False,
            align=PP_ALIGN.LEFT,
            anchor=MSO_ANCHOR.MIDDLE,
        )


def render_timeline(slide, ctx: RenderContext) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx)
    left0, top0, w0, h0 = _content_area()
    items = (ctx.slide_content.bullets or [])[:5]
    if not items:
        items = ["Step"]
    n = len(items)
    bar_y = top0 + h0 // 2
    # Spine
    c.add_accent_bar(
        slide,
        left=left0 + Emu(150000),
        top=bar_y - Emu(25000),
        width=w0 - Emu(300000),
        height=Emu(50000),
        color=ctx.theme.secondary,
    )
    step_w = (w0 - Emu(300000)) // n
    for i, text in enumerate(items):
        x = left0 + Emu(150000) + i * step_w
        c.add_accent_bar(
            slide,
            left=x + step_w // 2 - Emu(80000),
            top=bar_y - Emu(80000),
            width=Emu(160000),
            height=Emu(160000),
            color=ctx.theme.primary,
        )
        c.safe_add_textbox(
            slide,
            text=truncate_words(text, 8),
            left=x,
            top=bar_y + Emu(160000),
            width=step_w,
            height=Emu(800000),
            size=14,
            color=ctx.theme.accent,
            bold=False,
            align=PP_ALIGN.CENTER,
        )
        c.safe_add_textbox(
            slide,
            text=f"Step {i+1}",
            left=x,
            top=bar_y - Emu(900000),
            width=step_w,
            height=Emu(400000),
            size=12,
            color=ctx.theme.secondary,
            bold=True,
            align=PP_ALIGN.CENTER,
        )


def render_process_steps(slide, ctx: RenderContext) -> None:
    # Visually similar to three/four cards with arrows suggested by numbering.
    c = ctx.components
    _draw_standard_title(slide, ctx)
    left0, top0, w0, h0 = _content_area()
    items = (ctx.slide_content.bullets or [])[:5]
    if not items:
        items = [ctx.slide_content.title or "Step"]
    n = len(items)
    gap = Emu(140000)
    card_w = (w0 - (n - 1) * int(gap)) // n
    for i, text in enumerate(items):
        x = left0 + i * (card_w + int(gap))
        c.add_glass_card(slide, left=x, top=top0, width=card_w, height=h0, opacity=0.3)
        c.safe_add_textbox(
            slide,
            text=f"Step {i+1}",
            left=x + Emu(200000),
            top=top0 + Emu(220000),
            width=card_w - Emu(400000),
            height=Emu(400000),
            size=14,
            color=ctx.theme.secondary,
            bold=True,
            align=PP_ALIGN.LEFT,
        )
        c.safe_add_textbox(
            slide,
            text=truncate_words(text, 16),
            left=x + Emu(200000),
            top=top0 + Emu(750000),
            width=card_w - Emu(400000),
            height=h0 - Emu(900000),
            size=18,
            color=ctx.theme.accent,
            align=PP_ALIGN.LEFT,
        )


def render_quote_slide(slide, ctx: RenderContext) -> None:
    c = ctx.components
    quote = ctx.slide_content.body_text or " ".join(ctx.slide_content.bullets) or ctx.slide_content.title
    # Giant open-quote mark
    c.safe_add_textbox(
        slide,
        text="\u201C",
        left=int(MARGIN_X),
        top=int(Emu(900000)),
        width=int(Emu(900000)),
        height=int(Emu(1400000)),
        size=130,
        color=ctx.theme.primary,
        bold=True,
        align=PP_ALIGN.LEFT,
    )
    c.safe_add_textbox(
        slide,
        text=truncate_words(quote, 40),
        left=int(MARGIN_X + Emu(1000000)),
        top=int(Emu(1600000)),
        width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X - Emu(1200000)),
        height=int(Emu(3200000)),
        size=30,
        color=ctx.theme.accent,
        bold=False,
        align=PP_ALIGN.LEFT,
    )
    attribution = ctx.slide_content.subtitle or ctx.slide_content.emphasis_phrase or ""
    if attribution:
        c.safe_add_textbox(
            slide,
            text=f"— {attribution}",
            left=int(MARGIN_X + Emu(1000000)),
            top=int(Emu(5100000)),
            width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X - Emu(1200000)),
            height=int(Emu(600000)),
            size=18,
            color=ctx.theme.muted_text,
            bold=False,
            align=PP_ALIGN.LEFT,
        )


def render_comparison_table(slide, ctx: RenderContext) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx)
    left0, top0, w0, h0 = _content_area()
    # Two-column comparison cards
    gap = Emu(280000)
    col_w = (w0 - int(gap)) // 2
    bullets = ctx.slide_content.bullets
    left_items = bullets[: len(bullets) // 2] or ["Option A"]
    right_items = bullets[len(bullets) // 2 :] or ["Option B"]

    for i, (items, label, color) in enumerate(
        [(left_items, "Before", ctx.theme.secondary), (right_items, "After", ctx.theme.primary)]
    ):
        x = left0 + i * (col_w + int(gap))
        c.add_glass_card(slide, left=x, top=top0, width=col_w, height=h0, opacity=0.3)
        c.safe_add_textbox(
            slide,
            text=label,
            left=x + Emu(240000),
            top=top0 + Emu(200000),
            width=col_w - Emu(480000),
            height=Emu(400000),
            size=16,
            color=color,
            bold=True,
            align=PP_ALIGN.LEFT,
        )
        c.add_bullets(
            slide,
            items,
            left=x + Emu(240000),
            top=top0 + Emu(700000),
            width=col_w - Emu(480000),
            height=h0 - Emu(900000),
            size=18,
        )


def render_problem_solution(slide, ctx: RenderContext) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx)
    left0, top0, w0, h0 = _content_area()
    gap = Emu(280000)
    col_w = (w0 - int(gap)) // 2
    bullets = ctx.slide_content.bullets
    half = max(1, len(bullets) // 2)
    problem = bullets[:half] or ["Pain point"]
    solution = bullets[half:] or ["Our approach"]

    for i, (items, label, color) in enumerate(
        [(problem, "Problem", ctx.theme.secondary), (solution, "Solution", ctx.theme.primary)]
    ):
        x = left0 + i * (col_w + int(gap))
        c.add_glass_card(slide, left=x, top=top0, width=col_w, height=h0, opacity=0.3)
        c.safe_add_textbox(
            slide,
            text=label.upper(),
            left=x + Emu(240000),
            top=top0 + Emu(200000),
            width=col_w - Emu(480000),
            height=Emu(400000),
            size=14,
            color=color,
            bold=True,
            align=PP_ALIGN.LEFT,
        )
        c.add_bullets(
            slide,
            items,
            left=x + Emu(240000),
            top=top0 + Emu(720000),
            width=col_w - Emu(480000),
            height=h0 - Emu(900000),
            size=18,
        )


def render_framework_grid(slide, ctx: RenderContext) -> None:
    render_four_quadrants(slide, ctx)


def render_summary_cards(slide, ctx: RenderContext) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx)
    left0, top0, w0, h0 = _content_area()
    items = (ctx.slide_content.bullets or [])[:5]
    if not items:
        items = [ctx.slide_content.key_message or "Takeaway"]  # type: ignore[attr-defined]
    n = len(items)
    gap = Emu(180000)
    card_w = (w0 - (n - 1) * int(gap)) // n
    for i, text in enumerate(items):
        x = left0 + i * (card_w + int(gap))
        c.add_glass_card(slide, left=x, top=top0, width=card_w, height=h0, opacity=0.28)
        c.safe_add_textbox(
            slide,
            text=f"0{i+1}",
            left=x + Emu(200000),
            top=top0 + Emu(260000),
            width=card_w - Emu(400000),
            height=Emu(500000),
            size=22,
            color=ctx.theme.primary,
            bold=True,
            align=PP_ALIGN.LEFT,
        )
        c.safe_add_textbox(
            slide,
            text=truncate_words(text, 16),
            left=x + Emu(200000),
            top=top0 + Emu(900000),
            width=card_w - Emu(400000),
            height=h0 - Emu(1100000),
            size=18,
            color=ctx.theme.accent,
            bold=False,
            align=PP_ALIGN.LEFT,
        )


def render_thank_you(slide, ctx: RenderContext) -> None:
    c = ctx.components
    c.add_title(
        slide,
        ctx.slide_content.title or "Thank you.",
        left=int(MARGIN_X),
        top=int(Emu(2400000)),
        width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
        height=int(Emu(1500000)),
        size=64,
        bold=True,
    )
    if ctx.slide_content.subtitle:
        c.add_subtitle(
            slide,
            ctx.slide_content.subtitle,
            left=int(MARGIN_X),
            top=int(Emu(4000000)),
            width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
            height=int(Emu(700000)),
            size=22,
        )
    # Simple CTA line
    cta = " · ".join(ctx.slide_content.bullets or [ctx.brand_name or ""])
    c.safe_add_textbox(
        slide,
        text=cta,
        left=int(MARGIN_X),
        top=int(Emu(5200000)),
        width=int(SLIDE_WIDTH_EMU - 2 * MARGIN_X),
        height=int(Emu(500000)),
        size=16,
        color=ctx.theme.primary,
        bold=True,
        align=PP_ALIGN.LEFT,
    )


def render_references(slide, ctx: RenderContext) -> None:
    c = ctx.components
    _draw_standard_title(slide, ctx, size=32)
    left0, top0, w0, h0 = _content_area()

    # Build deck-wide sources list
    seen = set()
    sources: List[tuple[str, str]] = []
    for s in ctx.all_slides:
        for cit in s.citations:
            key = cit.url
            if key in seen:
                continue
            seen.add(key)
            sources.append((cit.source_title, cit.url))
    if not sources:
        c.safe_add_textbox(
            slide,
            text="No external sources cited.",
            left=left0, top=top0, width=w0, height=Emu(400000),
            size=14, color=ctx.theme.muted_text, bold=False,
        )
        return

    # Write them with simple wrap
    tb = slide.shapes.add_textbox(left0, top0, w0, h0)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    first = True
    for title, url in sources[:24]:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = PP_ALIGN.LEFT
        p.space_after = Pt(4)
        r1 = p.add_run()
        r1.text = f"• {title}"
        r1.font.size = Pt(12)
        r1.font.bold = True
        r1.font.name = ctx.theme.body_font
        r1.font.color.rgb = _rgb_component(ctx.theme.accent)
        r2 = p.add_run()
        r2.text = f"  —  {url}"
        r2.font.size = Pt(11)
        r2.font.bold = False
        r2.font.name = ctx.theme.body_font
        r2.font.color.rgb = _rgb_component(ctx.theme.muted_text)


def _rgb_component(hex_color: str):
    from pptx.dml.color import RGBColor
    from ..utils.color_utils import hex_to_rgb
    r, g, b = hex_to_rgb(hex_color)
    return RGBColor(r, g, b)


# --------------------------------------------------------------------------- #
# Registry + picker
# --------------------------------------------------------------------------- #


LAYOUTS: Dict[str, LayoutFn] = {
    "title_hero": render_title_hero,
    "agenda_cards": render_agenda_cards,
    "section_divider": render_section_divider,
    "image_left_text_right": render_image_left_text_right,
    "image_right_text_left": render_image_right_text_left,
    "big_number_stats": render_big_number_stats,
    "three_cards": render_three_cards,
    "four_quadrants": render_four_quadrants,
    "timeline": render_timeline,
    "process_steps": render_process_steps,
    "quote_slide": render_quote_slide,
    "comparison_table": render_comparison_table,
    "problem_solution": render_problem_solution,
    "framework_grid": render_framework_grid,
    "summary_cards": render_summary_cards,
    "thank_you": render_thank_you,
    "references": render_references,
}


def pick_layout_for_slide(slide: SlideContent, *, is_first: bool, is_last: bool) -> str:
    """Deterministic fallback when the writer didn't supply a valid layout_name."""
    if slide.layout_name and slide.layout_name in LAYOUTS:
        return slide.layout_name
    st = (slide.slide_type or "").lower()
    if is_first or st == "title":
        return "title_hero"
    if st == "agenda":
        return "agenda_cards"
    if st == "hook":
        return "quote_slide"
    if st == "data":
        return "big_number_stats"
    if st == "framework":
        return "framework_grid"
    if st == "process":
        return "process_steps"
    if st == "comparison":
        return "comparison_table"
    if st == "case_study":
        return "image_left_text_right"
    if st == "quote":
        return "quote_slide"
    if st == "summary":
        return "summary_cards"
    if st == "cta":
        return "summary_cards"
    if st == "section_divider":
        return "section_divider"
    if st == "references":
        return "references"
    if st == "thank_you" or is_last:
        return "thank_you"
    # Fallback: alternating image placement for visual variety.
    return "image_right_text_left" if slide.slide_number % 2 == 0 else "image_left_text_right"


def render_layout(name: str, slide_obj, ctx: RenderContext) -> None:
    """Render the given layout, falling back to a safe default if unknown."""
    fn = LAYOUTS.get(name)
    if fn is None:
        fn = LAYOUTS["image_left_text_right"]
    fn(slide_obj, ctx)
    _draw_footer(slide_obj, ctx)
