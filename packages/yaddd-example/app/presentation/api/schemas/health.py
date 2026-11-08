"""HTTP schemas of the health endpoints."""

from pydantic import BaseModel, Field

from app.application.health import HealthReport, ProbeStatus
from app.presentation.api.constants import HealthFieldDescription


__all__ = ["HealthCheckResponse", "HealthResponse"]


class HealthResponse(BaseModel):
    """Rendered health report."""

    status: ProbeStatus = Field(description=HealthFieldDescription.STATUS)
    ready: bool = Field(description=HealthFieldDescription.READY)
    checks: list["HealthCheckResponse"] = Field(description=HealthFieldDescription.CHECKS)

    @classmethod
    def from_report(cls, report: HealthReport) -> "HealthResponse":
        """Render an aggregated report as a response body."""
        checks = [
            HealthCheckResponse(name=check.name, status=check.status, detail=check.detail) for check in report.checks
        ]
        return cls(status=report.status, ready=report.ready, checks=checks)


class HealthCheckResponse(BaseModel):
    """Outcome of a single dependency check."""

    name: str = Field(description=HealthFieldDescription.CHECK_NAME)
    status: ProbeStatus = Field(description=HealthFieldDescription.CHECK_STATUS)
    detail: str | None = Field(default=None, description=HealthFieldDescription.CHECK_DETAIL)
