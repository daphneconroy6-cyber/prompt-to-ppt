"""Hex <-> RGB helpers and simple color-math."""
from __future__ import annotations

from typing import Tuple


RGB = Tuple[int, int, int]


def _clean_hex(value: str) -> str:
    s = value.strip()
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        raise ValueError(f"Invalid hex color: {value!r}")
    try:
        int(s, 16)
    except ValueError as exc:
        raise ValueError(f"Invalid hex color: {value!r}") from exc
    return s.upper()


def hex_to_rgb(value: str) -> RGB:
    s = _clean_hex(value)
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def rgb_to_hex(rgb: RGB) -> str:
    r, g, b = [max(0, min(255, int(c))) for c in rgb]
    return f"#{r:02X}{g:02X}{b:02X}"


def mix_colors(a: str, b: str, t: float = 0.5) -> str:
    """Linear interpolation between two hex colors. t=0 -> a, t=1 -> b."""
    t = max(0.0, min(1.0, float(t)))
    ar, ag, ab = hex_to_rgb(a)
    br, bg, bb = hex_to_rgb(b)
    return rgb_to_hex((
        ar + (br - ar) * t,
        ag + (bg - ag) * t,
        ab + (bb - ab) * t,
    ))


def shade(color: str, amount: float) -> str:
    """
    Lighten (amount>0) or darken (amount<0) a hex color.
    `amount` in [-1, 1].
    """
    amount = max(-1.0, min(1.0, float(amount)))
    r, g, b = hex_to_rgb(color)
    if amount >= 0:
        r = r + (255 - r) * amount
        g = g + (255 - g) * amount
        b = b + (255 - b) * amount
    else:
        r = r * (1 + amount)
        g = g * (1 + amount)
        b = b * (1 + amount)
    return rgb_to_hex((r, g, b))
