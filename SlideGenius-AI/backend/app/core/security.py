"""Security helpers: secret masking, filename sanitization, download safety."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

from .exceptions import DownloadNotFoundError


_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._\- ]+")


def mask_secret(value: Optional[str], keep: int = 4) -> str:
    """Mask a secret for logging: `abcd...wxyz`. Never reveals middle."""
    if not value:
        return "<none>"
    v = value.strip()
    if len(v) <= keep * 2:
        return "*" * len(v)
    return f"{v[:keep]}...{v[-keep:]}"


def safe_filename(name: str, *, default: str = "presentation", max_length: int = 120) -> str:
    """Sanitize a user-supplied filename stem. Never includes path separators."""
    if not name or not name.strip():
        name = default
    # Drop path separators outright.
    name = name.replace("/", " ").replace("\\", " ")
    # Allow only safe characters.
    name = _SAFE_NAME_RE.sub("", name)
    # Collapse spaces, trim.
    name = re.sub(r"\s+", "_", name).strip("._ ")
    if not name:
        name = default
    return name[:max_length]


def validate_download_filename(filename: str, allowed_dir: Path) -> Path:
    """
    Validate a filename requested via the download endpoint.

    Prevents path traversal: the resolved path must be inside `allowed_dir`.
    Raises DownloadNotFoundError on any rejection.
    """
    if not filename or "/" in filename or "\\" in filename or filename.startswith("."):
        raise DownloadNotFoundError(
            "Invalid filename.", details={"filename": filename}
        )
    if os.path.basename(filename) != filename:
        raise DownloadNotFoundError("Invalid filename.", details={"filename": filename})
    if not filename.lower().endswith(".pptx"):
        raise DownloadNotFoundError(
            "Only .pptx downloads are allowed.", details={"filename": filename}
        )

    allowed_dir = allowed_dir.resolve()
    candidate = (allowed_dir / filename).resolve()
    try:
        candidate.relative_to(allowed_dir)
    except ValueError as exc:
        raise DownloadNotFoundError(
            "Path traversal rejected.", details={"filename": filename}
        ) from exc

    if not candidate.is_file():
        raise DownloadNotFoundError(
            "File not found.", details={"filename": filename}
        )
    return candidate
