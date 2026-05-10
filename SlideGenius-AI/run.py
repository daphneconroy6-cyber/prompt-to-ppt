"""
SlideGenius AI - Local entry point.

Run with:
    python run.py
"""
from __future__ import annotations

import os
import sys

import uvicorn


def main() -> None:
    host = os.getenv("APP_HOST", "0.0.0.0")
    port = int(os.getenv("APP_PORT", "8000"))
    reload_flag = os.getenv("APP_RELOAD", "true").lower() == "true"

    print(f"Starting SlideGenius AI on http://{host}:{port}")
    uvicorn.run(
        "backend.app.main:app",
        host=host,
        port=port,
        reload=reload_flag,
        log_level=os.getenv("LOG_LEVEL", "info").lower(),
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("SlideGenius AI stopped.")
        sys.exit(0)
