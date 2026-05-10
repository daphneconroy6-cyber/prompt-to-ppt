"""Custom exceptions for SlideGenius AI."""
from __future__ import annotations

from typing import Any, Dict, Optional


class SlideGeniusError(Exception):
    """Base exception for all SlideGenius AI errors."""

    status_code: int = 500
    code: str = "slidegenius_error"

    def __init__(self, message: str, *, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        return {"error": self.code, "message": self.message, "details": self.details}


class MissingAPIKeyError(SlideGeniusError):
    status_code = 500
    code = "missing_api_key"


class AIResponseError(SlideGeniusError):
    status_code = 502
    code = "ai_response_error"


class JSONRepairError(SlideGeniusError):
    status_code = 502
    code = "json_repair_error"


class ImageProviderError(SlideGeniusError):
    status_code = 502
    code = "image_provider_error"


class PPTGenerationError(SlideGeniusError):
    status_code = 500
    code = "ppt_generation_error"


class InvalidRequestError(SlideGeniusError):
    status_code = 422
    code = "invalid_request"


class DownloadNotFoundError(SlideGeniusError):
    status_code = 404
    code = "download_not_found"
