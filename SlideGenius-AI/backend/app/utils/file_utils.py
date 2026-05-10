"""File and path helpers."""
from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import List

from ..core.security import safe_filename


def ensure_dir(path: Path) -> Path:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_safe_path(base_dir: Path, name: str) -> Path:
    """
    Resolve `name` inside `base_dir`. Rejects path traversal. Caller must handle
    non-existence.
    """
    base = Path(base_dir).resolve()
    candidate = (base / name).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"Path traversal rejected: {name!r}") from exc
    return candidate


def build_output_filename(
    *,
    brand_name: str,
    topic: str,
    extension: str = "pptx",
    override: str | None = None,
) -> str:
    """Build a safe, unique-ish filename for a generated deck."""
    if override:
        stem = safe_filename(override)
    else:
        brand_part = safe_filename(brand_name or "SlideGenius_AI")
        topic_part = safe_filename(topic or "presentation", max_length=60)
        stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
        stem = f"{brand_part}-{topic_part}-{stamp}"
    ext = extension.lstrip(".")
    return f"{stem}.{ext}"


def list_output_files(output_dir: Path, *, extension: str = ".pptx") -> List[str]:
    output_dir = Path(output_dir)
    if not output_dir.exists():
        return []
    return sorted(
        f.name for f in output_dir.iterdir()
        if f.is_file() and f.suffix.lower() == extension.lower()
    )


def write_bytes_atomic(path: Path, data: bytes) -> Path:
    """Atomic write: temp + rename. Avoids partial files on crash."""
    path = Path(path)
    ensure_dir(path.parent)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.remove(tmp_name)
            except OSError:
                pass
    return path
