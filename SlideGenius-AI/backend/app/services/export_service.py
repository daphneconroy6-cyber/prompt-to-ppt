"""Export helpers: build safe filenames + download URLs for generated decks."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..core.config import Settings, get_settings
from ..core.security import safe_filename
from ..utils.file_utils import build_output_filename


class ExportService:
    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def build_filename(
        self,
        *,
        brand_name: str,
        topic: str,
        override: Optional[str] = None,
    ) -> str:
        return build_output_filename(
            brand_name=brand_name,
            topic=topic,
            extension="pptx",
            override=override,
        )

    def output_path_for(self, filename: str) -> Path:
        fname = safe_filename(Path(filename).stem) + ".pptx"
        return self.settings.output_path / fname

    def download_url_for(self, filename: str) -> str:
        return f"/api/download/{filename}"
