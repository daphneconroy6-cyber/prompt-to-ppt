"""
Model router — maps each pipeline stage to the appropriate Grok model.

Backed by environment variables so deployments can swap models without code
changes.
"""
from __future__ import annotations

from typing import Optional

from ..core.config import Settings, get_settings


class ModelRouter:
    """Select the right Grok model for each pipeline role."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    # --- role accessors ---

    def planner_model(self) -> str:
        return self.settings.grok_planner_model

    def research_model(self) -> str:
        return self.settings.grok_research_model

    def writer_model(self) -> str:
        return self.settings.grok_writer_model

    def fast_model(self) -> str:
        return self.settings.grok_fast_model

    def critic_model(self) -> str:
        return self.settings.grok_critic_model

    def design_model(self) -> str:
        return self.settings.grok_design_model

    def json_repair_model(self) -> str:
        return self.settings.grok_json_repair_model


# Convenience module-level singleton.
_router_singleton: Optional[ModelRouter] = None


def get_model_router() -> ModelRouter:
    global _router_singleton
    if _router_singleton is None:
        _router_singleton = ModelRouter()
    return _router_singleton
