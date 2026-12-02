"""Application settings, read from environment variables prefixed with ``TYCOON_``."""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.game.balance import Balance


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

    @model_validator(mode="after")
    def _check_intervals(self) -> Settings:
        if self.event_max_interval < self.event_min_interval:
            raise ValueError("event_max_interval must be >= event_min_interval")
        return self

    def balance(self) -> Balance:
        return replace(
            Balance(),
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
