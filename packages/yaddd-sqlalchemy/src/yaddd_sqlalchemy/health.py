"""Database health check for yaddd applications."""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from yaddd.shared.application.health import CheckResult, ProbeStatus, describe_failure


__all__ = ["DATABASE_CHECK_NAME", "DatabaseCheck"]

DATABASE_CHECK_NAME = "database"

_HEALTH_CHECK_QUERY = "SELECT 1"


class DatabaseCheck:
    """Runs ``SELECT 1`` against the configured database.

    Satisfies the ``NamedCheck`` port of the standard health vocabulary and
    plugs into ``CompositeHealthProbe``; never raises — a crashed probe is
    indistinguishable from a dependency that is down.
    """

    name = DATABASE_CHECK_NAME

    def __init__(self, session_maker: async_sessionmaker[AsyncSession], timeout: float) -> None:
        self._session_maker = session_maker
        self._timeout = timeout

    async def __call__(self) -> CheckResult:
        """Report whether the database answers a trivial query."""
        try:
            async with asyncio.timeout(self._timeout), self._session_maker() as session:
                await session.execute(text(_HEALTH_CHECK_QUERY))
        except Exception as exc:
            return CheckResult(name=self.name, status=ProbeStatus.DOWN, detail=describe_failure(exc))
        return CheckResult(name=self.name, status=ProbeStatus.OK)
