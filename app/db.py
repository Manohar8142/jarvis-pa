"""Neon Postgres access (psycopg 3, async pool)."""
from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

from app.config import settings

_pool: AsyncConnectionPool | None = None


async def open_pool() -> None:
    global _pool
    if settings.database_url and _pool is None:
        # strip stray whitespace/newlines that sneak in when the URL is pasted
        url = "".join(settings.database_url.split())
        _pool = AsyncConnectionPool(url, min_size=1, max_size=5, open=False, timeout=5)
        await _pool.open()


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def pool() -> AsyncConnectionPool:
    if _pool is None:
        raise RuntimeError("DATABASE_URL not set or pool not opened")
    return _pool


async def ping() -> str:
    """Return 'ok', 'not_configured', or 'error: ...'."""
    if not settings.database_url:
        return "not_configured"
    try:
        async with pool().connection(timeout=5) as conn:
            cur = await conn.execute("SELECT 1")
            row = await cur.fetchone()
            return "ok" if row and row[0] == 1 else "error: bad reply"
    except Exception as e:  # noqa: BLE001
        return f"error: {type(e).__name__}"
