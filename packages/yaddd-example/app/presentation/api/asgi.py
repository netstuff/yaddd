"""ASGI entrypoint of the API process.

Run it as ``api`` or ``uvicorn app.presentation.api.asgi:app``.
Both paths build the same container in the same process-local way, so probes,
logs and connection pools behave identically in development and in production.
"""

from typing import Final

import uvicorn

from app.composition import build_container, get_settings
from app.presentation.api.app import create_app


__all__ = ["app", "main"]

UVICORN_TARGET: Final = "app.presentation.api.asgi:app"
"""Import path uvicorn loads the API app from."""

app = create_app(build_container())


def main() -> None:
    """Serve the API with uvicorn."""
    settings = get_settings()
    uvicorn.run(
        UVICORN_TARGET,
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
