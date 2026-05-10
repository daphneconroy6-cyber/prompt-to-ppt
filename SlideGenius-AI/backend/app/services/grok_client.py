"""
Async client for xAI / Grok (OpenAI-compatible chat-completions API).

Security:
- API key is read from Settings only; never hardcoded.
- Logs use `mask_secret` — full keys are never printed.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import httpx

from ..core.config import Settings, get_settings
from ..core.exceptions import AIResponseError, MissingAPIKeyError
from ..core.logging import get_logger
from ..core.security import mask_secret
from ..utils.retry_utils import async_retry


logger = get_logger("grok_client")


class GrokClient:
    """Thin async wrapper around xAI's OpenAI-compatible `/chat/completions`."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    # ---- Public API ----

    async def chat(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.4,
        max_tokens: int = 8000,
        purpose: str = "general",
        use_web_search: bool = False,
        response_format_json: bool = False,
    ) -> str:
        """
        Send a single chat request. Returns the assistant's text content.

        Raises:
            MissingAPIKeyError: when XAI_API_KEY is not configured.
            AIResponseError: on transport / API / empty-response failures.
        """
        if not self.settings.has_xai_key():
            raise MissingAPIKeyError(
                "XAI_API_KEY is not set. Add it to your .env file.",
                details={"env_var": "XAI_API_KEY"},
            )

        payload: Dict[str, Any] = {
            "model": model,
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if response_format_json:
            # xAI supports OpenAI-style response_format.
            payload["response_format"] = {"type": "json_object"}

        if use_web_search and self.settings.ai_web_search_enabled:
            # xAI live-search extension.
            payload["search_parameters"] = {
                "mode": "auto",
                "return_citations": True,
            }

        logger.info(
            "Grok call | purpose={p} | model={m} | web_search={w} | key={k}",
            p=purpose,
            m=model,
            w=bool(use_web_search and self.settings.ai_web_search_enabled),
            k=mask_secret(self.settings.xai_api_key),
        )

        async def _do_request() -> str:
            return await self._post(payload)

        try:
            text = await async_retry(
                _do_request,
                attempts=max(1, self.settings.ai_max_retries),
                min_wait=1.0,
                max_wait=12.0,
                exceptions=(httpx.HTTPError, AIResponseError),
            )
        except MissingAPIKeyError:
            raise
        except Exception as exc:
            logger.error("Grok call failed | purpose={p} | err={e}", p=purpose, e=str(exc))
            raise AIResponseError(
                f"Grok request failed for purpose={purpose}: {exc}",
                details={"model": model, "purpose": purpose},
            ) from exc

        if not text:
            raise AIResponseError(
                "Grok returned empty content.",
                details={"model": model, "purpose": purpose},
            )
        return text

    # ---- Internals ----

    async def _post(self, payload: Dict[str, Any]) -> str:
        url = f"{self.settings.xai_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.xai_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        timeout = httpx.Timeout(self.settings.ai_timeout_seconds, connect=30.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                resp = await client.post(url, headers=headers, content=json.dumps(payload))
            except httpx.HTTPError as exc:
                raise AIResponseError(f"Transport error: {exc}") from exc

            if resp.status_code >= 400:
                body_preview = resp.text[:400] if resp.text else ""
                raise AIResponseError(
                    f"xAI HTTP {resp.status_code}",
                    details={"status": resp.status_code, "body": body_preview},
                )
            try:
                data = resp.json()
            except ValueError as exc:
                raise AIResponseError("Non-JSON response from xAI.") from exc

        return _extract_text(data)


def _extract_text(data: Dict[str, Any]) -> str:
    """Extract the assistant's text from an OpenAI-compatible response."""
    choices: List[Dict[str, Any]] = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    # Standard path
    content = message.get("content")
    if isinstance(content, str):
        return content
    # Some providers return a list of content parts.
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, dict):
                t = item.get("text") or item.get("content")
                if isinstance(t, str):
                    parts.append(t)
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)
    return ""
