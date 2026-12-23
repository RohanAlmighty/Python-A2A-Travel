"""Send a traveler message to a specialist agent over A2A and read back its reply."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
from a2a.client import ClientConfig, ClientFactory
from a2a.helpers import get_data_parts, get_text_parts, new_text_message
from a2a.types.a2a_pb2 import (
    AgentCard,
    Role,
    SendMessageRequest,
    Task,
    TaskState,
)
from google.protobuf.json_format import MessageToDict
from google.protobuf.struct_pb2 import Struct

from travel_a2a.config import TRAVELER_METADATA_KEY

PROTOCOL_BINDING: str = "HTTP+JSON"
REQUEST_TIMEOUT_SECONDS: float = 120.0

# Receives one progress step as metadata, such as ``{"step": "sent", "agent": ..., "skill": ...}``.
StepCallback = Callable[[dict[str, str]], Awaitable[None]]


@dataclass(frozen=True)
class AgentReply:
    """Outcome of one message sent to a specialist.

    :ivar text: Text of the agent's reply, or of its prompt when it is waiting for input.
    :ivar state: A2A task state name, for example ``TASK_STATE_COMPLETED``.
    :ivar task_id: ID of the specialist's task, needed to answer a paused task.
    :ivar data: Structured data parts attached to the reply, if any.
    """

    text: str
    state: str
    task_id: str
    data: list[Any] = field(default_factory=list)


def _task_text(task: Task) -> str:
    """Return the text of a task's status message.

    :param task: A2A task from a response.
    :return: Joined text parts, or an empty string when the status has no message.
    """
    if not task.status.HasField("message"):
        return ""
    return "\n".join(get_text_parts(task.status.message.parts))


async def send_to_agent(
    card: AgentCard,
    message: str,
    traveler_email: str,
    context_id: str,
    task_id: str | None = None,
    on_step: StepCallback | None = None,
) -> AgentReply:
    """Send one user message to a specialist and wait for its final task state.

    When ``on_step`` is provided and the specialist advertises streaming, status updates that
    carry a ``step`` metadata field (such as a specialist-to-specialist hop) are forwarded.

    :param card: Agent Card of the specialist to call.
    :param message: Traveler question, forwarded unchanged.
    :param traveler_email: Traveler the specialist serves. Sent as request metadata.
    :param context_id: Conversation ID, shared with the specialist so it keeps its history.
    :param task_id: Paused task this message answers, or ``None`` to start a new task.
    :param on_step: Optional callback for nested progress steps streamed by the specialist.
    :return: The agent's reply text, final task state, and task ID.
    :raises a2a.client.A2AError: If the agent cannot be reached or returns an error.
    """
    metadata = Struct()
    metadata.update({TRAVELER_METADATA_KEY: traveler_email})
    request = SendMessageRequest(
        message=new_text_message(
            message, context_id=context_id, task_id=task_id, role=Role.ROLE_USER
        ),
        metadata=metadata,
    )
    use_stream = bool(on_step and card.capabilities.streaming)
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as http_client:
        config = ClientConfig(
            streaming=use_stream,
            httpx_client=http_client,
            supported_protocol_bindings=[PROTOCOL_BINDING],
        )
        client = ClientFactory(config).create(card)
        state = TaskState.TASK_STATE_UNSPECIFIED
        text = ""
        data: list[Any] = []
        reply_task_id = task_id or ""
        async for response in client.send_message(request):
            if response.HasField("task"):
                state = response.task.status.state
                reply_task_id = response.task.id
                text = _task_text(response.task) or text
                data = get_data_parts(response.task.status.message.parts)
            elif response.HasField("status_update"):
                update = response.status_update
                state = update.status.state
                reply_task_id = update.task_id or reply_task_id
                if update.status.HasField("message"):
                    text = (
                        "\n".join(get_text_parts(update.status.message.parts)) or text
                    )
                    data = get_data_parts(update.status.message.parts)
                if on_step and update.HasField("metadata"):
                    step_meta = MessageToDict(update.metadata)
                    if "step" in step_meta:
                        await on_step(step_meta)
            elif response.HasField("message"):
                text = "\n".join(get_text_parts(response.message.parts))
    return AgentReply(
        text=text, state=TaskState.Name(state), task_id=reply_task_id, data=data
    )
