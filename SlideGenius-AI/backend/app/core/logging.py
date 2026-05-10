"""
Logging configuration using loguru with a Rich fallback.

Never logs full API keys — use `mask_secret` from security.py for that.
"""
from __future__ import annotations

import logging
import sys
from typing import Any

try:
    from loguru import logger as _loguru_logger  # type: ignore
    _HAS_LOGURU = True
except Exception:  # pragma: no cover
    _HAS_LOGURU = False
    _loguru_logger = None  # type: ignore


_CONFIGURED = False


def configure_logging(level: str = "INFO") -> None:
    """Configure process-wide logging exactly once."""
    global _CONFIGURED
    if _CONFIGURED:
        return

    level_upper = (level or "INFO").upper()

    if _HAS_LOGURU and _loguru_logger is not None:
        _loguru_logger.remove()
        _loguru_logger.add(
            sys.stderr,
            level=level_upper,
            colorize=True,
            backtrace=False,
            diagnose=False,
            format=(
                "<green>{time:YYYY-MM-DD HH:mm:ss}</green> "
                "| <level>{level: <8}</level> "
                "| <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> "
                "- <level>{message}</level>"
            ),
        )

        # Bridge stdlib logging -> loguru so FastAPI/uvicorn/httpx logs flow too.
        class InterceptHandler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:  # pragma: no cover
                try:
                    level_: str | int = _loguru_logger.level(record.levelname).name
                except ValueError:
                    level_ = record.levelno
                frame, depth = logging.currentframe(), 2
                while frame and frame.f_code.co_filename == logging.__file__:
                    frame = frame.f_back
                    depth += 1
                _loguru_logger.opt(depth=depth, exception=record.exc_info).log(
                    level_, record.getMessage()
                )

        logging.basicConfig(handlers=[InterceptHandler()], level=level_upper, force=True)
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "httpx"):
            logging.getLogger(name).handlers = [InterceptHandler()]
            logging.getLogger(name).propagate = False
    else:  # pragma: no cover
        logging.basicConfig(
            level=level_upper,
            format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            stream=sys.stderr,
        )

    _CONFIGURED = True


def get_logger(name: str = "slidegenius") -> Any:
    """Return a logger. Uses loguru when available."""
    if not _CONFIGURED:
        configure_logging()
    if _HAS_LOGURU and _loguru_logger is not None:
        return _loguru_logger.bind(module=name)
    return logging.getLogger(name)
