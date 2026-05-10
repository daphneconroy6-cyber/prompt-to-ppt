"""Text sanitation, truncation, and markdown helpers."""
from __future__ import annotations

import re
from typing import Iterable, List, Optional


_MARKDOWN_FENCE_RE = re.compile(
    r"^\s*```(?:json|JSON|javascript|js|yaml|yml|text)?\s*\n?(.*?)\n?\s*```\s*$",
    re.DOTALL,
)
_SLUG_STRIP_RE = re.compile(r"[^A-Za-z0-9._\- ]+")
_SPACES_RE = re.compile(r"\s+")


def strip_markdown_fences(text: str) -> str:
    """Remove a leading/trailing ```lang ... ``` wrapper if present."""
    if not text:
        return ""
    s = text.strip()
    m = _MARKDOWN_FENCE_RE.match(s)
    if m:
        return m.group(1).strip()
    return s


def slugify(value: str, *, max_length: int = 80, default: str = "presentation") -> str:
    """Lowercase, safe, filename-friendly slug."""
    if not value:
        return default
    s = _SLUG_STRIP_RE.sub("", value)
    s = _SPACES_RE.sub("_", s).strip("._-")
    if not s:
        return default
    return s[:max_length]


def truncate_words(text: str, max_words: int) -> str:
    if not text:
        return ""
    words = text.split()
    if len(words) <= max_words:
        return text.strip()
    return " ".join(words[:max_words]).rstrip(",.;:!?") + "..."


def shorten(text: str, max_chars: int) -> str:
    if not text:
        return ""
    s = text.strip()
    if len(s) <= max_chars:
        return s
    return s[: max_chars - 3].rstrip() + "..."


def clamp_bullets(
    bullets: Iterable[str],
    *,
    max_bullets: int = 4,
    max_words_per_bullet: int = 14,
) -> List[str]:
    """Enforce the presentation bullet rules: <=4 bullets, <=14 words each."""
    cleaned: List[str] = []
    for raw in bullets:
        if not raw:
            continue
        s = raw.strip().lstrip("-•* ").rstrip(".")
        s = _SPACES_RE.sub(" ", s)
        if not s:
            continue
        s = truncate_words(s, max_words_per_bullet).rstrip(".")
        cleaned.append(s)
        if len(cleaned) >= max_bullets:
            break
    return cleaned


def pluralize(n: int, singular: str, plural: Optional[str] = None) -> str:
    if n == 1:
        return f"{n} {singular}"
    return f"{n} {plural or singular + 's'}"
