"""LangGraph agent for the Support Agent (past-case search, bookings lookup, and validated credits and refunds)."""

from datetime import date
from pathlib import Path

from langchain_core.messages import AIMessage, SystemMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from sqlalchemy import Engine

from travel_a2a.config import create_chat_model
from travel_a2a.prompts import load_prompt
from travel_a2a.support.db import get_engine
from travel_a2a.support.tools import HopCallback, make_tools

SYSTEM_PROMPT_PATH: Path = Path(__file__).with_name("prompts") / "system.md"
CHECKPOINTS_FILENAME: str = "checkpoints-support.db"


def build_graph(
    traveler_email: str,
    checkpointer: BaseCheckpointSaver | None = None,
    support_engine: Engine | None = None,
    bookings_url: str | None = None,
    on_hop: HopCallback | None = None,
):
    """Build and compile the Support agent graph (model -> tools -> model loop).

    :param traveler_email: Email address of the traveler the agent is serving.
    :param checkpointer: Optional checkpoint saver for multi-turn state.
    :param support_engine: Optional engine for ``support.db``. Defaults to the support database.
    :param bookings_url: Optional URL of the Travel & Bookings A2A server.
    :param on_hop: Optional callback notified around A2A calls to the Bookings Agent.
    :return: Compiled LangGraph runnable. Invoke with ``{"messages": [...]}``.
    """
    tools = make_tools(
        support_engine or get_engine(),
        traveler_email,
        bookings_url=bookings_url,
        on_hop=on_hop,
    )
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
