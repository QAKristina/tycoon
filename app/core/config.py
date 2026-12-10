"""Application settings, read from environment variables prefixed with ``TYCOON_``."""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.game.balance import Balance
from app.game.profiles import DEFAULT_PROFILE, BalanceProfile, get_profile


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TYCOON_", env_file=".env", extra="ignore")

    app_name: str = "University Tycoon: UDG Edition"
    database_url: str = "sqlite:///./data/university_tycoon.db"
    offline_cap_hours: float = Field(default=8.0, gt=0, le=72)
    tick_seconds: float = Field(default=1.0, gt=0, le=60)
    event_min_interval: float = Field(default=45.0, gt=0)
    event_max_interval: float = Field(default=110.0, gt=0)
    max_clicks_per_second: float = Field(default=20.0, gt=0, le=100)
    random_seed: int | None = None
    # Economy: "balance_v1" (original numbers) or "balance_v2" (levels, upkeep, happiness).
    balance_profile: Literal["balance_v1", "balance_v2"] = DEFAULT_PROFILE  # type: ignore[assignment]

    # AI Rector. "planner" works offline with zero cost; "ollama" uses a local model
    # and falls back to the planner automatically when Ollama is down or slow.
    ai_provider: Literal["planner", "ollama"] = "planner"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ai_timeout: float = Field(default=10.0, gt=0, le=60)
    ai_interval: float = Field(default=25.0, ge=5, le=600)  # game-seconds between decisions
    ai_rollouts: int = Field(default=2, ge=1, le=50)
    ai_min_gap: float = Field(default=2.0, ge=0.5, le=120)  # real seconds between decisions
    # Where Ollama runs the model: "gpu" (fast) or "cpu" (frees the GPU, e.g. while
    # recording a video or rendering on a weak laptop). Threads: None = Ollama decides.
    ollama_device: Literal["gpu", "cpu"] = "gpu"
    ollama_threads: int | None = Field(default=None, ge=1, le=64)
    # Layers Ollama puts on the GPU (None = Ollama decides; 99 = all). Ollama's own split can
    # keep half the model on the CPU, which makes every decision slow and the GPU busy longer.
    ollama_gpu_layers: int | None = Field(default=None, ge=0, le=999)
    ai_background: bool = True  # tests switch the background thread off

    # Forum demo mode (?demo=1): prepared save, speed-up, trigger buttons.
    demo_enabled: bool = True

    @model_validator(mode="after")
    def _check_intervals(self) -> Settings:
        if self.event_max_interval < self.event_min_interval:
            raise ValueError("event_max_interval must be >= event_min_interval")
        return self

    def profile(self) -> BalanceProfile:
        return get_profile(self.balance_profile)

    def balance(self) -> Balance:
        """The profile's economy plus the operational settings from the environment."""
        return replace(
            self.profile().balance,
            offline_cap_seconds=self.offline_cap_hours * 3600,
            tick_seconds=self.tick_seconds,
            event_min_interval=self.event_min_interval,
            event_max_interval=self.event_max_interval,
            max_clicks_per_second=self.max_clicks_per_second,
            click_burst=self.max_clicks_per_second * 2,
        )


@lru_cache
def get_settings() -> Settings:
    """Settings are read once per process - a cached accessor instead of a Singleton class."""
    return Settings()
