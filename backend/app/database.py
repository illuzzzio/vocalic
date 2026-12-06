from __future__ import annotations

from collections.abc import AsyncIterator
import logging
import re

from fastapi import HTTPException, status
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .config import settings


logger = logging.getLogger(__name__)

def _asyncpg_connection_settings(database_url: str | None) -> tuple[str | None, dict[str, object]]:
    """Normalize common Neon/Postgres URLs to SQLAlchemy's asyncpg driver.

    A plain ``postgresql://`` URL can otherwise select Psycopg when it is
    installed. Psycopg async is incompatible with Windows' default Proactor
    event loop, while asyncpg is supported by FastAPI/Uvicorn on Windows.
    """

    if not database_url:
        return None, {}

    normalized_url = re.sub(
        r"^postgres(?:ql)?(?:\+[a-z0-9_]+)?://", "postgresql+asyncpg://", database_url, count=1
    )
    url = make_url(normalized_url)
    query = dict(url.query)
    ssl_mode = query.pop("sslmode", None)
    # libpq-specific; asyncpg does not accept it as a connection argument.
    query.pop("channel_binding", None)
    normalized_url = url.set(query=query).render_as_string(hide_password=False)
    connect_args: dict[str, object] = {"timeout": 5}
    if ssl_mode:
        connect_args["ssl"] = ssl_mode
    return normalized_url, connect_args


database_url, database_connect_args = _asyncpg_connection_settings(settings.database_url)
engine = (
    create_async_engine(database_url, connect_args=database_connect_args, pool_pre_ping=True, pool_recycle=1800)
    if database_url
    else None
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False) if engine else None


async def get_db() -> AsyncIterator[AsyncSession]:
    if SessionLocal is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DATABASE_URL is not configured. Connect a Neon Postgres database first.",
        )
    async with SessionLocal() as session:
        try:
            yield session
        except HTTPException:
            raise
        except (OSError, TimeoutError, SQLAlchemyError) as exc:
            await session.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The Neon database is temporarily unavailable. Check DATABASE_URL and the database endpoint.",
            ) from exc


async def create_schema_if_enabled() -> bool:
    if engine is None or not settings.auto_create_schema:
        return engine is not None
    from .models import Base

    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    except (OSError, TimeoutError, SQLAlchemyError) as exc:
        # Keep the API available so the frontend receives a useful 503 instead
        # of a browser-level connection refusal while Neon is unreachable.
        logger.warning("Neon schema initialization skipped: %s", exc)
        return False
    return True


async def dispose_engine() -> None:
    if engine is not None:
        await engine.dispose()
