"""Unit tests: the broker health check, the one app-specific probe."""

from faststream.redis import RedisBroker
from yaddd.shared.application.health import ProbeStatus

from app.infrastructure.health import BROKER_CHECK_NAME, BrokerCheck
from tests.shared.constants import UNREACHABLE_BROKER_URL


async def test_broker_check_reports_down_without_redis() -> None:
    broker = RedisBroker(url=UNREACHABLE_BROKER_URL)

    result = await BrokerCheck(broker, timeout=0.2)()

    assert result.name == BROKER_CHECK_NAME
    assert result.status == ProbeStatus.DOWN
    assert result.detail is not None
