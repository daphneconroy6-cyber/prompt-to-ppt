"""
FastAPI application entry point for SlideGenius AI.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, Dict

# Load .env BEFORE any settings/logger import so everything sees the vars.
try:
    from dotenv import load_dotenv  # type: ignore
    from pathlib import Path as _Path
    _env_file = _Path(__file__).resolve().parents[2] / ".env"
    if _env_file.exists():
        load_dotenv(dotenv_path=str(_env_file), override=False)
except Exception:
    pass

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .api.routes import download as download_routes
from .api.routes import generate as generate_routes
from .api.routes import health as health_routes
from .core.config import get_settings
from .core.exceptions import SlideGeniusError
from .core.logging import configure_logging, get_logger
from .core.security import mask_secret


logger = get_logger("main")


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    settings.ensure_directories()
    logger.info(
        "SlideGenius AI {v} starting | env={e} | xai_key={k} | providers={p}",
        v=__version__,
        e=settings.app_env,
        k=mask_secret(settings.xai_api_key),
        p=settings.configured_image_providers(),
    )
    yield
    logger.info("SlideGenius AI shutting down.")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Local-first PowerPoint generation powered by Grok/xAI and python-pptx."
        ),
        lifespan=_lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # Permissive CORS — this is a local tool. Tighten if exposing publicly.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routes
    app.include_router(health_routes.router)
    app.include_router(generate_routes.router)
    app.include_router(download_routes.router)

    # Root -> quick status
    @app.get("/", include_in_schema=False)
    async def _root() -> Dict[str, Any]:
        return {
            "app": settings.app_name,
            "version": __version__,
            "status": "ok",
            "docs": "/docs",
        }

    # ---- Exception handlers ----

    @app.exception_handler(SlideGeniusError)
    async def _slidegenius_handler(request: Request, exc: SlideGeniusError) -> JSONResponse:
        logger.warning("SlideGeniusError on {p}: {m}", p=request.url.path, m=exc.message)
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.info("Validation error on {p}", p=request.url.path)
        return JSONResponse(
            status_code=422,
            content={
                "error": "invalid_request",
                "message": "Request validation failed.",
                "details": jsonable_encoder(exc.errors()),
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": "http_error",
                "message": exc.detail if isinstance(exc.detail, str) else "HTTP error",
                "details": {},
            },
        )

    @app.exception_handler(Exception)
    async def _generic_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on {p}: {e}", p=request.url.path, e=str(exc))
        return JSONResponse(
            status_code=500,
            content={
                "error": "internal_error",
                "message": "An unexpected error occurred.",
                "details": {},
            },
        )

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.app.main:app",
        host=os.getenv("APP_HOST", "0.0.0.0"),
        port=int(os.getenv("APP_PORT", "8000")),
        reload=os.getenv("APP_RELOAD", "true").lower() == "true",
    )
