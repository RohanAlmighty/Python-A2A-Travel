"""Answer one traveler question by routing it to a specialist agent."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass

from google import genai

from travel_a2a.host.delegate import send_to_agent
from travel_a2a.host.discovery import SkillRoute
from travel_a2a.host.routing import ROUTE_CONFIDENCE_THRESHOLD, decide_route


@dataclass(frozen=True)
class HostAnswer:
    """Result of routing one question.

    :ivar text: Reply shown to the traveler. Specialist replies pass through unchanged.
    :ivar skill_id: Skill the question was routed to, or ``None`` when no specialist was called.
    :ivar agent_name: Name of the specialist agent that answered, or ``None``.
    :ivar confidence: Routing confidence for the top option, from 0 to 1.
    :ivar state: A2A task state of the specialist reply, or ``None`` when no specialist was called.
    """

    text: str
    skill_id: str | None
    agent_name: str | None
    confidence: float
    state: str | None


def out_of_scope_text(routes: Mapping[str, SkillRoute]) -> str:
    """Build the reply for questions no specialist should handle.

    :param routes: Discovered skills keyed by skill ID.
    :return: Message listing what the Host can help with.
    """
    names = ", ".join(route.name for route in routes.values())
    return f"I can help with: {names}. Please ask about one of these."


async def answer_question(
    message: str,
    traveler_email: str,
    routes: Mapping[str, SkillRoute],
    decision_client: genai.Client,
) -> HostAnswer:
    """Route a question with Decision 2 and return the specialist's reply unchanged.

    :param message: Traveler question. Must not be empty.
    :param traveler_email: Traveler the question is for, forwarded to the specialist.
    :param routes: Discovered skills keyed by skill ID.
    :param decision_client: Gemini client from ``create_decision_client``.
    :return: The reply and routing details.
    :raises ValueError: If the message is empty.
    :raises a2a.client.A2AError: If the chosen specialist cannot be reached.
    """
    if not message.strip():
        raise ValueError("The question must not be empty.")
    decision = await asyncio.to_thread(decide_route, decision_client, message, routes)
    skill_id = decision.target(ROUTE_CONFIDENCE_THRESHOLD)
    if skill_id is None:
        return HostAnswer(
            text=out_of_scope_text(routes),
            skill_id=None,
            agent_name=None,
            confidence=decision.confidence,
            state=None,
        )
    route = routes[skill_id]
    reply = await send_to_agent(route.card, message, traveler_email)
    return HostAnswer(
        text=reply.text,
        skill_id=skill_id,
        agent_name=route.card.name,
        confidence=decision.confidence,
        state=reply.state,
    )
