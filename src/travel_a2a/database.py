"""Database backend switch: local SQLite files, or one hosted Postgres database such as Supabase.

``DB_BACKEND`` picks the backend. There is no fallback: a wrong or incomplete setting stops startup.
"""

import os
from functools import lru_cache
from typing import Any

from psycopg import Connection
from sqlalchemy import URL, Engine, create_engine, event, make_url

SQLITE: str = "sqlite"
POSTGRES: str = "postgres"
# Supabase installs extensions such as pgvector in this schema.
EXTENSIONS_SCHEMA: str = "extensions"
TRANSACTION_POOLER_PORT: int = 6543
LOCAL_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1"})


def using_postgres() -> bool:
    """Tell which backend ``DB_BACKEND`` selects. SQLite is used when it is not set.

    :return: True for Postgres, False for SQLite.
    :raises ValueError: If ``DB_BACKEND`` is neither ``sqlite`` nor ``postgres``.
    """
    backend = os.getenv("DB_BACKEND", "").strip().lower() or SQLITE
    if backend not in {SQLITE, POSTGRES}:
        raise ValueError(
            f"DB_BACKEND must be '{SQLITE}' or '{POSTGRES}', not '{backend}'."
        )
    return backend == POSTGRES


def postgres_url() -> URL:
    """Read ``DATABASE_URL``, and require an encrypted connection unless the server is local.

    :return: Connection URL with the plain ``postgresql`` scheme.
    :raises ValueError: If ``DATABASE_URL`` is missing or uses Supabase's transaction pooler.
    """
    value = os.getenv("DATABASE_URL", "").strip()
    if not value:
        raise ValueError("Set DATABASE_URL when DB_BACKEND is 'postgres'.")
    url = make_url(value).set(drivername="postgresql")
    if url.port == TRANSACTION_POOLER_PORT:
        raise ValueError(
            "DATABASE_URL uses the transaction pooler (port 6543), which drops the session "
            "settings the agents need. Use the session pooler URL (port 5432)."
        )
    if "sslmode" not in url.query and url.host not in LOCAL_HOSTS:
        url = url.update_query_dict({"sslmode": "require"})
    return url


def connect_args() -> dict[str, Any]:
    """Return the settings as psycopg arguments, so passwords need no URL escaping.

    :return: Keyword arguments for ``psycopg.connect``.
    """
    url = postgres_url()
    return {
        **url.translate_connect_args(username="user", database="dbname"),
        **url.query,
        "connect_timeout": 10,
    }


def use_schema(connection: Connection[Any], schema: str) -> None:
    """Create an agent's schema if needed and make it the default for one connection.

    ``public`` is left out on purpose: Supabase exposes it through its web API.

    :param connection: Newly opened psycopg connection.
    :param schema: Schema name set in code, never user input.
    :return: None.
    """
    autocommit = connection.autocommit
    # Outside a transaction, so a later rollback cannot undo the setting.
    connection.autocommit = True
    connection.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    connection.execute(f"SET search_path TO {schema}, {EXTENSIONS_SCHEMA}")
    connection.autocommit = autocommit


@lru_cache
def postgres_engine(schema: str) -> Engine:
    """Return the shared Postgres engine for one agent's schema.

    The engine is reused because hosted databases allow few connections.

    :param schema: Schema that holds the agent's tables.
    :return: SQLAlchemy engine whose connections use that schema.
    """
    engine = create_engine(
        postgres_url().set(drivername="postgresql+psycopg"),
        pool_size=2,
        max_overflow=1,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 10},
    )

    # Runs before SQLAlchemy reads the default schema on the first connection.
    @event.listens_for(engine, "connect", insert=True)
    def _use_schema(dbapi_connection: Any, _connection_record: object) -> None:
        use_schema(dbapi_connection, schema)

    return engine
