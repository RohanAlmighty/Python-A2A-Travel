"""LangGraph agent for the Travel & Bookings Agent (search, list, and book with confirmation)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from langchain_core.messages import AIMessage, SystemMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from sqlalchemy import Engine

from travel_a2a.bookings.db import get_engine
from travel_a2a.bookings.tools import make_tools
from travel_a2a.config import create_chat_model
from travel_a2a.prompts import load_prompt

SYSTEM_PROMPT_PATH: Path = Path(__file__).with_name("prompts") / "system.md"
CHECKPOINTS_FILENAME: str = "checkpoints-bookings.db"


@contextmanager
def open_checkpointer(path: Path) -> Iterator[SqliteSaver]:
    """Open the checkpoint database in rollback-journal mode.

    LangGraph's ``SqliteSaver`` switches to WAL mode when it sets up, and WAL needs a
    memory-mapped shared-memory file. On synced folders such as OneDrive this fails with
    ``disk I/O error``. The bookings database already uses rollback-journal mode, so the
    checkpoints use it too.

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


def build_graph(
    traveler_email: str,
    checkpointer: BaseCheckpointSaver,
    engine: Engine | None = None,
):
    """Build and compile the bookings agent graph (model -> tools -> model loop, with checkpoints).

    :param traveler_email: Email address of the traveler the agent is serving.
    :param checkpointer: Checkpoint saver required for ``interrupt()`` to pause and resume.
    :param engine: Optional SQLAlchemy engine. Defaults to the bookings database.
    :return: Compiled LangGraph runnable. Invoke with ``{"messages": [...]}`` and a ``thread_id`` config.
    """
    db_engine = engine or get_engine()
    tools = make_tools(db_engine, traveler_email)
    model = create_chat_model().bind_tools(tools)
    system = SystemMessage(
        content=load_prompt(
            SYSTEM_PROMPT_PATH,
            today=date.today().isoformat(),
            traveler_email=traveler_email,
        )
    )

    def call_model(state: MessagesState) -> dict[str, list[AIMessage]]:
        """Ask the model for the next step, given the system prompt and the conversation so far.

        :param state: Current graph state containing the message history.
        :return: Partial state update with the model's reply appended.
        """
        response = model.invoke([system, *state["messages"]])
        return {"messages": [response]}

    builder = StateGraph(MessagesState)
    builder.add_node("agent", call_model)
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges(
        "agent", tools_condition, {"tools": "tools", END: END}
    )
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)
