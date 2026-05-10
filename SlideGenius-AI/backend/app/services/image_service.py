"""
Image service — multi-provider stock-image fetch.

Provider order: Unsplash -> Pexels -> Pixabay -> OpenVerse.
Always degrades gracefully: missing keys, HTTP failures, empty results,
invalid files, and rate limits are swallowed. Returns a placeholder result
when all providers fail, so PPT generation never crashes on images.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from ..core.config import Settings, get_settings
from ..core.logging import get_logger
from ..models.slide_models import ImageResult, SlideContent
from ..utils.file_utils import ensure_dir
from ..utils.image_utils import (
    crop_to_aspect,
    download_image,
    fit_image,
    image_dimensions,
    validate_image_file,
)
from ..utils.text_utils import slugify
from .ai_json import call_grok_json, ensure_dict
from .grok_client import GrokClient
from .model_router import ModelRouter, get_model_router
from .prompt_factory import build_image_keyword_prompt


logger = get_logger("image_service")


_HTTP_TIMEOUT = 20.0
_USER_AGENT = "SlideGeniusAI/1.0 (+local)"


class ImageService:
    def __init__(
        self,
        client: Optional[GrokClient] = None,
        router: Optional[ModelRouter] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client or GrokClient(self.settings)
        self.router = router or get_model_router()
        ensure_dir(self.settings.temp_image_path)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    async def fetch_for_slide(self, slide: SlideContent) -> Optional[ImageResult]:
        """
        Fetch a best-effort image for a slide. Returns None for layouts that
        shouldn't use a photograph (title_hero uses abstract shapes, etc.).
        Returns a placeholder ImageResult when providers fail.
        """
        if not self._should_fetch_image(slide):
            return None

        query = await self._build_query(slide)
        logger.info("Slide #{n} image query: {q!r}", n=slide.slide_number, q=query)

        providers = self.settings.configured_image_providers()
        for provider in providers:
            try:
                result = await self._try_provider(provider, query, slide)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Image provider {p} failed for slide #{n}: {e}",
                    p=provider, n=slide.slide_number, e=str(exc)[:200],
                )
                continue
            if result:
                return result

        logger.info("No image found for slide #{n}; returning placeholder.", n=slide.slide_number)
        return ImageResult(
            path="",
            provider="placeholder",
            query=query,
            is_placeholder=True,
        )

    async def fetch_for_deck(
        self,
        slides: List[SlideContent],
        *,
        concurrency: int = 3,
    ) -> Dict[int, Optional[ImageResult]]:
        """Fetch all images in parallel (bounded)."""
        sem = asyncio.Semaphore(max(1, concurrency))

        async def _one(slide: SlideContent):
            async with sem:
                try:
                    return slide.slide_number, await self.fetch_for_slide(slide)
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "Image fetch error on slide #{n}: {e}",
                        n=slide.slide_number, e=str(exc)[:200],
                    )
                    return slide.slide_number, ImageResult(
                        path="", provider="placeholder", is_placeholder=True,
                        query=slide.image_search_query or slide.title,
                    )

        pairs = await asyncio.gather(*(_one(s) for s in slides))
        return dict(pairs)

    # ------------------------------------------------------------------ #
    # Query building (AI fast model, with safe fallback)
    # ------------------------------------------------------------------ #

    def _should_fetch_image(self, slide: SlideContent) -> bool:
        # Don't try to fetch photos for references / thank-you / pure-text slides.
        skip_types = {"references", "thank_you", "agenda", "section_divider"}
        skip_layouts = {"references", "thank_you", "agenda_cards", "section_divider"}
        if slide.slide_type in skip_types:
            return False
        if slide.layout_name in skip_layouts:
            return False
        return True

    async def _build_query(self, slide: SlideContent) -> str:
        if slide.image_search_query:
            return _clean_query(slide.image_search_query)
        try:
            prompt = build_image_keyword_prompt(
                slide_title=slide.title,
                slide_type=slide.slide_type,
                context=slide.visual_prompt or ", ".join(slide.bullets[:2]),
            )
            data = await call_grok_json(
                self.client,
                self.router,
                model=self.router.fast_model(),
                system_prompt=prompt["system"],
                user_prompt=prompt["user"],
                purpose=f"image_keywords_#{slide.slide_number}",
                temperature=0.3,
                max_tokens=400,
                schema_hint="query, alt_text",
            )
            d = ensure_dict(data)
            q = str(d.get("query") or "").strip()
            if q:
                return _clean_query(q)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Keyword-model fallback for slide #{n}: {e}",
                         n=slide.slide_number, e=str(exc)[:120])
        # Final fallback: title + first bullet.
        fallback = slide.title
        if slide.bullets:
            fallback = f"{slide.title} {slide.bullets[0]}"
        return _clean_query(fallback)

    # ------------------------------------------------------------------ #
    # Provider dispatch
    # ------------------------------------------------------------------ #

    async def _try_provider(
        self,
        provider: str,
        query: str,
        slide: SlideContent,
    ) -> Optional[ImageResult]:
        if provider == "unsplash" and self.settings.unsplash_access_key:
            return await self._unsplash(query, slide)
        if provider == "pexels" and self.settings.pexels_api_key:
            return await self._pexels(query, slide)
        if provider == "pixabay" and self.settings.pixabay_api_key:
            return await self._pixabay(query, slide)
        if provider == "openverse":
            return await self._openverse(query, slide)
        return None

    # ------------------------------------------------------------------ #
    # Unsplash
    # ------------------------------------------------------------------ #

    async def _unsplash(self, query: str, slide: SlideContent) -> Optional[ImageResult]:
        headers = {
            "Authorization": f"Client-ID {self.settings.unsplash_access_key}",
            "Accept-Version": "v1",
            "User-Agent": _USER_AGENT,
        }
        params = {
            "query": query,
            "per_page": 5,
            "orientation": "landscape",
            "content_filter": "high",
        }
        url = "https://api.unsplash.com/search/photos"
        data = await _get_json(url, headers=headers, params=params)
        if not data:
            return None
        results = data.get("results") or []
        for item in results:
            urls = (item or {}).get("urls") or {}
            img_url = urls.get("regular") or urls.get("full") or urls.get("small")
            if not img_url:
                continue
            user = (item.get("user") or {})
            author = user.get("name")
            author_url = (user.get("links") or {}).get("html")
            src_url = (item.get("links") or {}).get("html")
            saved = await self._download_and_finalize(img_url, slide, "unsplash")
            if saved:
                return ImageResult(
                    path=str(saved),
                    provider="unsplash",
                    author=author,
                    author_url=author_url,
                    source_url=src_url,
                    query=query,
                    width=_dim(saved, 0),
                    height=_dim(saved, 1),
                )
        return None

    # ------------------------------------------------------------------ #
    # Pexels
    # ------------------------------------------------------------------ #

    async def _pexels(self, query: str, slide: SlideContent) -> Optional[ImageResult]:
        headers = {
            "Authorization": self.settings.pexels_api_key or "",
            "User-Agent": _USER_AGENT,
        }
        params = {"query": query, "per_page": 5, "orientation": "landscape"}
        url = "https://api.pexels.com/v1/search"
        data = await _get_json(url, headers=headers, params=params)
        if not data:
            return None
        for item in data.get("photos") or []:
            src = (item or {}).get("src") or {}
            img_url = src.get("large2x") or src.get("large") or src.get("original") or src.get("medium")
            if not img_url:
                continue
            author = item.get("photographer")
            author_url = item.get("photographer_url")
            src_url = item.get("url")
            saved = await self._download_and_finalize(img_url, slide, "pexels")
            if saved:
                return ImageResult(
                    path=str(saved),
                    provider="pexels",
                    author=author,
                    author_url=author_url,
                    source_url=src_url,
                    query=query,
                    width=_dim(saved, 0),
                    height=_dim(saved, 1),
                )
        return None

    # ------------------------------------------------------------------ #
    # Pixabay
    # ------------------------------------------------------------------ #

    async def _pixabay(self, query: str, slide: SlideContent) -> Optional[ImageResult]:
        params = {
            "key": self.settings.pixabay_api_key or "",
            "q": query,
            "per_page": 5,
            "orientation": "horizontal",
            "safesearch": "true",
            "image_type": "photo",
        }
        url = "https://pixabay.com/api/"
        data = await _get_json(url, headers={"User-Agent": _USER_AGENT}, params=params)
        if not data:
            return None
        for item in data.get("hits") or []:
            img_url = (
                item.get("largeImageURL")
                or item.get("fullHDURL")
                or item.get("webformatURL")
            )
            if not img_url:
                continue
            saved = await self._download_and_finalize(img_url, slide, "pixabay")
            if saved:
                return ImageResult(
                    path=str(saved),
                    provider="pixabay",
                    author=item.get("user"),
                    author_url=f"https://pixabay.com/users/{item.get('user')}-{item.get('user_id')}/"
                               if item.get("user_id") else None,
                    source_url=item.get("pageURL"),
                    query=query,
                    width=_dim(saved, 0),
                    height=_dim(saved, 1),
                )
        return None

    # ------------------------------------------------------------------ #
    # OpenVerse (auth optional)
    # ------------------------------------------------------------------ #

    async def _openverse(self, query: str, slide: SlideContent) -> Optional[ImageResult]:
        headers = {"User-Agent": _USER_AGENT}
        token = await self._openverse_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        params = {
            "q": query,
            "page_size": 5,
            "license_type": "commercial,modification",
            "mature": "false",
        }
        url = "https://api.openverse.org/v1/images/"
        data = await _get_json(url, headers=headers, params=params)
        if not data:
            return None
        for item in data.get("results") or []:
            img_url = item.get("url") or item.get("thumbnail")
            if not img_url:
                continue
            saved = await self._download_and_finalize(img_url, slide, "openverse")
            if saved:
                return ImageResult(
                    path=str(saved),
                    provider="openverse",
                    author=item.get("creator"),
                    author_url=item.get("creator_url"),
                    source_url=item.get("foreign_landing_url") or item.get("related_url"),
                    query=query,
                    width=_dim(saved, 0),
                    height=_dim(saved, 1),
                )
        return None

    _openverse_token_cache: Optional[str] = None

    async def _openverse_token(self) -> Optional[str]:
        if self._openverse_token_cache:
            return self._openverse_token_cache
        cid = self.settings.openverse_client_id
        secret = self.settings.openverse_client_secret
        if not (cid and secret):
            return None
        try:
            async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
                r = await client.post(
                    "https://api.openverse.org/v1/auth_tokens/token/",
                    data={
                        "grant_type": "client_credentials",
                        "client_id": cid,
                        "client_secret": secret,
                    },
                    headers={"User-Agent": _USER_AGENT},
                )
                if r.status_code >= 400:
                    return None
                token = (r.json() or {}).get("access_token")
                if isinstance(token, str) and token:
                    self._openverse_token_cache = token
                    return token
        except Exception:
            return None
        return None

    # ------------------------------------------------------------------ #
    # Download + validate + fit
    # ------------------------------------------------------------------ #

    async def _download_and_finalize(
        self, img_url: str, slide: SlideContent, provider: str
    ) -> Optional[Path]:
        hint = f"{provider}_{slugify(slide.title, max_length=24)}"
        path = await download_image(
            img_url, self.settings.temp_image_path, filename_hint=hint
        )
        if not path:
            return None
        if not validate_image_file(path):
            try:
                path.unlink(missing_ok=True)  # type: ignore[arg-type]
            except Exception:
                pass
            return None
        # Resize for slide use (16:9) and a reasonable max size.
        fit_image(path, max_width=2000, max_height=1200)
        return path


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


async def _get_json(
    url: str,
    *,
    headers: Dict[str, str],
    params: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT, follow_redirects=True) as c:
            r = await c.get(url, headers=headers, params=params)
            if r.status_code == 429:
                logger.warning("Rate limited by {u}", u=url)
                return None
            if r.status_code >= 400:
                logger.debug("GET {u} -> {s}", u=url, s=r.status_code)
                return None
            return r.json()
    except Exception as exc:  # noqa: BLE001
        logger.debug("GET {u} failed: {e}", u=url, e=str(exc)[:120])
        return None


def _clean_query(q: str) -> str:
    if not q:
        return "abstract modern"
    # Drop anything that's not letters/digits/spaces; cap length.
    s = re.sub(r"[^A-Za-z0-9 \-]+", " ", q)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:120] or "abstract modern"


def _dim(path: Path, idx: int) -> Optional[int]:
    dims = image_dimensions(path)
    if not dims:
        return None
    return dims[idx]
