"""Unit tests: the database health check."""

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from yaddd.shared.application.health import ProbeStatus
from yaddd_sqlalchemy import DATABASE_CHECK_NAME, DatabaseCheck


async def test_database_check_reports_ok(engine: AsyncEngine) -> None:
    check = DatabaseCheck(async_sessionmaker(engine, expire_on_commit=False), timeout=1.0)

    result = await check()

    assert result.name == DATABASE_CHECK_NAME
    assert result.status == ProbeStatus.OK


async def test_database_check_reports_down_when_unreachable(tmp_path: Path) -> None:
    unreachable = async_sessionmaker(
        create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'missing' / 'db.sqlite3'}"),
        expire_on_commit=False,
    )
    check = DatabaseCheck(unreachable, timeout=1.0)

    result = await check()

    assert result.status == ProbeStatus.DOWN
    assert result.detail is not None
