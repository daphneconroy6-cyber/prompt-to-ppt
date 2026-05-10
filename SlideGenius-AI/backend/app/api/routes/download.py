"""`GET /api/download/{filename}` — safe PPTX download."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import FileResponse

from ...core.config import get_settings
from ...core.security import validate_download_filename


router = APIRouter(prefix="/api", tags=["download"])

PPTX_MIME = (
    "application/vnd.openxmlformats-officedocument.presentationml.presentation"
)


@router.get(
    "/download/{filename}",
    summary="Download a generated PPTX file (path-traversal-safe).",
)
async def download(filename: str) -> FileResponse:
    settings = get_settings()
    path = validate_download_filename(filename, settings.output_path)
    return FileResponse(
        path=str(path),
        media_type=PPTX_MIME,
        filename=path.name,
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/downloads",
    summary="List all generated PPTX files in the output folder.",
)
async def list_downloads() -> dict:
    from ...utils.file_utils import list_output_files

    settings = get_settings()
    files = list_output_files(settings.output_path, extension=".pptx")
    return {
        "count": len(files),
        "files": [
            {"filename": f, "download_url": f"/api/download/{f}"} for f in files
        ],
    }
