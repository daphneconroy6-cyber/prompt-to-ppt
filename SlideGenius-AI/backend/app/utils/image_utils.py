"""Image download, validation, and manipulation helpers (Pillow + httpx)."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Optional, Tuple

import httpx
from PIL import Image, ImageOps

from .file_utils import ensure_dir


_MAX_BYTES = 25 * 1024 * 1024  # 25 MB
_DEFAULT_TIMEOUT = 30.0


async def download_image(
    url: str,
    dest_dir: Path,
    *,
    timeout: float = _DEFAULT_TIMEOUT,
    filename_hint: Optional[str] = None,
) -> Optional[Path]:
    """
    Download an image URL to `dest_dir`. Returns the saved path or None on any failure.
    Never raises — downloads are best-effort.
    """
    if not url:
        return None
    ensure_dir(dest_dir)
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "SlideGeniusAI/1.0"},
        ) as client:
            resp = await client.get(url)
            if resp.status_code >= 400:
                return None
            data = resp.content
            if not data or len(data) > _MAX_BYTES:
                return None
    except Exception:
        return None

    # Hash-based filename to avoid collisions and sanitize suffix.
    digest = hashlib.sha1(data).hexdigest()[:16]
    suffix = ".jpg"
    try:
        Image.open(io.BytesIO(data)).verify()
    except Exception:
        return None
    try:
        fmt = Image.open(io.BytesIO(data)).format
        if fmt:
            suffix = "." + fmt.lower().replace("jpeg", "jpg")
    except Exception:
        pass

    safe_hint = (filename_hint or "img").replace("/", "_").replace("\\", "_")[:40]
    out_path = Path(dest_dir) / f"{safe_hint}_{digest}{suffix}"
    try:
        out_path.write_bytes(data)
    except OSError:
        return None
    return out_path


def validate_image_file(path: Path) -> bool:
    """Return True iff the file opens as a valid, non-tiny image."""
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            w, h = im.size
            return w >= 160 and h >= 120
    except Exception:
        return False


def crop_to_aspect(path: Path, target_ratio: float) -> Optional[Path]:
    """Center-crop an image to the target aspect ratio (width/height). Overwrites the file."""
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            w, h = im.size
            current = w / h if h else target_ratio
            if abs(current - target_ratio) < 0.01:
                im.save(path, quality=90)
                return path
            if current > target_ratio:
                new_w = int(h * target_ratio)
                left = (w - new_w) // 2
                im = im.crop((left, 0, left + new_w, h))
            else:
                new_h = int(w / target_ratio)
                top = (h - new_h) // 2
                im = im.crop((0, top, w, top + new_h))
            im.save(path, quality=90)
            return path
    except Exception:
        return None


def fit_image(path: Path, max_width: int = 1920, max_height: int = 1080) -> Optional[Path]:
    """Resize an image in-place so it fits within `max_width x max_height`."""
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((max_width, max_height), Image.LANCZOS)
            im.save(path, quality=90)
            return path
    except Exception:
        return None


def image_dimensions(path: Path) -> Optional[Tuple[int, int]]:
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None
