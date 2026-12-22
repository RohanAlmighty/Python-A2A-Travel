"""Discover specialist agents from their A2A Agent Cards and index the skills they offer."""

from collections.abc import Sequence
from dataclasses import dataclass

import httpx
from a2a.client import A2ACardResolver
from a2a.types.a2a_pb2 import AgentCard

DEFAULT_AGENT_URLS: tuple[str, ...] = (
    "http://127.0.0.1:9001",  # Travel & Bookings Agent
    "http://127.0.0.1:9002",  # Support Agent
)
DISCOVERY_TIMEOUT_SECONDS: float = 10.0


@dataclass(frozen=True)
class SkillRoute:
    """One skill advertised by a specialist agent, with the card needed to call it.

    :ivar skill_id: Skill ID from the Agent Card. Unique across all discovered agents.
    :ivar name: Human-readable skill name.
    :ivar description: Skill description, used as the routing criteria.
    :ivar card: Agent Card of the agent that offers the skill.
    """

    skill_id: str
    name: str
    description: str
    card: AgentCard


async def discover_routes(
    base_urls: Sequence[str] = DEFAULT_AGENT_URLS,
) -> dict[str, SkillRoute]:
    """Fetch each Agent Card and index every skill by its ID.

    :param base_urls: Base URLs of the specialist agents. Each serves ``/.well-known/agent-card.json``.
    :return: Mapping of skill ID to ``SkillRoute``.
    :raises ValueError: If two agents offer a skill with the same ID.
    :raises a2a.client.AgentCardResolutionError: If a card cannot be fetched or parsed.
    """
    routes: dict[str, SkillRoute] = {}
    async with httpx.AsyncClient(timeout=DISCOVERY_TIMEOUT_SECONDS) as http_client:
        for base_url in base_urls:
            card = await A2ACardResolver(http_client, base_url).get_agent_card()
            for skill in card.skills:
                if skill.id in routes:
                    raise ValueError(
                        f"Skill {skill.id!r} is offered by more than one agent."
                    )
                routes[skill.id] = SkillRoute(
                    skill_id=skill.id,
                    name=skill.name,
                    description=skill.description,
                    card=card,
                )
    return routes
