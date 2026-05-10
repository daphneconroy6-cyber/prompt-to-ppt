"""JSON helpers tolerant to AI response quirks (fences, prose, trailing commas)."""
from __future__ import annotations

import json
import re
from typing import Any, Optional

from .text_utils import strip_markdown_fences

try:
    import orjson  # type: ignore
    _HAS_ORJSON = True
except Exception:  # pragma: no cover
    _HAS_ORJSON = False


_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")


def _strip_trailing_commas(text: str) -> str:
    return _TRAILING_COMMA_RE.sub(r"\1", text)


def extract_first_json_block(text: str) -> Optional[str]:
    """
    Return the first well-balanced JSON object or array substring, or None.
    Scans for `{...}` or `[...]` balanced braces, honoring strings/escapes.
    """
    if not text:
        return None
    s = strip_markdown_fences(text)
    start_idx = -1
    opening = ""
    for i, ch in enumerate(s):
        if ch in "{[":
            start_idx = i
            opening = ch
            break
    if start_idx < 0:
        return None
    closing = "}" if opening == "{" else "]"
    depth = 0
    in_str = False
    esc = False
    for j in range(start_idx, len(s)):
        ch = s[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            continue
        if ch == opening:
            depth += 1
        elif ch == closing:
            depth -= 1
            if depth == 0:
                return s[start_idx : j + 1]
    return None


def safe_json_loads(text: str) -> Any:
    """
    Best-effort JSON load:
      1. direct parse,
      2. strip markdown fences,
      3. extract first JSON block,
      4. remove trailing commas and retry.

    Raises json.JSONDecodeError if everything fails.
    """
    if text is None:
        raise json.JSONDecodeError("empty response", "", 0)

    candidates = []
    raw = text.strip()
    candidates.append(raw)
    candidates.append(strip_markdown_fences(raw))
    block = extract_first_json_block(raw)
    if block:
        candidates.append(block)
        candidates.append(_strip_trailing_commas(block))
    candidates.append(_strip_trailing_commas(raw))

    last_exc: Optional[Exception] = None
    for c in candidates:
        if not c:
            continue
        try:
            if _HAS_ORJSON:
                return orjson.loads(c)
            return json.loads(c)
        except Exception as exc:  # noqa: BLE001 - try next candidate
            last_exc = exc
            continue

    if isinstance(last_exc, json.JSONDecodeError):
        raise last_exc
    raise json.JSONDecodeError(str(last_exc) if last_exc else "invalid JSON", text[:200], 0)


def safe_json_dumps(value: Any, *, indent: int = 2) -> str:
    if _HAS_ORJSON:
        opts = orjson.OPT_INDENT_2 if indent else 0
        return orjson.dumps(value, option=opts).decode("utf-8")
    return json.dumps(value, indent=indent, ensure_ascii=False, default=str)
