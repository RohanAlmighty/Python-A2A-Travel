"""Shared LangGraph checkpoint helper for the travel agents."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from travel_a2a.config import db_path
from travel_a2a.database import connect_args, use_schema, using_postgres


@contextmanager
def open_checkpointer(agent: str) -> Iterator[BaseCheckpointSaver]:
    """Open one agent's checkpoint store in the configured database.

    :param agent: Agent name, ``bookings`` or ``support``. Used as the Postgres schema and in the
        SQLite filename ``checkpoints-<agent>.db``.
    :return: Context manager that yields a ready checkpoint saver and closes it on exit.
    """
    opener = _open_postgres if using_postgres() else _open_sqlite
    with opener(agent) as saver:
        yield saver


@contextmanager
def _open_postgres(agent: str) -> Iterator[PostgresSaver]:
    """Open checkpoints in the agent's Postgres schema.

    :param agent: Schema name.
    :return: Context manager that yields a ready ``PostgresSaver``.
    """
    with ConnectionPool(
        min_size=1,
        max_size=2,
        kwargs={**connect_args(), "autocommit": True, "row_factory": dict_row},
        configure=lambda connection: use_schema(connection, agent),
        # Replace connections the hosted server closed while idle.
        check=ConnectionPool.check_connection,
        open=False,
    ) as pool:
        # Fail at startup when the database cannot be reached.
        pool.wait(timeout=30)
        saver = PostgresSaver(pool)
        saver.setup()
        yield saver


@contextmanager
def _open_sqlite(agent: str) -> Iterator[SqliteSaver]:
    """Open a SQLite checkpoint file in rollback-journal mode.

    LangGraph's ``SqliteSaver`` switches to WAL mode when it sets up, and WAL needs a
    memory-mapped shared-memory file. On synced folders such as OneDrive this fails with
    ``disk I/O error``. The agents' databases use rollback-journal mode, so the checkpoints use it too.

    :param agent: Agent name used in the filename.
    :return: Context manager that yields a ready ``SqliteSaver``.
    """
    conn = sqlite3.connect(
        str(db_path(f"checkpoints-{agent}.db")), check_same_thread=False
    )
    try:
        saver = SqliteSaver(conn)
        saver.setup()
        conn.execute("PRAGMA journal_mode=DELETE")
        yield saver
    finally:
        conn.close()
