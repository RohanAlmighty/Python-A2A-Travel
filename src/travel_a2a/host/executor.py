"""A2A executor that runs the Host Agent and publishes the task result."""

import logging

from a2a.client.errors import A2AError
from a2a.helpers import new_task_from_user_message, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events.event_queue_v2 import EventQueue
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.types.a2a_pb2 import Message, TaskState
from google.genai.errors import APIError

from travel_a2a.config import TRAVELER_METADATA_KEY
from travel_a2a.host.agent import HostAgent

logger = logging.getLogger(__name__)


def _reply(text: str, context: RequestContext) -> Message:
    """Build an agent message tied to the current task and context.

    :param text: Text to send back to the client.
    :param context: Request context that supplies the task and context IDs.
    :return: A2A agent ``Message``.
    """
    return new_text_message(
        text, context_id=context.context_id, task_id=context.task_id
    )


class HostExecutor(AgentExecutor):
    """Pass each A2A message to the Host Agent and publish the resulting task state."""

    def __init__(self, host: HostAgent) -> None:
        """Store the Host Agent shared by all requests.

        :param host: Host Agent that holds the conversation state.
        :return: None.
        """
        self._host = host

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Handle one incoming message and publish its outcome.

        :param context: Request context with the user message, IDs, and request metadata.
        :param event_queue: Queue that receives the task and status events.
        :return: None.
        """
        if context.current_task is None:
            await event_queue.enqueue_event(new_task_from_user_message(context.message))
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)

        user = context.call_context.user if context.call_context is not None else None
        if user is not None and user.is_authenticated:
            traveler_email = user.user_name
        else:
            traveler_email = context.metadata.get(TRAVELER_METADATA_KEY)
        if not traveler_email:
            await updater.update_status(
                TaskState.TASK_STATE_FAILED,
                message=_reply(
                    f"Request metadata must include {TRAVELER_METADATA_KEY}.", context
                ),
            )
            return

        async def publish_step(step: dict[str, str]) -> None:
            """Stream one progress step as metadata on a working status update.

            :param step: Progress step from the Host Agent.
            :return: None.
            """
            await updater.update_status(TaskState.TASK_STATE_WORKING, metadata=step)

        try:
            answer = await self._host.answer(
                context.get_user_input(),
                traveler_email,
                context.context_id,
                on_step=publish_step,
            )
            text, state = answer.text, TaskState.Value(answer.state)
        except ValueError as error:
            text, state = str(error), TaskState.TASK_STATE_FAILED
        except (A2AError, APIError):
            logger.exception("Host request failed")
            text = "The request could not be completed. Please try again."
            state = TaskState.TASK_STATE_FAILED
        await updater.update_status(state, message=_reply(text, context))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Mark the Host task as canceled. A paused specialist task is left unanswered.

        :param context: Request context that identifies the task to cancel.
        :param event_queue: Queue that receives the cancellation event.
        :return: None.
        """
        self._host.forget(context.context_id)
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.update_status(TaskState.TASK_STATE_CANCELED)
