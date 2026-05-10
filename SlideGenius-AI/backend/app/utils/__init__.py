"""Utility helpers used across SlideGenius AI."""

from .color_utils import hex_to_rgb, mix_colors, rgb_to_hex, shade
from .file_utils import (
    build_output_filename,
    ensure_dir,
    list_output_files,
    resolve_safe_path,
    write_bytes_atomic,
)
from .image_utils import crop_to_aspect, download_image, fit_image, validate_image_file
from .json_utils import extract_first_json_block, safe_json_dumps, safe_json_loads
from .retry_utils import async_retry
from .text_utils import (
    clamp_bullets,
    pluralize,
    shorten,
    slugify,
    strip_markdown_fences,
    truncate_words,
)

__all__ = [
    "hex_to_rgb",
    "rgb_to_hex",
    "mix_colors",
    "shade",
    "build_output_filename",
    "ensure_dir",
    "list_output_files",
    "resolve_safe_path",
    "write_bytes_atomic",
    "crop_to_aspect",
    "download_image",
    "fit_image",
    "validate_image_file",
    "extract_first_json_block",
    "safe_json_dumps",
    "safe_json_loads",
    "async_retry",
    "clamp_bullets",
    "pluralize",
    "shorten",
    "slugify",
    "strip_markdown_fences",
    "truncate_words",
]
