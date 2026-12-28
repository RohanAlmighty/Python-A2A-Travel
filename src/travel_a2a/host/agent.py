"""Route traveler messages to specialist agents and carry paused tasks across turns."""

import asyncio
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field

from a2a.client.errors import A2AError
from google import genai

from travel_a2a.host.delegate import StepCallback, send_to_agent
from travel_a2a.host.discovery import SkillRoute
from travel_a2a.host.routing import Exchange, decide_route

COMPLETED_STATE: str = "TASK_STATE_COMPLETED"
INPUT_REQUIRED_STATE: str = "TASK_STATE_INPUT_REQUIRED"


async def ignore_step(_step: dict[str, str]) -> None:
    """Discard a progress step. Used by callers that only need the final answer.

    :param _step: Progress step (unused).
    :return: None.
    """


@dataclass(frozen=True)
class HostAnswer:
    """Result of handling one traveler message.

    :ivar text: Reply shown to the traveler. Specialist replies pass through unchanged.
    :ivar skill_id: Skill that handled the message, or ``None`` when no specialist was called.
    :ivar agent_name: Name of the specialist agent that answered, or ``None``.
    :ivar state: A2A task state name to report for this message.
    """

    text: str
    skill_id: str | None
    agent_name: str | None
    state: str


@dataclass
class PendingTask:
    """Specialist task that is waiting for the traveler's reply.

    :ivar route: Skill and agent that asked for input.
    :ivar task_id: Paused task to answer, or ``None`` to continue through the conversation ID only.
    """

    route: SkillRoute
    task_id: str | None


@dataclass
class Conversation:
    """In-memory state of one Host conversation.

    :ivar traveler_email: Traveler who started the conversation. No one else can continue it.
    :ivar pending: Specialist task waiting for a reply, if any.
    :ivar previous: Last exchange with a specialist, used to route short follow-ups.
    :ivar specialist_context_id: Conversation ID sent to the specialists so they keep their history.
    """

    traveler_email: str
    pending: PendingTask | None = None
    previous: Exchange | None = None
    specialist_context_id: str = field(default_factory=lambda: str(uuid.uuid4()))


def out_of_scope_text(routes: Mapping[str, SkillRoute]) -> str:
    """Build the reply for questions no specialist should handle.

    :param routes: Discovered skills keyed by skill ID.
    :return: Message listing what the Host can help with.
    """
    names = ", ".join(route.name for route in routes.values())
    return f"I can help with: {names}. Please ask about one of these."


class HostAgent:
    """Route each message to a specialist, or forward it to the specialist waiting for a reply."""

    def __init__(
        self, routes: Mapping[str, SkillRoute], decision_client: genai.Client
    ) -> None:
        """Store the discovered skills and the routing client.

        :param routes: Discovered skills keyed by skill ID.
        :param decision_client: Gemini client from ``create_decision_client``.
        :return: None.
        """
        self._routes = routes
        self._decision_client = decision_client
        self._conversations: dict[str, Conversation] = {}

    def clear_conversations(self) -> None:
        """Drop all in-memory conversation state, for example after resetting the databases.

        :return: None.
        """
        self._conversations.clear()

    def forget(self, context_id: str) -> None:
        """Drop the paused task and last exchange in one conversation, for example after a cancel.

        The specialists get a new conversation ID, so a later message cannot confirm the old task.

        :param context_id: Conversation ID.
        :return: None.
        """
        conversation = self._conversations.get(context_id)
        if conversation is not None:
            conversation.pending = None
            conversation.previous = None
            conversation.specialist_context_id = str(uuid.uuid4())

    async def answer(
        self,
        message: str,
        traveler_email: str,
        context_id: str,
        on_step: StepCallback = ignore_step,
    ) -> HostAnswer:
        """Handle one traveler message.

        :param message: Traveler message. Must not be empty.
        :param traveler_email: Traveler the message is from, forwarded to the specialist.
        :param context_id: Conversation ID. Reuse it to answer a paused task.
        :param on_step: Called as the message is routed, sent, and answered.
        :return: The reply, the route taken, and the task state.
        :raises ValueError: If the message is empty or the conversation belongs to another traveler.
        :raises a2a.client.errors.A2AError: If the specialist cannot be reached or returns an error.
        """
        if not message.strip():
            raise ValueError("The message must not be empty.")
        conversation = self._conversations.setdefault(
            context_id, Conversation(traveler_email)
        )
        if conversation.traveler_email != traveler_email:
            raise ValueError("This conversation belongs to another traveler.")

        pending = conversation.pending
        if pending is not None:
            route = pending.route
        else:
            await on_step({"step": "routing"})
            decision = await asyncio.to_thread(
                decide_route,
                self._decision_client,
                message,
                self._routes,
                conversation.previous,
            )
            skill_id = decision.target()
            if skill_id is None:
                return HostAnswer(
                    text=out_of_scope_text(self._routes),
                    skill_id=None,
                    agent_name=None,
                    state=COMPLETED_STATE,
                )
            route = self._routes[skill_id]

        target = {"agent": route.card.name, "skill": route.skill_id}
        await on_step({"step": "sent", **target})
        try:
            reply = await send_to_agent(
                route.card,
                message,
                traveler_email,
                conversation.specialist_context_id,
                task_id=pending.task_id if pending else None,
                on_step=on_step,
            )
        except A2AError:
            if pending is not None:
                # The failed call may have ended the specialist's task. Keep waiting for the
                # reply, but let a retry start a new task in the same conversation.
                pending.task_id = None
            raise

        await on_step({"step": "received", **target})
        conversation.pending = (
            PendingTask(route, reply.task_id)
            if reply.state == INPUT_REQUIRED_STATE
            else None
        )
        if reply.state in {COMPLETED_STATE, INPUT_REQUIRED_STATE}:
            conversation.previous = Exchange(message, route.skill_id, reply.text)
        return HostAnswer(
            text=reply.text,
            skill_id=route.skill_id,
            agent_name=route.card.name,
            state=reply.state,
        )
