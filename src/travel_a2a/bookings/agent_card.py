"""Agent Card that describes the Travel & Bookings Agent for A2A discovery."""

from a2a.types.a2a_pb2 import AgentCapabilities, AgentCard, AgentInterface, AgentSkill

AGENT_NAME: str = "Travel & Bookings Agent"
PROTOCOL_BINDING: str = "HTTP+JSON"
PROTOCOL_VERSION: str = "1.0"


def build_agent_card(url: str) -> AgentCard:
    """Build the Agent Card served at ``/.well-known/agent-card.json``.

    :param url: Base URL where the agent's A2A endpoints are reachable.
    :return: Agent Card listing the REST interface, capabilities, and skills.
    """
    return AgentCard(
        name=AGENT_NAME,
        description="Searches flights, lists the traveler's bookings, and books flights after confirmation.",
        version="0.1.0",
        supported_interfaces=[
            AgentInterface(
                url=url,
                protocol_binding=PROTOCOL_BINDING,
                protocol_version=PROTOCOL_VERSION,
            )
        ],
        capabilities=AgentCapabilities(streaming=False, push_notifications=False),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(
                id="search_flights",
                name="Search flights",
                description="Find flights by origin, destination, and optional departure date.",
                tags=["flights", "search"],
                examples=["Find a flight from Delhi to Tokyo in January 2027"],
            ),
            AgentSkill(
                id="list_my_bookings",
                name="List my bookings",
                description="List the traveler's existing bookings.",
                tags=["bookings"],
                examples=["What bookings do I have?"],
            ),
            AgentSkill(
                id="book_flight",
                name="Book a flight",
                description="Book a flight after the traveler confirms with yes or no.",
                tags=["bookings", "confirmation"],
                examples=["Book AI-306 for me"],
            ),
        ],
    )
