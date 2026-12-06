"""Unit tests: standard health vocabulary and probes."""

import asyncio

from yaddd.shared.application.health import (
    CheckResult,
    CompositeHealthProbe,
    HealthReport,
    LivenessProbe,
    ProbeStatus,
    describe_failure,
)


class WorkingCheck:
    name = "working"

    def __init__(self, status: ProbeStatus = ProbeStatus.OK) -> None:
        self._status = status

    async def __call__(self) -> CheckResult:
        return CheckResult(name=self.name, status=self._status)


class ExplodingCheck:
    name = "exploding"

    async def __call__(self) -> CheckResult:
        raise ConnectionError("connection refused")


class SlowCheck:
    name = "slow"

    async def __call__(self) -> CheckResult:
        await asyncio.sleep(1.0)
        return CheckResult(name=self.name, status=ProbeStatus.OK)


def test_report_without_checks_is_ok() -> None:
    assert HealthReport().status == ProbeStatus.OK
    assert HealthReport().ready


def test_report_takes_the_worst_status() -> None:
    degraded = HealthReport(
        checks=(
            CheckResult("a", ProbeStatus.OK),
            CheckResult("b", ProbeStatus.DEGRADED),
            CheckResult("c", ProbeStatus.DOWN),
        ),
    )

    assert degraded.status == ProbeStatus.DOWN
    assert not degraded.ready


def test_degraded_is_still_ready() -> None:
    report = HealthReport(checks=(CheckResult("a", ProbeStatus.OK), CheckResult("b", ProbeStatus.DEGRADED)))

    assert report.status == ProbeStatus.DEGRADED
    assert report.ready


async def test_composite_aggregates_every_check() -> None:
    probe = CompositeHealthProbe(checks=(WorkingCheck(), WorkingCheck(ProbeStatus.DEGRADED)), timeout=1.0)

    report = await probe.report()

    assert [check.name for check in report.checks] == ["working", "working"]
    assert report.status == ProbeStatus.DEGRADED


async def test_composite_turns_exceptions_into_down() -> None:
    probe = CompositeHealthProbe(checks=(WorkingCheck(), ExplodingCheck()), timeout=1.0)

    report = await probe.report()

    failing = next(check for check in report.checks if check.name == "exploding")
    assert failing.status == ProbeStatus.DOWN
    assert failing.detail is not None
    assert report.status == "down"
    assert not report.ready


async def test_composite_turns_timeouts_into_down() -> None:
    probe = CompositeHealthProbe(checks=(SlowCheck(),), timeout=0.05)

    report = await probe.report()

    assert report.checks[0].status == ProbeStatus.DOWN


async def test_probe_handles_an_empty_check_list() -> None:
    assert (await CompositeHealthProbe(checks=(), timeout=1.0).report()).ready


async def test_liveness_never_touches_a_dependency() -> None:
    report = await LivenessProbe("api").report()

    assert report.status == ProbeStatus.OK
    assert report.ready
    assert [check.name for check in report.checks] == ["api"]


def test_describe_failure_omits_empty_messages() -> None:
    assert describe_failure(ConnectionError("refused")) == "ConnectionError: refused"
    assert describe_failure(ConnectionError()) == "ConnectionError"
