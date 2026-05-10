"""Deck generation routes: /generate-ppt, /preview-outline, /improve-outline."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Body

from ...core.logging import get_logger
from ...models.request_models import (
    ImproveOutlineRequest,
    PresentationRequest,
)
from ...models.response_models import (
    OutlinePreviewResponse,
    PresentationResponse,
)
from ...services.outline_service import OutlineService
from ...services.ppt_service import PPTService


router = APIRouter(prefix="/api", tags=["generate"])
logger = get_logger("api.generate")


def _get_ppt_service() -> PPTService:
    # Single instance per process is fine; services are stateless beyond caches.
    return PPTService()


def _get_outline_service() -> OutlineService:
    return OutlineService()


@router.post(
    "/generate-ppt",
    response_model=PresentationResponse,
    summary="Generate a premium PowerPoint deck from a topic.",
)
async def generate_ppt(req: PresentationRequest) -> PresentationResponse:
    logger.info(
        "Generate request | topic={t} | slides={n} | style={s}",
        t=req.topic[:80],
        n=req.slide_count,
        s=req.style,
    )
    service = _get_ppt_service()
    return await service.generate_presentation(req)


@router.post(
    "/preview-outline",
    response_model=OutlinePreviewResponse,
    summary="Return the AI-generated outline for a topic without rendering a PPTX.",
)
async def preview_outline(req: PresentationRequest) -> OutlinePreviewResponse:
    logger.info("Outline preview | topic={t}", t=req.topic[:80])
    service = _get_ppt_service()
    return await service.preview_outline(req)


@router.post(
    "/improve-outline",
    summary="Improve an existing outline using the critic model.",
)
async def improve_outline(req: ImproveOutlineRequest = Body(...)) -> Dict[str, Any]:
    logger.info("Improve outline | topic={t} | {n} slides", t=req.topic[:80], n=len(req.outline))
    service = _get_outline_service()
    slides, change_log = await service.improve_outline(req)
    return {
        "topic": req.topic,
        "slide_count": len(slides),
        "outline": [s.model_dump() for s in slides],
        "change_log": change_log,
    }
