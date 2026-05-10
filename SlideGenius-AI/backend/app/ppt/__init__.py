"""PPT rendering module: themes, layouts, components, slide_renderer, notes."""

from .components import SlideComponents
from .layouts import LAYOUTS, LayoutFn, pick_layout_for_slide, render_layout
from .notes import set_speaker_notes
from .slide_renderer import SlideRenderer
from .themes import THEMES, get_theme

__all__ = [
    "SlideComponents",
    "LAYOUTS",
    "LayoutFn",
    "pick_layout_for_slide",
    "render_layout",
    "set_speaker_notes",
    "SlideRenderer",
    "THEMES",
    "get_theme",
]
