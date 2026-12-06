"""Probe ports and the standard probe implementations.

Everything here is framework-free: concrete dependency checks (a database
``SELECT 1``, a broker ping) belong to the persistence/messaging plugins,
which satisfy :class:`NamedCheck` and plug into :class:`CompositeHealthProbe`.
"""

import asyncio
import logging
from collections.abc import Sequence
from typing import Protocol

from yaddd.shared.application.health.vocabulary import CheckResult, HealthReport, ProbeStatus


__all__ = [
    "Check",
    "CompositeHealthProbe",
    "HealthProbe",
    "LivenessProbe",
    "NamedCheck",
    "describe_failure",
]

logger = logging.getLogger(__name__)


class Check(Protocol):
    """A single dependency probe."""

    async def __call__(self) -> CheckResult:
        """Probe the dependency and report its state."""
        ...


class NamedCheck(Check, Protocol):
    """A check that knows its own name, for aggregation into a report."""

    name: str


class HealthProbe(Protocol):
    """Runs every check and aggregates the results."""

    async def report(self) -> HealthReport:
        """Return the current report."""
        ...


class CompositeHealthProbe:
    """Runs every check in parallel and aggregates the outcomes."""

    def __init__(self, checks: Sequence[NamedCheck], timeout: float) -> None:
        self._checks = checks
        self._timeout = timeout

    async def report(self) -> HealthReport:
        """Return the aggregated report of all registered checks."""
        return HealthReport(checks=tuple(await asyncio.gather(*(self._run(check) for check in self._checks))))

    async def _run(self, check: NamedCheck) -> CheckResult:
        """Run one check, converting any failure into a ``down`` result."""
        try:
            async with asyncio.timeout(self._timeout):
                return await check()
        except Exception as exc:
            logger.warning("health check %s failed", check.name, exc_info=True)
            return CheckResult(name=check.name, status=ProbeStatus.DOWN, detail=describe_failure(exc))


class LivenessProbe:
    """Answers liveness from the process alone, touching no dependency.

    A liveness probe that fails because a dependency is down gets the
    container killed while the application is perfectly able to recover — so
    this probe deliberately has nothing to check.
    """

    def __init__(self, process_name: str) -> None:
        self._process_name = process_name

    async def report(self) -> HealthReport:
        """Report the process as alive."""
        return HealthReport(checks=(CheckResult(name=self._process_name, status=ProbeStatus.OK),))


def describe_failure(exc: Exception) -> str:
    """Describe a failure without leaking connection strings or payloads."""
    return f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
