"""Agent Card that describes the Host Agent for A2A discovery."""

from a2a.types.a2a_pb2 import AgentCapabilities, AgentCard, AgentInterface, AgentSkill

AGENT_NAME: str = "Host Agent"
PROTOCOL_BINDING: str = "HTTP+JSON"
PROTOCOL_VERSION: str = "1.0"


def build_agent_card(url: str) -> AgentCard:
    """Build the Agent Card served at ``/.well-known/agent-card.json``.

    :param url: Base URL where the agent's A2A endpoints are reachable.
    :return: Agent Card listing the REST interface, capabilities, and skills.
    """
    return AgentCard(
        name=AGENT_NAME,
        description="Routes travel questions to the bookings and support specialists and returns their replies.",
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
                id="travel_assistance",
                name="Travel assistance",
                description="Answer travel questions by routing them to the right specialist agent.",
                tags=["travel", "routing", "bookings", "support"],
                examples=[
                    "What bookings do I have?",
                    "My checked bag did not arrive at the airport",
                ],
            ),
        ],
    )
