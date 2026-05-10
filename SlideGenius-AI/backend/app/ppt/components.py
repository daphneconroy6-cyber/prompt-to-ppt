"""
Low-level PPT drawing components for SlideGenius AI.

Wraps python-pptx primitives to provide:
- gradient backgrounds
- glass/soft cards (rounded rectangles with subtle borders)
- titles / subtitles / bullets / body text
- image placement with crop-to-fit
- footer + slide number
- procedural placeholders for missing images

Sizes are driven by the selected `ThemeConfig` and a slide's 16:9 canvas
(EMU units where 914400 EMU == 1 inch).
"""
from __future__ import annotations

import io
import math
import random
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt
from lxml import etree

from ..models.slide_models import ThemeConfig
from ..utils.color_utils import hex_to_rgb, mix_colors, shade


# --------------------------------------------------------------------------- #
# Geometry: 16:9 widescreen in EMU (13.333" x 7.5")
# --------------------------------------------------------------------------- #

SLIDE_WIDTH_EMU = Emu(12192000)  # 13.333 inches
SLIDE_HEIGHT_EMU = Emu(6858000)  # 7.5 inches
MARGIN_X = Emu(560000)  # ~0.61"
MARGIN_Y = Emu(420000)  # ~0.46"


def _rgb(hex_color: str) -> RGBColor:
    r, g, b = hex_to_rgb(hex_color)
    return RGBColor(r, g, b)


def _fonts_xml(primary: str, fallbacks: List[str]) -> str:
    """(Reserved) – python-pptx sets a single font name per run; fallbacks are
    declared via theme typeface but applied at the run level with the primary."""
    return primary


class SlideComponents:
    """A ``theme``-aware helper bound to one python-pptx Presentation."""

    def __init__(self, theme: ThemeConfig, temp_dir: Path) -> None:
        self.theme = theme
        self.temp_dir = Path(temp_dir)
        self.temp_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    # Backgrounds
    # ------------------------------------------------------------------ #

    def add_gradient_background(self, slide, *, variant: str = "default") -> None:
        """
        Generate a pre-rendered gradient PNG sized to the slide and insert it
        as the backmost shape. python-pptx doesn't expose gradient fill for
        slide backgrounds directly in a reliable way across clients, so a
        raster background is the safest, most gorgeous option.
        """
        w_px, h_px = 1920, 1080
        img = self._build_gradient_png(w_px, h_px, variant=variant)
        path = self.temp_dir / f"bg_{self.theme.name}_{variant}.jpg"
        img.save(path, "JPEG", quality=88, optimize=True)
        pic = slide.shapes.add_picture(
            str(path), 0, 0, width=SLIDE_WIDTH_EMU, height=SLIDE_HEIGHT_EMU
        )
        # Send to back.
        spTree = pic._element.getparent()
        spTree.remove(pic._element)
        spTree.insert(2, pic._element)

    def _build_gradient_png(self, w: int, h: int, *, variant: str = "default") -> Image.Image:
        """Build a tasteful radial/linear gradient with subtle noise + glow."""
        bg = self.theme.background
        bg2 = self.theme.background_secondary
        primary = self.theme.primary
        secondary = self.theme.secondary

        base = Image.new("RGB", (w, h), hex_to_rgb(bg))
        # Vertical linear gradient bg -> bg2
        gradient = Image.new("RGB", (w, h))
        gpx = gradient.load()
        for y in range(h):
            t = y / max(1, h - 1)
            gpx[0, y] = hex_to_rgb(mix_colors(bg, bg2, t))
        # Extend first column across width (cheap tile).
        for x in range(1, w):
            gradient.paste(gradient.crop((0, 0, 1, h)), (x, 0))

        # Two radial "glow" circles in accent colors.
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(glow)
        rng = random.Random(42 + hash(variant) % 1000)
        for color, cx_frac, cy_frac, r_frac in (
            (primary, 0.15, 0.25, 0.55),
            (secondary, 0.85, 0.8, 0.5),
        ):
            cx, cy = int(w * cx_frac), int(h * cy_frac)
            r = int(max(w, h) * r_frac)
            rr, gg, bb = hex_to_rgb(color)
            alpha = 120 if self.theme.dark else 70
            for i in range(r, 0, -max(1, r // 40)):
                a = int(alpha * (1 - i / r) ** 2)
                draw.ellipse(
                    (cx - i, cy - i, cx + i, cy + i),
                    fill=(rr, gg, bb, a),
                )
            _ = rng  # keep deterministic hook for variants
        glow = glow.filter(ImageFilter.GaussianBlur(radius=40))

        composite = Image.alpha_composite(gradient.convert("RGBA"), glow)
        # Subtle grain
        noise = Image.effect_noise((w, h), 6).convert("L").point(lambda v: int(v * 0.4))
        noise_rgba = Image.merge("RGBA", (noise, noise, noise, Image.new("L", (w, h), 10)))
        composite = Image.alpha_composite(composite, noise_rgba)
        return composite.convert("RGB")

    # ------------------------------------------------------------------ #
    # Cards / shapes
    # ------------------------------------------------------------------ #

    def add_glass_card(
        self,
        slide,
        *,
        left: int,
        top: int,
        width: int,
        height: int,
        opacity: float = 0.35,
        border: bool = True,
        corner_radius: float = 0.04,
    ) -> object:
        """
        Add a rounded-rectangle "glass" card. python-pptx doesn't support real
        blur, so we simulate liquid glass with a slightly-lighter fill and a
        soft white border over the gradient background.
        """
        shape = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height
        )
        # Corner radius via adjustments (0..0.5, fraction of shorter side).
        try:
            shape.adjustments[0] = max(0.0, min(0.5, corner_radius))
        except Exception:
            pass

        # Fill: lighter or darker version of background with transparency.
        fill_color = shade(self.theme.background_secondary, 0.08 if self.theme.dark else -0.05)
        shape.fill.solid()
        shape.fill.fore_color.rgb = _rgb(fill_color)
        self._apply_fill_alpha(shape, alpha=opacity)

        if border:
            shape.line.color.rgb = _rgb(
                shade(self.theme.card_border, 0.1 if self.theme.dark else -0.1)
            )
            shape.line.width = Pt(0.75)
        else:
            shape.line.fill.background()
        return shape

    def add_accent_bar(
        self,
        slide,
        *,
        left: int,
        top: int,
        width: int,
        height: int,
        color: Optional[str] = None,
    ) -> object:
        shape = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height
        )
        try:
            shape.adjustments[0] = 0.5
        except Exception:
            pass
        shape.fill.solid()
        shape.fill.fore_color.rgb = _rgb(color or self.theme.primary)
        shape.line.fill.background()
        return shape

    def _apply_fill_alpha(self, shape, alpha: float) -> None:
        """
        Apply transparency to a solid fill by editing the underlying XML.
        alpha=1.0 -> fully opaque, 0.0 -> fully transparent.
        python-pptx lacks a direct API for fill alpha, so we patch srgbClr.
        """
        try:
            fill_el = shape.fill._xPr.find(qn("a:solidFill"))  # type: ignore[attr-defined]
            if fill_el is None:
                return
            clr = fill_el.find(qn("a:srgbClr"))
            if clr is None:
                return
            # Remove any existing alpha child then add ours.
            for child in list(clr):
                if child.tag == qn("a:alpha"):
                    clr.remove(child)
            a = etree.SubElement(clr, qn("a:alpha"))
            a.set("val", str(int(max(0.0, min(1.0, alpha)) * 100000)))
        except Exception:
            return

    # ------------------------------------------------------------------ #
    # Text
    # ------------------------------------------------------------------ #

    def add_title(
        self,
        slide,
        text: str,
        *,
        left: int,
        top: int,
        width: int,
        height: int,
        size: int = 40,
        color: Optional[str] = None,
        bold: bool = True,
        align: PP_ALIGN = PP_ALIGN.LEFT,
        anchor: MSO_ANCHOR = MSO_ANCHOR.TOP,
    ) -> object:
        return self.safe_add_textbox(
            slide,
            text=text or "",
            left=left,
            top=top,
            width=width,
            height=height,
            size=size,
            color=color or self.theme.accent,
            bold=bold,
            align=align,
            anchor=anchor,
            font=self.theme.title_font,
        )

    def add_subtitle(
        self,
        slide,
        text: str,
        *,
        left: int,
        top: int,
        width: int,
        height: int,
        size: int = 22,
        color: Optional[str] = None,
        align: PP_ALIGN = PP_ALIGN.LEFT,
    ) -> object:
        return self.safe_add_textbox(
            slide,
            text=text or "",
            left=left,
            top=top,
            width=width,
            height=height,
            size=size,
            color=color or self.theme.muted_text,
            bold=False,
            align=align,
            font=self.theme.body_font,
        )

    def add_body(
        self,
        slide,
        text: str,
        *,
        left: int,
        top: int,
        width: int,
        height: int,
        size: int = 18,
        color: Optional[str] = None,
        align: PP_ALIGN = PP_ALIGN.LEFT,
    ) -> object:
        return self.safe_add_textbox(
            slide,
            text=text or "",
            left=left,
            top=top,
            width=width,
            height=height,
            size=size,
            color=color or self.theme.muted_text,
            bold=False,
            align=align,
            font=self.theme.body_font,
        )

    def add_bullets(
        self,
        slide,
        bullets: List[str],
        *,
        left: int,
        top: int,
        width: int,
        height: int,
        size: int = 20,
        color: Optional[str] = None,
    ) -> object:
        tb = slide.shapes.add_textbox(left, top, width, height)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = Emu(40000)
        tf.margin_right = Emu(40000)
        tf.margin_top = Emu(40000)
        tf.margin_bottom = Emu(40000)
        tf.vertical_anchor = MSO_ANCHOR.TOP

        first = True
        clean_bullets = [b for b in bullets if b and b.strip()]
        if not clean_bullets:
            clean_bullets = [" "]
        for bullet in clean_bullets:
            p = tf.paragraphs[0] if first else tf.add_paragraph()
            first = False
            p.alignment = PP_ALIGN.LEFT
            p.space_after = Pt(8)
            # Bullet marker + text on a single paragraph.
            run_marker = p.add_run()
            run_marker.text = "•  "
            run_marker.font.size = Pt(size)
            run_marker.font.name = self.theme.title_font
            run_marker.font.bold = True
            run_marker.font.color.rgb = _rgb(self.theme.primary)

            run_text = p.add_run()
            run_text.text = bullet.strip()
            run_text.font.size = Pt(size)
            run_text.font.name = self.theme.body_font
            run_text.font.color.rgb = _rgb(color or self.theme.accent)
        return tb

    def safe_add_textbox(
        self,
        slide,
        *,
        text: str,
        left: int,
        top: int,
        width: int,
        height: int,
        size: int,
        color: str,
        bold: bool = False,
        align: PP_ALIGN = PP_ALIGN.LEFT,
        anchor: MSO_ANCHOR = MSO_ANCHOR.TOP,
        font: Optional[str] = None,
    ) -> object:
        tb = slide.shapes.add_textbox(left, top, width, height)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = Emu(30000)
        tf.margin_right = Emu(30000)
        tf.margin_top = Emu(20000)
        tf.margin_bottom = Emu(20000)
        tf.vertical_anchor = anchor

        p = tf.paragraphs[0]
        p.alignment = align

        run = p.add_run()
        run.text = text or ""
        run.font.size = Pt(self.fit_text(text or "", size, width))
        run.font.bold = bold
        run.font.name = font or self.theme.body_font
        run.font.color.rgb = _rgb(color)
        return tb

    def fit_text(self, text: str, base_size: int, box_width_emu: int) -> int:
        """Shrink the font if the text is very long for the box."""
        if not text:
            return base_size
        # Rough: at base_size 40pt, ~0.55 chars per emu*... use a simple heuristic.
        approx_char_capacity_per_line = max(20, int(box_width_emu / 80000))
        lines_needed = math.ceil(len(text) / approx_char_capacity_per_line)
        if lines_needed <= 1:
            return base_size
        if lines_needed == 2:
            return max(int(base_size * 0.9), 14)
        if lines_needed == 3:
            return max(int(base_size * 0.8), 12)
        return max(int(base_size * 0.7), 11)

    # ------------------------------------------------------------------ #
    # Images
    # ------------------------------------------------------------------ #

    def add_image(
        self,
        slide,
        image_path: Optional[str],
        *,
        left: int,
        top: int,
        width: int,
        height: int,
        rounded: bool = True,
    ) -> object:
        """
        Add an image, cropped/fit to the given EMU rectangle. If `image_path`
        is missing or invalid, draws a procedural placeholder card instead.
        """
        if not image_path or not Path(image_path).is_file():
            return self._placeholder_panel(slide, left, top, width, height)
        # Fit on disk to box aspect ratio
        try:
            ratio = width / height
            cropped = self._crop_image_to_fit(Path(image_path), ratio)
            pic = slide.shapes.add_picture(str(cropped), left, top, width=width, height=height)
            if rounded:
                # Soft overlay frame: a rounded rect with no fill, theme border.
                frame = slide.shapes.add_shape(
                    MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height
                )
                try:
                    frame.adjustments[0] = 0.04
                except Exception:
                    pass
                frame.fill.background()
                frame.line.color.rgb = _rgb(
                    shade(self.theme.card_border, 0.15 if self.theme.dark else -0.2)
                )
                frame.line.width = Pt(0.75)
            return pic
        except Exception:
            return self._placeholder_panel(slide, left, top, width, height)

    def crop_image_to_fit(self, path: Path, aspect: float) -> Path:
        """Public wrapper retained for API parity; delegates to private."""
        return self._crop_image_to_fit(path, aspect)

    def _crop_image_to_fit(self, path: Path, aspect: float) -> Path:
        try:
            with Image.open(path) as im:
                im = im.convert("RGB")
                w, h = im.size
                cur = w / h if h else aspect
                if abs(cur - aspect) < 0.01:
                    return path
                if cur > aspect:
                    new_w = int(h * aspect)
                    x0 = (w - new_w) // 2
                    im = im.crop((x0, 0, x0 + new_w, h))
                else:
                    new_h = int(w / aspect)
                    y0 = (h - new_h) // 2
                    im = im.crop((0, y0, w, y0 + new_h))
                out = self.temp_dir / f"cropped_{path.name}"
                im.save(out, "JPEG", quality=90)
                return out
        except Exception:
            return path

    def _placeholder_panel(self, slide, left, top, width, height) -> object:
        """
        Procedural placeholder: gradient tile + subtle geometric accent shape.
        Always looks presentable; used when no provider image is available.
        """
        # Generate a small gradient image tailored to the box for the placeholder.
        w_px = max(300, int(width / 9525))  # EMU -> px approx
        h_px = max(200, int(height / 9525))
        ph = Image.new("RGB", (w_px, h_px), hex_to_rgb(self.theme.background_secondary))
        draw = ImageDraw.Draw(ph)
        # Diagonal gradient
        for y in range(h_px):
            c = mix_colors(self.theme.primary, self.theme.secondary, y / max(1, h_px - 1))
            draw.line((0, y, w_px, y), fill=hex_to_rgb(c))
        # Overlay frosted box
        overlay = Image.new("RGBA", (w_px, h_px), (0, 0, 0, 90 if self.theme.dark else 20))
        ph = Image.alpha_composite(ph.convert("RGBA"), overlay).convert("RGB")
        # Glyph: simple rings
        draw = ImageDraw.Draw(ph)
        cx, cy = w_px // 2, h_px // 2
        for r in range(min(w_px, h_px) // 8, min(w_px, h_px) // 3, max(8, min(w_px, h_px) // 40)):
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=hex_to_rgb(self.theme.accent), width=2)
        out = self.temp_dir / f"placeholder_{w_px}x{h_px}.jpg"
        ph.save(out, "JPEG", quality=88)
        return slide.shapes.add_picture(str(out), left, top, width=width, height=height)

    # ------------------------------------------------------------------ #
    # Footers / slide numbers
    # ------------------------------------------------------------------ #

    def add_footer(
        self,
        slide,
        text: str,
        *,
        slide_number: Optional[int] = None,
        total: Optional[int] = None,
    ) -> None:
        # Brand / topic at bottom-left
        if text:
            self.safe_add_textbox(
                slide,
                text=text,
                left=MARGIN_X,
                top=SLIDE_HEIGHT_EMU - Emu(360000),
                width=Emu(6000000),
                height=Emu(260000),
                size=10,
                color=self.theme.muted_text,
                bold=False,
                align=PP_ALIGN.LEFT,
            )
        # Page number at bottom-right
        if slide_number is not None:
            label = f"{slide_number}" + (f" / {total}" if total else "")
            self.safe_add_textbox(
                slide,
                text=label,
                left=SLIDE_WIDTH_EMU - Emu(1400000),
                top=SLIDE_HEIGHT_EMU - Emu(360000),
                width=Emu(1000000),
                height=Emu(260000),
                size=10,
                color=self.theme.muted_text,
                bold=False,
                align=PP_ALIGN.RIGHT,
            )

    # ------------------------------------------------------------------ #
    # Image attribution caption
    # ------------------------------------------------------------------ #

    def add_image_credit(
        self,
        slide,
        *,
        left: int,
        top: int,
        width: int,
        provider: Optional[str],
        author: Optional[str],
    ) -> None:
        if not provider or provider == "placeholder":
            return
        parts = []
        if author:
            parts.append(f"Photo: {author}")
        parts.append(f"via {provider.capitalize()}")
        caption = " · ".join(parts)
        self.safe_add_textbox(
            slide,
            text=caption,
            left=left,
            top=top,
            width=width,
            height=Emu(200000),
            size=9,
            color=self.theme.muted_text,
            bold=False,
            align=PP_ALIGN.LEFT,
        )


def slide_canvas() -> Tuple[int, int]:
    """Return (width_emu, height_emu) for a 16:9 deck."""
    return int(SLIDE_WIDTH_EMU), int(SLIDE_HEIGHT_EMU)
