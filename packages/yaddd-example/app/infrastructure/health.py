"""Broker health check: the one dependency probe without a plugin home.

The standard health vocabulary, the composite/liveness probes and the
database check come from ``yaddd.shared.application.health`` and
``yaddd-sqlalchemy``; only the FastStream broker check is app-specific,
because no ``yaddd-faststream`` package exists. Like every check it never
raises: a crashed probe is indistinguishable from a dependency that is down.
"""

from faststream.redis import RedisBroker
from yaddd.shared.application.health import CheckResult, ProbeStatus, describe_failure


__all__ = ["BROKER_CHECK_NAME", "BrokerCheck"]

BROKER_CHECK_NAME = "broker"
BROKER_PING_FAILURE_DETAIL = "broker ping returned False"


class BrokerCheck:
    """Asks the broker whether it is connected."""

    name = BROKER_CHECK_NAME

    def __init__(self, broker: RedisBroker, timeout: float) -> None:
        self._broker = broker
        self._timeout = timeout

    async def __call__(self) -> CheckResult:
        """Report whether the broker answers a ping."""
        try:
            connected = await self._broker.ping(timeout=self._timeout)
        except Exception as exc:
            return CheckResult(name=self.name, status=ProbeStatus.DOWN, detail=describe_failure(exc))
        if not connected:
            return CheckResult(name=self.name, status=ProbeStatus.DOWN, detail=BROKER_PING_FAILURE_DETAIL)
        return CheckResult(name=self.name, status=ProbeStatus.OK)
