"""Speaker notes helper for python-pptx slides."""
from __future__ import annotations

from typing import Any, Optional


def set_speaker_notes(slide: Any, notes: Optional[str]) -> None:
    """Safely set the notes slide's text frame."""
    if not notes:
        return
    try:
        notes_slide = slide.notes_slide
        tf = notes_slide.notes_text_frame
        tf.clear()
        # Use the first paragraph; leave formatting to the viewer.
        tf.text = notes.strip()
    except Exception:
        # Never break a deck over speaker notes.
        return
