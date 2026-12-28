"""Advance a saved LangGraph conversation by one message, recovering from an earlier failure."""

import json

from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot


def _has_unfinished_step(messages: list[BaseMessage]) -> bool:
    """Tell whether the last saved message is a tool result the agent has not answered yet.

    :param messages: Message history from the saved graph state.
    :return: True when the last message is a ``ToolMessage``.
    """
    return bool(messages) and isinstance(messages[-1], ToolMessage)


def _last_said(messages: list[BaseMessage]) -> str:
    """Return the traveler's last saved words.

    :param messages: Message history from the saved graph state.
    :return: A reply given to a confirmation (``traveler_reply``) if that came last, otherwise
        the last question. Empty if there is none.
    """
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return message.text
        if isinstance(message, ToolMessage):
            try:
                result = json.loads(message.text)
            except ValueError:
                continue
            if isinstance(result, dict) and "traveler_reply" in result:
                return result["traveler_reply"]
    return ""


def _is_retry(messages: list[BaseMessage], user_text: str) -> bool:
    """Tell whether a message sent after a failure only repeats what the traveler already said.

    A bare yes or no counts too: it repeats an answer the failed run had already received.

    :param messages: Message history saved before the failure.
    :param user_text: Text of the incoming message.
    :return: True when finishing the failed run also answers this message.
    """
    text = user_text.strip().lower()
    return (
        text in {"yes", "y", "no", "n"} or text == _last_said(messages).strip().lower()
    )


def advance(
    graph: CompiledStateGraph, config: RunnableConfig, user_text: str
) -> StateSnapshot:
    """Run the graph for one traveler message: a new question, or the answer to a confirmation.

    If an earlier message failed partway, that run is finished first, so no tool call is left
    unanswered. The new message is then handled too, unless it only repeats the failed one.

    :param graph: Compiled agent graph with a checkpointer.
    :param config: Graph config that holds the ``thread_id``.
    :param user_text: Text of the incoming message.
    :return: Graph state afterwards. It has ``interrupts`` when a confirmation is pending.
    """
    state = graph.get_state(config)
    messages = state.values.get("messages", [])
    if not state.interrupts and (state.next or _has_unfinished_step(messages)):
        graph.invoke(None, config)
        state = graph.get_state(config)
        # A retry must not go on to answer a confirmation the traveler has not seen yet.
        if _is_retry(messages, user_text):
            return state
    if state.interrupts:
        graph.invoke(Command(resume=user_text), config)
    else:
        graph.invoke({"messages": [HumanMessage(content=user_text)]}, config)
    return graph.get_state(config)
