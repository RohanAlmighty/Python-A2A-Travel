"""Shared LangGraph checkpoint helper for the travel agents."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver


@contextmanager
def open_checkpointer(path: Path) -> Iterator[SqliteSaver]:
    """Open a checkpoint database in rollback-journal mode.

    LangGraph's ``SqliteSaver`` switches to WAL mode when it sets up, and WAL needs a
    memory-mapped shared-memory file. On synced folders such as OneDrive this fails with
    ``disk I/O error``. The agents' databases use rollback-journal mode, so the checkpoints use it too.

    :param path: SQLite file that stores LangGraph checkpoints.
    :return: Context manager that yields a ready ``SqliteSaver`` and closes the connection on exit.
    """
    conn = sqlite3.connect(str(path), check_same_thread=False)
    try:
        saver = SqliteSaver(conn)
        saver.setup()
        conn.execute("PRAGMA journal_mode=DELETE")
        yield saver
    finally:
        conn.close()
