import os
import ssl
from typing import Annotated, AsyncGenerator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from decouple import config
from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def normalize_async_db_url(raw_url: str) -> tuple[str, dict]:
    """Convert any Postgres DSN (e.g. Neon pooler URI) into an asyncpg-safe URL + connect_args."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parts = urlsplit(url)
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)

    ssl_required = False
    is_pooler = "-pooler." in (parts.hostname or "")
    filtered_pairs: list[tuple[str, str]] = []

    for key, value in query_pairs:
        lk = key.lower()
        if lk == "sslmode":
            if value.lower() in {"require", "verify-ca", "verify-full"}:
                ssl_required = True
            continue
        if lk == "channel_binding":
            # asyncpg handles TLS directly and rejects libpq's channel_binding param
            continue
        if lk == "ssl":
            if value.lower() in {"true", "1", "require"}:
                ssl_required = True
            continue
        filtered_pairs.append((key, value))

    clean_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(filtered_pairs), parts.fragment)
    )

    connect_args: dict = {}
    if ssl_required or "neon.tech" in (parts.hostname or ""):
        connect_args["ssl"] = ssl.create_default_context()
    if is_pooler:
        # Disable asyncpg prepared statement cache behind PgBouncer transaction pooling
        connect_args["statement_cache_size"] = 0
        connect_args["prepared_statement_cache_size"] = 0

    return clean_url, connect_args


RAW_DATABASE_URL = config("DATABASE_URL")
DATABASE_URL, DB_CONNECT_ARGS = normalize_async_db_url(RAW_DATABASE_URL)
DB_ECHO = config("DB_ECHO", default=False, cast=bool)

_IS_SERVERLESS = os.getenv("VERCEL") == "1"

engine = create_async_engine(
    DATABASE_URL,
    connect_args=DB_CONNECT_ARGS,
    echo=DB_ECHO,
    future=True,
    pool_pre_ping=True,
    pool_size=2 if _IS_SERVERLESS else 5,
    max_overflow=3 if _IS_SERVERLESS else 10,
    pool_timeout=20,
    pool_recycle=300,
)

async_session = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    class_=AsyncSession,
)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
