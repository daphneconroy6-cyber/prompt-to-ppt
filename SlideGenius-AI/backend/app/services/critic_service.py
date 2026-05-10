"""
Critic service: review the finished deck and optionally trigger a revision pass.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..core.config import Settings, get_settings
from ..core.logging import get_logger
from ..models.slide_models import CriticReview, SlideContent
from ..utils.text_utils import clamp_bullets, truncate_words
from .ai_json import call_grok_json, ensure_dict
from .grok_client import GrokClient
from .model_router import ModelRouter, get_model_router
from .prompt_factory import build_critic_prompt


logger = get_logger("critic_service")


class CriticService:
    def __init__(
        self,
        client: Optional[GrokClient] = None,
        router: Optional[ModelRouter] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client or GrokClient(self.settings)
        self.router = router or get_model_router()

    async def review(self, slides: List[SlideContent]) -> CriticReview:
        deck_summary = {
            "slide_count": len(slides),
            "slides": [
                {
                    "slide_number": s.slide_number,
                    "slide_type": s.slide_type,
                    "title": s.title,
                    "bullets": s.bullets,
                    "subtitle": s.subtitle,
                    "speaker_notes": (s.speaker_notes or "")[:600],
                    "layout_name": s.layout_name,
                    "has_citations": bool(s.citations),
                }
                for s in slides
            ],
        }
        prompt = build_critic_prompt(deck_summary)
        try:
            data = await call_grok_json(
                self.client,
                self.router,
                model=self.router.critic_model(),
                system_prompt=prompt["system"],
                user_prompt=prompt["user"],
                purpose="critic",
                temperature=0.2,
                max_tokens=4000,
                schema_hint="overall_score, is_compelling, issues[], suggested_edits[], revise",
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Critic failed; skipping review. err={e}", e=str(exc))
            return CriticReview()

        d = ensure_dict(data)
        return CriticReview(
            overall_score=_safe_float(d.get("overall_score")),
            is_compelling=bool(d.get("is_compelling", True)),
            issues=_str_list(d.get("issues")),
            suggested_edits=_safe_edits(d.get("suggested_edits")),
            revise=bool(d.get("revise", False)),
        )

    def apply_edits(
        self,
        slides: List[SlideContent],
        review: CriticReview,
    ) -> List[SlideContent]:
        """Apply the critic's suggested edits deterministically. Safe, field-limited."""
        if not review.suggested_edits:
            return slides
        by_number = {s.slide_number: s for s in slides}
        for edit in review.suggested_edits:
            try:
                n = int(edit.get("slide_number"))
            except (TypeError, ValueError):
                continue
            slide = by_number.get(n)
            if slide is None:
                continue
            field = str(edit.get("field") or "").strip()
            new_value = edit.get("new_value")
            if field == "title" and isinstance(new_value, str) and new_value.strip():
                slide.title = truncate_words(new_value.strip(), 12)
            elif field == "bullets":
                if isinstance(new_value, list):
                    slide.bullets = clamp_bullets(
                        [str(x) for x in new_value],
                        max_bullets=4,
                        max_words_per_bullet=14,
                    )
                elif isinstance(new_value, str):
                    slide.bullets = clamp_bullets(
                        [b.strip() for b in new_value.splitlines() if b.strip()],
                        max_bullets=4,
                        max_words_per_bullet=14,
                    )
            elif field == "speaker_notes" and isinstance(new_value, str):
                slide.speaker_notes = new_value.strip() or slide.speaker_notes
            elif field == "layout_name" and isinstance(new_value, str) and new_value.strip():
                slide.layout_name = new_value.strip()
            elif field == "visual_prompt" and isinstance(new_value, str):
                slide.visual_prompt = new_value.strip() or slide.visual_prompt
        return slides


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def _safe_float(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _str_list(v: Any) -> List[str]:
    if not isinstance(v, list):
        return []
    return [str(x).strip() for x in v if str(x).strip()]


def _safe_edits(v: Any) -> List[Dict[str, Any]]:
    if not isinstance(v, list):
        return []
    edits: List[Dict[str, Any]] = []
    for item in v:
        if isinstance(item, dict):
            edits.append(item)
    return edits
