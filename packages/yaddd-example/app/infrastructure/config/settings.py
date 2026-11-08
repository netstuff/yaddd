"""Environment-backed settings.

Every knob is a field with a development-friendly default, so the process
boots with no ``.env`` at all. Copy ``.env.example`` to ``.env`` to override
them; values are read from ``YADDD_*`` environment variables first.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.infrastructure.config.constants import AppEnv, ConfigDefaults, ConfigDescription, EnvFile, EnvPrefix
from app.shared.constants import Encoding


__all__ = ["Settings", "get_settings"]


class Settings(BaseSettings):
    """Configuration of every process in this application."""

    model_config = SettingsConfigDict(
        env_file=EnvFile.PATH,
        env_file_encoding=Encoding.UTF8,
        env_prefix=EnvPrefix.YADDD,
        extra="ignore",
    )

    app_name: str = Field(default=ConfigDefaults.APP_NAME, description=ConfigDescription.APP_NAME)
    app_env: AppEnv = Field(default=ConfigDefaults.APP_ENV, description=ConfigDescription.APP_ENV)
    log_level: str = Field(default=ConfigDefaults.LOG_LEVEL, description=ConfigDescription.LOG_LEVEL)

    api_host: str = Field(default=ConfigDefaults.API_HOST, description=ConfigDescription.API_HOST)
    api_port: int = Field(default=ConfigDefaults.API_PORT, description=ConfigDescription.API_PORT)
    api_workers: int = Field(default=ConfigDefaults.API_WORKERS, description=ConfigDescription.API_WORKERS)

    worker_host: str = Field(default=ConfigDefaults.WORKER_HOST, description=ConfigDescription.WORKER_HOST)
    worker_port: int = Field(default=ConfigDefaults.WORKER_PORT, description=ConfigDescription.WORKER_PORT)

    database_url: str = Field(default=ConfigDefaults.DATABASE_URL, description=ConfigDescription.DATABASE_URL)
    db_echo: bool = Field(default=ConfigDefaults.DB_ECHO, description=ConfigDescription.DB_ECHO)

    broker_url: str = Field(default=ConfigDefaults.BROKER_URL, description=ConfigDescription.BROKER_URL)
    broker_events_channel: str = Field(
        default=ConfigDefaults.BROKER_EVENTS_CHANNEL, description=ConfigDescription.BROKER_EVENTS_CHANNEL
    )

    probe_timeout: float = Field(
        default=ConfigDefaults.PROBE_TIMEOUT,
        gt=0,
        description=ConfigDescription.PROBE_TIMEOUT,
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings, read from the environment once."""
    return Settings()
