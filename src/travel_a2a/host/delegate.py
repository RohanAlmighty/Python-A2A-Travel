"""Send a traveler message to a specialist agent over A2A and read back its reply."""

from dataclasses import dataclass

import httpx
from a2a.client import ClientConfig, ClientFactory
from a2a.helpers import get_text_parts, new_text_message
from a2a.types.a2a_pb2 import (
    AgentCard,
    Role,
    SendMessageRequest,
    Task,
    TaskState,
)
from google.protobuf.struct_pb2 import Struct

TRAVELER_METADATA_KEY: str = "traveler_email"
PROTOCOL_BINDING: str = "HTTP+JSON"
REQUEST_TIMEOUT_SECONDS: float = 120.0


@dataclass(frozen=True)
class AgentReply:
    """Outcome of one message sent to a specialist.

    :ivar text: Text of the agent's reply, or of its prompt when it is waiting for input.
    :ivar state: A2A task state name, for example ``TASK_STATE_COMPLETED``.
    :ivar task_id: ID of the specialist's task, needed to answer a paused task.
    """

    text: str
    state: str
    task_id: str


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
) -> AgentReply:
    """Send one user message to a specialist and wait for its final task state.

    :param card: Agent Card of the specialist to call.
    :param message: Traveler question, forwarded unchanged.
    :param traveler_email: Traveler the specialist serves. Sent as request metadata.
    :param context_id: Conversation ID, shared with the specialist so it keeps its history.
    :param task_id: Paused task this message answers, or ``None`` to start a new task.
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
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as http_client:
        config = ClientConfig(
            streaming=False,
            httpx_client=http_client,
            supported_protocol_bindings=[PROTOCOL_BINDING],
        )
        client = ClientFactory(config).create(card)
        state = TaskState.TASK_STATE_UNSPECIFIED
        text = ""
        reply_task_id = task_id or ""
        async for response in client.send_message(request):
            if response.HasField("task"):
                state = response.task.status.state
                reply_task_id = response.task.id
                text = _task_text(response.task) or text
            elif response.HasField("message"):
                text = "\n".join(get_text_parts(response.message.parts))
    return AgentReply(text=text, state=TaskState.Name(state), task_id=reply_task_id)
