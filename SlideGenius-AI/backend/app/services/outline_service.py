"""Outline service: deck strategy + slide-by-slide outline."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ..core.config import Settings, get_settings
from ..core.exceptions import InvalidRequestError
from ..core.logging import get_logger
from ..models.request_models import ImproveOutlineRequest, PresentationRequest
from ..models.slide_models import DeckStrategy, ResearchResult, SlideOutline
from .ai_json import call_grok_json, ensure_dict, ensure_list
from .grok_client import GrokClient
from .model_router import ModelRouter, get_model_router
from .prompt_factory import (
    build_improve_outline_prompt,
    build_outline_prompt,
    build_strategy_prompt,
)


logger = get_logger("outline_service")


class OutlineService:
    def __init__(
        self,
        client: Optional[GrokClient] = None,
        router: Optional[ModelRouter] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client or GrokClient(self.settings)
        self.router = router or get_model_router()

    # ---- Strategy ----

    async def build_strategy(
        self, req: PresentationRequest, slide_count: int
    ) -> DeckStrategy:
        prompt = build_strategy_prompt(req, slide_count)
        data = await call_grok_json(
            self.client,
            self.router,
            model=self.router.planner_model(),
            system_prompt=prompt["system"],
            user_prompt=prompt["user"],
            purpose="strategy",
            temperature=0.5,
            max_tokens=3500,
            use_web_search=False,
            schema_hint=(
                "audience_profile, presentation_goal, story_arc, tone_map, "
                "key_message, call_to_action, visual_direction, slide_category_plan[]"
            ),
        )
        d = ensure_dict(data)
        plan_raw = d.get("slide_category_plan") or []
        if not isinstance(plan_raw, list):
            plan_raw = []
        plan = [str(x).strip() for x in plan_raw if str(x).strip()]

        strategy = DeckStrategy(
            audience_profile=str(d.get("audience_profile") or "").strip(),
            presentation_goal=str(d.get("presentation_goal") or "").strip(),
            story_arc=str(d.get("story_arc") or "").strip(),
            tone_map=str(d.get("tone_map") or req.tone or "").strip(),
            key_message=str(d.get("key_message") or "").strip(),
            call_to_action=str(d.get("call_to_action") or "").strip(),
            visual_direction=str(d.get("visual_direction") or "").strip(),
            slide_category_plan=plan,
        )
        return strategy

    # ---- Outline ----

    async def build_outline(
        self,
        req: PresentationRequest,
        slide_count: int,
        strategy: Optional[DeckStrategy],
        research: Optional[ResearchResult] = None,
    ) -> Tuple[str, Optional[str], List[SlideOutline]]:
        prompt = build_outline_prompt(req, slide_count, strategy, research)
        data = await call_grok_json(
            self.client,
            self.router,
            model=self.router.planner_model(),
            system_prompt=prompt["system"],
            user_prompt=prompt["user"],
            purpose="outline",
            temperature=0.55,
            max_tokens=6500,
            schema_hint="title, subtitle, slides[]",
        )
        d = ensure_dict(data)
        deck_title = str(d.get("title") or req.title or req.topic).strip()
        subtitle = d.get("subtitle")
        if isinstance(subtitle, str):
            subtitle = subtitle.strip() or None
        else:
            subtitle = None

        slides_raw = ensure_list(d.get("slides") or d)
        slides: List[SlideOutline] = []
        for idx, item in enumerate(slides_raw, start=1):
            if not isinstance(item, dict):
                continue
            number = int(item.get("slide_number") or idx)
            slides.append(
                SlideOutline(
                    slide_number=number,
                    slide_type=_safe_str(item.get("slide_type"), default="content"),
                    title=_safe_str(item.get("title"), default=f"Slide {number}"),
                    objective=_safe_str(item.get("objective")),
                    key_message=_safe_str(item.get("key_message")),
                    content_angle=_safe_str(item.get("content_angle")),
                    suggested_visual=_safe_str(item.get("suggested_visual")),
                    image_keywords=_safe_keywords(item.get("image_keywords")),
                    chart_needed=bool(item.get("chart_needed") or False),
                    speaker_note_intent=_safe_str(item.get("speaker_note_intent")),
                )
            )

        # Enforce count: trim or pad with generic content slides to reach slide_count.
        slides = _enforce_slide_count(slides, slide_count, req)
        return deck_title, subtitle, slides

    # ---- Improve outline ----

    async def improve_outline(
        self, req: ImproveOutlineRequest
    ) -> Tuple[List[SlideOutline], List[str]]:
        if not req.outline:
            raise InvalidRequestError("Outline must contain at least one slide.")
        prompt = build_improve_outline_prompt(
            req.topic,
            req.outline,
            audience=req.audience,
            tone=req.tone,
            notes=req.notes,
        )
        data = await call_grok_json(
            self.client,
            self.router,
            model=self.router.critic_model(),
            system_prompt=prompt["system"],
            user_prompt=prompt["user"],
            purpose="improve_outline",
            temperature=0.4,
            max_tokens=5500,
            schema_hint="outline[], change_log[]",
        )
        d = ensure_dict(data)
        outline_raw = d.get("outline") or d.get("slides") or []
        if not isinstance(outline_raw, list):
            outline_raw = []
        slides: List[SlideOutline] = []
        for idx, item in enumerate(outline_raw, start=1):
            if not isinstance(item, dict):
                continue
            slides.append(
                SlideOutline(
                    slide_number=int(item.get("slide_number") or idx),
                    slide_type=_safe_str(item.get("slide_type"), default="content"),
                    title=_safe_str(item.get("title"), default=f"Slide {idx}"),
                    objective=_safe_str(item.get("objective")),
                    key_message=_safe_str(item.get("key_message")),
                    content_angle=_safe_str(item.get("content_angle")),
                    suggested_visual=_safe_str(item.get("suggested_visual")),
                    image_keywords=_safe_keywords(item.get("image_keywords")),
                    chart_needed=bool(item.get("chart_needed") or False),
                    speaker_note_intent=_safe_str(item.get("speaker_note_intent")),
                )
            )
        change_log_raw = d.get("change_log") or []
        change_log = [str(x).strip() for x in change_log_raw if str(x).strip()] if isinstance(change_log_raw, list) else []
        return slides, change_log


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _safe_str(v: Any, *, default: str = "") -> str:
    if isinstance(v, str):
        return v.strip()
    return default


def _safe_keywords(v: Any) -> List[str]:
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()][:8]
    if isinstance(v, str) and v.strip():
        return [w.strip() for w in v.split(",") if w.strip()][:8]
    return []


def _enforce_slide_count(
    slides: List[SlideOutline],
    target: int,
    req: PresentationRequest,
) -> List[SlideOutline]:
    if len(slides) == target:
        # Also re-number in case of gaps.
        for i, s in enumerate(slides, start=1):
            s.slide_number = i
        return slides

    if len(slides) > target:
        slides = slides[:target]
    else:
        # Pad with generic content slides based on topic.
        while len(slides) < target:
            n = len(slides) + 1
            slides.append(
                SlideOutline(
                    slide_number=n,
                    slide_type="content",
                    title=f"Key Insight {n}",
                    objective=f"Expand on an important angle of {req.topic}.",
                    key_message="",
                    content_angle="",
                    suggested_visual="Relevant modern photograph",
                    image_keywords=[],
                    chart_needed=False,
                    speaker_note_intent="",
                )
            )

    for i, s in enumerate(slides, start=1):
        s.slide_number = i
    return slides
