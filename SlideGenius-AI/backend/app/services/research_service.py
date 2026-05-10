"""Research service: uses Grok (with web search) to gather facts and sources."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..core.config import Settings, get_settings
from ..core.logging import get_logger
from ..models.request_models import PresentationRequest
from ..models.slide_models import ResearchResult, ResearchSource, SlideOutline
from .ai_json import call_grok_json, ensure_dict
from .grok_client import GrokClient
from .model_router import ModelRouter, get_model_router
from .prompt_factory import build_research_prompt


logger = get_logger("research_service")


class ResearchService:
    def __init__(
        self,
        client: Optional[GrokClient] = None,
        router: Optional[ModelRouter] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client or GrokClient(self.settings)
        self.router = router or get_model_router()

    # ---- Public ----

    async def research_topic(self, req: PresentationRequest) -> ResearchResult:
        """Top-level research for the whole deck."""
        if not req.include_research:
            return ResearchResult()

        prompt = build_research_prompt(req)
        data = await self._call(prompt)
        result = self._parse_research(data)
        logger.info(
            "Top-level research: {f} facts, {s} stats, {src} sources",
            f=len(result.key_facts),
            s=len(result.statistics),
            src=len(result.sources),
        )
        return result

    async def research_slide(
        self,
        req: PresentationRequest,
        slide: SlideOutline,
    ) -> Dict[str, Any]:
        """Per-slide research. Returns a dict suitable to feed the writer prompt."""
        if not req.include_research or not self.settings.per_slide_research_enabled:
            return {}

        focus = f"{slide.title} — {slide.objective or slide.content_angle or ''}".strip()
        prompt = build_research_prompt(req, slide_focus=focus)
        try:
            data = await self._call(prompt)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Per-slide research failed for #{n}: {e}", n=slide.slide_number, e=str(exc))
            return {}
        res = self._parse_research(data)
        return {
            "slide_number": slide.slide_number,
            "focus": focus,
            "key_facts": res.key_facts[:6],
            "statistics": res.statistics[:4],
            "sources": [s.model_dump() for s in res.sources[:5]],
        }

    # ---- Internals ----

    async def _call(self, prompt: Dict[str, str]) -> Any:
        use_search = bool(self.settings.ai_web_search_enabled)
        return await call_grok_json(
            self.client,
            self.router,
            model=self.router.research_model(),
            system_prompt=prompt["system"],
            user_prompt=prompt["user"],
            purpose="research",
            temperature=0.2,
            max_tokens=6000,
            use_web_search=use_search,
            schema_hint="topic_summary, key_facts[], statistics[], trends[], sources[]",
        )

    @staticmethod
    def _parse_research(data: Any) -> ResearchResult:
        d = ensure_dict(data)
        sources_raw = d.get("sources") or []
        sources: List[ResearchSource] = []
        if isinstance(sources_raw, list):
            for s in sources_raw:
                if not isinstance(s, dict):
                    continue
                url = str(s.get("url") or "").strip()
                title = str(s.get("title") or "").strip()
                if not title and not url:
                    continue
                if url and not url.lower().startswith(("http://", "https://")):
                    continue
                sources.append(
                    ResearchSource(
                        title=title or url,
                        url=url,
                        publisher=s.get("publisher"),
                        date=s.get("date"),
                        summary=s.get("summary"),
                    )
                )

        def _string_list(key: str) -> List[str]:
            raw = d.get(key)
            if not isinstance(raw, list):
                return []
            out: List[str] = []
            for v in raw:
                if isinstance(v, str) and v.strip():
                    out.append(v.strip())
                elif isinstance(v, dict):
                    txt = v.get("text") or v.get("fact") or v.get("value")
                    if isinstance(txt, str) and txt.strip():
                        out.append(txt.strip())
            return out

        return ResearchResult(
            topic_summary=str(d.get("topic_summary") or "").strip(),
            key_facts=_string_list("key_facts"),
            statistics=_string_list("statistics"),
            trends=_string_list("trends"),
            sources=sources,
        )
