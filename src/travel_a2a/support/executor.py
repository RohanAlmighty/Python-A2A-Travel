"""A2A executor that runs the Support LangGraph agent and publishes the task result."""

import asyncio

from a2a.helpers import new_task_from_user_message, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events.event_queue_v2 import EventQueue
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.types.a2a_pb2 import Message, TaskState
from langchain_core.messages import HumanMessage

from travel_a2a.support.graph import build_graph

TRAVELER_METADATA_KEY: str = "traveler_email"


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
    """Run the Support graph for each A2A message and publish the completed reply."""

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
        text = await asyncio.to_thread(
            self._run_graph,
            traveler_email,
            context.get_user_input(),
        )
        await updater.update_status(
            TaskState.TASK_STATE_COMPLETED, message=_reply(text, context)
        )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Mark the task as canceled.

        :param context: Request context that identifies the task to cancel.
        :param event_queue: Queue that receives the cancellation event.
        :return: None.
        """
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.update_status(TaskState.TASK_STATE_CANCELED)

    def _run_graph(self, traveler_email: str, user_text: str) -> str:
        """Run the Support graph for one message. Blocking, so it runs in a worker thread.

        :param traveler_email: Traveler the agent serves for this request.
        :param user_text: Text of the incoming message.
        :return: Final reply text from the agent.
        """
        graph = build_graph(traveler_email)
        result = graph.invoke({"messages": [HumanMessage(content=user_text)]})
        return result["messages"][-1].text
