"""Unit tests: the pydantic health response schemas."""

from yaddd.shared.application.health import CheckResult, HealthReport, ProbeStatus
from yaddd_pydantic import HealthResponse


def test_health_response_renders_a_report() -> None:
    report = HealthReport(
        checks=(
            CheckResult("database", ProbeStatus.OK),
            CheckResult("broker", ProbeStatus.DOWN, detail="ping failed"),
        ),
    )

    response = HealthResponse.from_dto(report)

    assert response.status == ProbeStatus.DOWN
    assert not response.ready
    assert [check.name for check in response.checks] == ["database", "broker"]
    assert response.checks[1].detail == "ping failed"
    assert response.model_dump()["checks"][0] == {
        "name": "database",
        "status": ProbeStatus.OK,
        "detail": None,
    }
