"""Unit tests: framework-free rendering of the standard health report."""

from http import HTTPStatus

from yaddd.shared.application.health import CheckResult, HealthReport, ProbeStatus
from yaddd.shared.presentation.health import HealthPayloadKey, health_status_code, report_payload


def test_report_renders_a_json_payload() -> None:
    report = HealthReport(checks=(CheckResult("database", ProbeStatus.OK),))

    assert report_payload(report) == {
        HealthPayloadKey.STATUS: ProbeStatus.OK,
        HealthPayloadKey.READY: True,
        HealthPayloadKey.CHECKS: [
            {
                HealthPayloadKey.NAME: "database",
                HealthPayloadKey.STATUS: ProbeStatus.OK,
                HealthPayloadKey.DETAIL: None,
            }
        ],
    }


def test_status_code_is_200_when_ready() -> None:
    report = HealthReport(checks=(CheckResult("database", ProbeStatus.OK),))

    assert health_status_code(report) == HTTPStatus.OK


def test_status_code_is_503_when_down() -> None:
    report = HealthReport(checks=(CheckResult("database", ProbeStatus.DOWN),))

    assert health_status_code(report) == HTTPStatus.SERVICE_UNAVAILABLE
