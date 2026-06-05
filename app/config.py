"""Centralized configuration using Pydantic settings.

All runtime configuration is loaded from environment variables (or a local
``.env`` file). This keeps secrets out of source control and makes the service
12-factor compliant.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="AFD_",
        extra="ignore",
    )

    # --- General ---
    app_name: str = "Autonomous Flakiness Detector"
    environment: Literal["local", "dev", "staging", "production"] = "local"
    log_level: str = "INFO"
    log_json: bool = True

    # --- Database ---
    database_url: str = Field(
        default="postgresql+psycopg2://afd:afd@localhost:5432/afd",
        description="SQLAlchemy database URL.",
    )
    db_echo: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 10

    # --- Flakiness thresholds ---
    # Risk levels are derived from the composite flakiness score (0..1).
    risk_low_max: float = 0.10
    risk_medium_max: float = 0.30
    risk_high_max: float = 0.60
    # >= risk_high_max is CRITICAL

    # Tests at HIGH or CRITICAL are auto-quarantined.
    quarantine_min_runs: int = 10
    # Consecutive green runs required for a quarantined test to recover.
    recovery_consecutive_passes: int = 20

    # Rolling windows analysed by the engine.
    rolling_windows: tuple[int, ...] = (10, 25, 50)

    # Isolation Forest contamination (expected proportion of anomalies).
    iforest_contamination: float = 0.15

    # --- Quarantine file ---
    quarantine_file: str = "data/quarantine.yaml"

    # --- Slack ---
    slack_webhook_url: str | None = None
    slack_enabled: bool = False
    slack_max_retries: int = 3
    slack_retry_backoff_seconds: float = 1.5

    # --- Scheduler ---
    scheduler_enabled: bool = False
    analysis_interval_minutes: int = 60


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
