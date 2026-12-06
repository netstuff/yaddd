"""Framework-free rendering of the standard health report.

The application layer exposes the report as data; turning it into a wire
payload and an HTTP status is presentation work, so the standard rendering
lives here — reusable by any edge that does not use pydantic schemas (plain
ASGI endpoints, CLI output, custom frameworks). Pydantic-based edges use
``HealthResponse`` from ``yaddd-pydantic`` instead.
"""

from enum import StrEnum
from http import HTTPStatus
from typing import Any

from yaddd.shared.application.health import HealthReport


__all__ = ["HealthPayloadKey", "health_status_code", "report_payload"]


class HealthPayloadKey(StrEnum):
    """Keys of the JSON health report payload — protocol strings, never translated."""

    STATUS = "status"
    READY = "ready"
    CHECKS = "checks"
    NAME = "name"
    DETAIL = "detail"


def report_payload(report: HealthReport) -> dict[str, Any]:
    """Render the report as a JSON-ready mapping."""
    return {
        HealthPayloadKey.STATUS: report.status,
        HealthPayloadKey.READY: report.ready,
        HealthPayloadKey.CHECKS: [
            {
                HealthPayloadKey.NAME: check.name,
                HealthPayloadKey.STATUS: check.status,
                HealthPayloadKey.DETAIL: check.detail,
            }
            for check in report.checks
        ],
    }


def health_status_code(report: HealthReport) -> int:
    """Map the report onto the standard readiness status: 200 or 503."""
    return int(HTTPStatus.OK if report.ready else HTTPStatus.SERVICE_UNAVAILABLE)
