"""
Shared helper: call Grok, expect JSON back, repair with the JSON-repair model
if parsing fails. Used by every service that needs structured output.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from ..core.exceptions import AIResponseError, JSONRepairError
from ..core.logging import get_logger
from ..utils.json_utils import safe_json_loads
from .grok_client import GrokClient
from .model_router import ModelRouter
from .prompt_factory import build_json_repair_prompt


logger = get_logger("ai_json")


async def call_grok_json(
    client: GrokClient,
    router: ModelRouter,
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    purpose: str,
    temperature: float = 0.4,
    max_tokens: int = 8000,
    use_web_search: bool = False,
    schema_hint: str = "",
    response_format_json: bool = True,
) -> Any:
    """
    Call Grok expecting JSON. If parsing fails, call the JSON-repair model once.
    Returns the parsed JSON (dict/list). Never returns raw text.
    """
    raw = await client.chat(
        model=model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        purpose=purpose,
        use_web_search=use_web_search,
        response_format_json=response_format_json,
    )

    try:
        return safe_json_loads(raw)
    except Exception as first_exc:  # noqa: BLE001
        logger.warning(
            "JSON parse failed for purpose={p}; attempting repair. err={e}",
            p=purpose,
            e=str(first_exc)[:200],
        )

    # Repair pass
    repair = build_json_repair_prompt(raw, expected_schema_hint=schema_hint)
    try:
        repaired = await client.chat(
            model=router.json_repair_model(),
            system_prompt=repair["system"],
            user_prompt=repair["user"],
            temperature=0.0,
            max_tokens=max(2000, max_tokens // 2),
            purpose=f"{purpose}_json_repair",
            use_web_search=False,
            response_format_json=True,
        )
    except AIResponseError as exc:
        raise JSONRepairError(
            "JSON repair model failed.",
            details={"purpose": purpose, "error": str(exc)},
        ) from exc

    try:
        return safe_json_loads(repaired)
    except Exception as exc:  # noqa: BLE001
        raise JSONRepairError(
            "Grok returned JSON that could not be repaired.",
            details={"purpose": purpose, "error": str(exc)[:200]},
        ) from exc


def ensure_dict(obj: Any, *, default: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if isinstance(obj, dict):
        return obj
    return default or {}


def ensure_list(obj: Any) -> list:
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        # Some models wrap arrays in {"items": [...]}.
        for key in ("items", "slides", "layouts", "outline", "data", "results"):
            v = obj.get(key)
            if isinstance(v, list):
                return v
    return []
