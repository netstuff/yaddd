"""Pydantic schemas for the standard health report."""

from pydantic import BaseModel, Field

from yaddd.shared.application.health import HealthReport, ProbeStatus
from yaddd_pydantic.schemas import PydanticApplicationResponse


__all__ = ["HealthCheckResponse", "HealthResponse"]


class HealthResponse(PydanticApplicationResponse[HealthReport]):
    """Rendered health report for pydantic-based edges."""

    status: ProbeStatus = Field(description="Aggregated status of every dependency check")
    ready: bool = Field(description="Whether the process is ready to serve traffic")
    checks: list["HealthCheckResponse"] = Field(description="Outcome of each dependency check")

    @classmethod
    def from_dto(cls, dto: HealthReport) -> "HealthResponse":
        """Render an aggregated report as a response body."""
        checks = [
            HealthCheckResponse(name=check.name, status=check.status, detail=check.detail) for check in dto.checks
        ]
        return cls(status=dto.status, ready=dto.ready, checks=checks)


class HealthCheckResponse(BaseModel):
    """Outcome of a single dependency check."""

    name: str = Field(description="Name of the checked dependency")
    status: ProbeStatus = Field(description="Outcome of this dependency check")
    detail: str | None = Field(default=None, description="Diagnostic detail when the check is not healthy")
