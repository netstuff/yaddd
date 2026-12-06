"""Health vocabulary shared by probes, use cases and edge renderers.

A probe answers two questions separately:

- **liveness** — is the process itself healthy? Never touches dependencies;
- **readiness** — can the process serve traffic right now? Depends on the
  database and the broker being reachable.

The vocabulary lives in the application layer because both sides of the edge
depend on it: ``infrastructure`` produces reports through the probe ports,
``presentation`` renders them without recomputing anything — and presentation
may not import infrastructure. The aggregation policy (worst status wins,
ready means not down) is application policy, not a transport detail.
"""

from dataclasses import dataclass
from enum import StrEnum


__all__ = ["CheckResult", "HealthReport", "ProbeStatus"]


class ProbeStatus(StrEnum):
    """Possible outcomes of a health check."""

    OK = "ok"
    DEGRADED = "degraded"
    DOWN = "down"


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Outcome of a single dependency check."""

    name: str
    status: ProbeStatus
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class HealthReport:
    """Aggregated outcome of every check the probe runs."""

    checks: tuple[CheckResult, ...] = ()

    @property
    def status(self) -> ProbeStatus:
        """Worst status across all checks."""
        if any(check.status == ProbeStatus.DOWN for check in self.checks):
            return ProbeStatus.DOWN
        if any(check.status == ProbeStatus.DEGRADED for check in self.checks):
            return ProbeStatus.DEGRADED
        return ProbeStatus.OK

    @property
    def ready(self) -> bool:
        """True when the process may accept traffic."""
        return self.status != ProbeStatus.DOWN
