"""Дамп базы через pg_dump (формат custom, восстановление — pg_restore)."""
import asyncio
import os

from sqlalchemy.engine import make_url

from app.errors import DomainError


async def dump(database_url: str) -> bytes:
    url = make_url(database_url)
    env = {**os.environ, "PGPASSWORD": url.password or ""}
    try:
        process = await asyncio.create_subprocess_exec(
            "pg_dump", "--format=custom", "--no-owner", "-h", url.host or "localhost", "-p", str(url.port or 5432),
            "-U", url.username or "postgres", url.database or "", env=env,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    except FileNotFoundError as error:
        raise DomainError("На сервере нет pg_dump — установите postgresql-client.") from error
    out, err = await process.communicate()
    if process.returncode:
        raise RuntimeError(f"pg_dump: {err.decode(errors='replace')[:500]}")
    return out
