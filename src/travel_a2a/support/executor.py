"""A2A executor that runs the Support LangGraph agent and publishes the task result."""

import asyncio

from a2a.helpers import new_task_from_user_message, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events.event_queue_v2 import EventQueue
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.types.a2a_pb2 import Message, TaskState
from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command

from travel_a2a.config import TRAVELER_METADATA_KEY
from travel_a2a.support.agent_card import AGENT_NAME
from travel_a2a.support.graph import build_graph
from travel_a2a.support.tools import HopCallback


def _has_unfinished_step(messages: list[BaseMessage]) -> bool:
    """Tell whether the last saved message is a tool result the agent has not answered yet.

    :param messages: Message history from the saved graph state.
    :return: True when the last message is a ``ToolMessage``.
    """
    return bool(messages) and isinstance(messages[-1], ToolMessage)


def _reply(text: str, context: RequestContext) -> Message:
    """Build an agent message tied to the current task and context.

    :param text: Text to send back to the client.
    :param context: Request context that supplies the task and context IDs.
    :return: A2A agent ``Message``.
    """
    return new_text_message(
        text, context_id=context.context_id, task_id=context.task_id
    )


class SupportExecutor(AgentExecutor):
    """Run the Support graph for each A2A message and publish the completed reply.

    The A2A ``context_id`` is used as the LangGraph ``thread_id``, so follow-ups keep their history.
    """

    def __init__(self, checkpointer: BaseCheckpointSaver) -> None:
        """Store the checkpointer that persists conversations.

        :param checkpointer: Checkpoint saver shared by all requests.
        :return: None.
        """
        self._checkpointer = checkpointer

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Handle one incoming message: run the Support graph and publish its outcome.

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
        loop = asyncio.get_running_loop()

        def publish_hop(step: str, target_agent: str, skill: str) -> None:
            """Stream a specialist-to-specialist hop update from the worker thread.

            :param step: ``hop_sent`` or ``hop_received``.
            :param target_agent: Name of the specialist being called.
            :param skill: Skill requested on the target specialist.
            :return: None.
            """
            metadata = {
                "step": step,
                "from_agent": AGENT_NAME,
                "agent": target_agent,
                "skill": skill,
            }
            asyncio.run_coroutine_threadsafe(
                updater.update_status(TaskState.TASK_STATE_WORKING, metadata=metadata),
                loop,
            ).result()

        text, state = await asyncio.to_thread(
            self._run_graph,
            traveler_email,
            context.context_id,
            context.get_user_input(),
            publish_hop,
        )
        await updater.update_status(state, message=_reply(text, context))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Mark the task as canceled.

        :param context: Request context that identifies the task to cancel.
        :param event_queue: Queue that receives the cancellation event.
        :return: None.
        """
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.update_status(TaskState.TASK_STATE_CANCELED)

    def _run_graph(
        self,
        traveler_email: str,
        thread_id: str,
        user_text: str,
        on_hop: HopCallback | None = None,
    ) -> tuple[str, TaskState]:
        """Run the Support graph for one message. Blocking, so it runs in a worker thread.

        :param traveler_email: Traveler the agent serves for this request.
        :param thread_id: Conversation thread, taken from the A2A context ID.
        :param user_text: Text of the incoming message.
        :param on_hop: Optional callback notified around A2A calls to the Bookings Agent.
        :return: Reply text and the A2A state to publish. The state is
            ``TASK_STATE_INPUT_REQUIRED`` when a confirmation is pending, otherwise ``TASK_STATE_COMPLETED``.
        """
        graph = build_graph(
            traveler_email, checkpointer=self._checkpointer, on_hop=on_hop
        )
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = graph.get_state(config)
        if snapshot.interrupts:
            graph.invoke(Command(resume=user_text), config)
        elif snapshot.next or _has_unfinished_step(snapshot.values.get("messages", [])):
            # An earlier message failed partway. Finish it first, so no tool call is left unanswered.
            graph.invoke(None, config)
        else:
            graph.invoke({"messages": [HumanMessage(content=user_text)]}, config)

        state = graph.get_state(config)
        if state.interrupts:
            prompt = state.interrupts[0].value["message"]
            return prompt, TaskState.TASK_STATE_INPUT_REQUIRED
        return state.values["messages"][-1].text, TaskState.TASK_STATE_COMPLETED
