"""Process configuration defaults."""

from enum import StrEnum


__all__ = ["AppEnv", "ConfigDefaults", "ConfigDescription", "EnvFile", "EnvPrefix", "ProcessSuffix"]


class AppEnv(StrEnum):
    """Known deployment environments."""

    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class ConfigDefaults:
    """Default values for :class:`~app.infrastructure.config.settings.Settings`."""

    APP_NAME = "yaddd-example"
    APP_ENV = AppEnv.LOCAL
    LOG_LEVEL = "INFO"
    API_HOST = "0.0.0.0"
    API_PORT = 8000
    API_WORKERS = 1
    WORKER_HOST = "0.0.0.0"
    WORKER_PORT = 8001
    DATABASE_URL = "sqlite+aiosqlite:///./yaddd-example.db"
    DB_ECHO = False
    BROKER_URL = "redis://localhost:6379/0"
    BROKER_EVENTS_CHANNEL = "domain-events"
    PROBE_TIMEOUT = 2.0


class ConfigDescription:
    """Descriptions of :class:`~app.infrastructure.config.settings.Settings` fields."""

    APP_NAME = "Application name used in logs and API metadata"
    APP_ENV = "Deployment environment"
    LOG_LEVEL = "Minimum log level"
    API_HOST = "Interface the HTTP API binds to"
    API_PORT = "Port the HTTP API listens on"
    API_WORKERS = "Number of HTTP API worker processes"
    WORKER_HOST = "Interface the worker health endpoint binds to"
    WORKER_PORT = "Port the worker health endpoint listens on"
    DATABASE_URL = "SQLAlchemy database URL"
    DB_ECHO = "Log every SQL statement"
    BROKER_URL = "Message broker URL"
    BROKER_EVENTS_CHANNEL = "Broker channel domain events are published to"
    PROBE_TIMEOUT = "Timeout of a single health probe, in seconds"


class EnvPrefix:
    """Prefix of every environment variable read by settings."""

    YADDD = "YADDD_"


class EnvFile:
    """Dotenv configuration."""

    PATH = ".env"


class ProcessSuffix:
    """Suffixes appended to process names."""

    API = ".api"
