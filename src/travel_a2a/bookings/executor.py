"""A2A executor that runs the bookings LangGraph agent and maps its pauses to A2A task states."""

import asyncio
import json

from a2a.helpers import (
    new_data_part,
    new_message,
    new_task_from_user_message,
    new_text_part,
)
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events.event_queue_v2 import EventQueue
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.types.a2a_pb2 import Message, TaskState
from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command

from travel_a2a.bookings.graph import build_graph
from travel_a2a.config import TRAVELER_METADATA_KEY


def _has_unfinished_step(messages: list[BaseMessage]) -> bool:
    """Tell whether the last saved message is a tool result the agent has not answered yet.

    A checkpoint saved after a tool ran but before the agent replied ends with a ``ToolMessage``.
    Continuing the graph finishes that reply, so the user's next message is not treated as new input.

    :param messages: Message history from the saved graph state.
    :return: True when the last message is a ``ToolMessage``.
    """
    return bool(messages) and isinstance(messages[-1], ToolMessage)


def _listed_bookings(messages: list[BaseMessage]) -> list[dict[str, object]] | None:
    """Return the rows from the latest ``list_my_bookings`` call made for the last user message.

    :param messages: Message history from the saved graph state.
    :return: Booking rows, or None if the agent did not list bookings for this message.
    """
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return None
        if (
            isinstance(message, ToolMessage)
            and message.name == "list_my_bookings"
            and message.status != "error"
        ):
            return json.loads(message.content)
    return None


def _reply(
    text: str,
    context: RequestContext,
    bookings: list[dict[str, object]] | None = None,
) -> Message:
    """Build an agent message tied to the current task and context.

    :param text: Text to send back to the client.
    :param context: Request context that supplies the task and context IDs.
    :param bookings: Booking rows to attach as data, so other agents need not parse the text.
    :return: A2A agent ``Message``.
    """
    parts = [new_text_part(text)]
    if bookings is not None:
        parts.append(new_data_part({"bookings": bookings}))
    return new_message(parts, context_id=context.context_id, task_id=context.task_id)


class BookingsExecutor(AgentExecutor):
    """Run the bookings graph for each A2A message and publish the resulting task state.

    The A2A ``context_id`` is used as the LangGraph ``thread_id``. A task paused for
    confirmation is resumed by the client's next message on the same task and context.
    """

    def __init__(self, checkpointer: BaseCheckpointSaver) -> None:
        """Store the checkpointer that persists paused and finished conversations.

        :param checkpointer: Checkpoint saver shared by all requests.
        :return: None.
        """
        self._checkpointer = checkpointer

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Handle one incoming message: start or resume the graph and publish its outcome.

        :param context: Request context with the user message, IDs, and request metadata.
        :param event_queue: Queue that receives the task and status events.
        :return: None.
        """
        if context.current_task is None:
            await event_queue.enqueue_event(new_task_from_user_message(context.message))
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)

        traveler_email = context.metadata.get(TRAVELER_METADATA_KEY)
        if not traveler_email:
            await updater.update_status(
                TaskState.TASK_STATE_FAILED,
                message=_reply(
                    f"Request metadata must include {TRAVELER_METADATA_KEY}.", context
                ),
            )
            return

        await updater.update_status(TaskState.TASK_STATE_WORKING)
        text, state, bookings = await asyncio.to_thread(
            self._run_graph,
            traveler_email,
            context.context_id,
            context.get_user_input(),
        )
        await updater.update_status(state, message=_reply(text, context, bookings))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Mark the task as canceled. A paused booking keeps its checkpoint and is not booked.

        :param context: Request context that identifies the task to cancel.
        :param event_queue: Queue that receives the cancellation event.
        :return: None.
        """
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.update_status(TaskState.TASK_STATE_CANCELED)

    def _run_graph(
        self, traveler_email: str, thread_id: str, user_text: str
    ) -> tuple[str, TaskState, list[dict[str, object]] | None]:
        """Advance the graph for one message. Blocking, so it runs in a worker thread.

        :param traveler_email: Traveler the agent serves for this request.
        :param thread_id: Conversation thread, taken from the A2A context ID.
        :param user_text: Text of the incoming message.
        :return: Reply text, the A2A state to publish, and any booking rows the agent listed. The state
            is ``TASK_STATE_INPUT_REQUIRED`` when a confirmation is pending, otherwise ``TASK_STATE_COMPLETED``.
        """
        graph = build_graph(traveler_email, checkpointer=self._checkpointer)
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = graph.get_state(config)
        if snapshot.interrupts:
            graph.invoke(Command(resume=user_text), config)
        elif snapshot.next or _has_unfinished_step(snapshot.values.get("messages", [])):
            # A step was left unfinished, for example after a failed checkpoint save. Finish it
            # instead of treating the answer as a new question.
            graph.invoke(None, config)
        else:
            graph.invoke({"messages": [HumanMessage(content=user_text)]}, config)

        state = graph.get_state(config)
        if state.interrupts:
            prompt = state.interrupts[0].value["message"]
            return prompt, TaskState.TASK_STATE_INPUT_REQUIRED, None
        messages = state.values["messages"]
        return (
            messages[-1].text,
            TaskState.TASK_STATE_COMPLETED,
            _listed_bookings(messages),
        )
