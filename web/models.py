"""Pydantic request/response models for the web API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HoldingInput(BaseModel):
    ticker: str
    shares: int | None = None
    cost_basis: str | None = None


class PortfolioInput(BaseModel):
    positions: list[HoldingInput] = Field(default_factory=list)
    cash: str | None = None
    risk_profile: str | None = None
    horizon: str | None = None


class RunRequest(BaseModel):
    ticker: str
    analysis_date: str
    asset_type: Literal["stock", "crypto"] | None = None
    analysts: list[str] = Field(
        default_factory=lambda: ["market", "social", "news", "fundamentals"]
    )
    research_depth: int = 1
    llm_provider: str = "openai"
    backend_url: str | None = None
    quick_model: str = ""
    deep_model: str = ""
    google_thinking_level: str | None = None
    openai_reasoning_effort: str | None = None
    anthropic_effort: str | None = None
    output_language: str = "English"
    portfolio: PortfolioInput | None = None
    checkpoint: bool | None = None
