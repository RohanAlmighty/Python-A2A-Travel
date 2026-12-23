"""Agent Card that describes the Support Agent for A2A discovery."""

from a2a.types.a2a_pb2 import AgentCapabilities, AgentCard, AgentInterface, AgentSkill

AGENT_NAME: str = "Support Agent"
PROTOCOL_BINDING: str = "HTTP+JSON"
PROTOCOL_VERSION: str = "1.0"


def build_agent_card(url: str) -> AgentCard:
    """Build the Agent Card served at ``/.well-known/agent-card.json``.

    :param url: Base URL where the agent's A2A endpoints are reachable.
    :return: Agent Card listing the REST interface, capabilities, and skills.
    """
    return AgentCard(
        name=AGENT_NAME,
        description="Resolves travel support issues by searching past cases and recording validated credits or refunds.",
        version="0.1.0",
        supported_interfaces=[
            AgentInterface(
                url=url,
                protocol_binding=PROTOCOL_BINDING,
                protocol_version=PROTOCOL_VERSION,
            )
        ],
        capabilities=AgentCapabilities(streaming=True, push_notifications=False),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(
                id="search_past_cases",
                name="Search past support cases",
                description="Help with a travel problem, such as a delay, missed connection, airline schedule change, or lost bag, using similar resolved support cases.",
                tags=["support", "search", "cases"],
                examples=["My checked bag did not arrive at the airport"],
            ),
            AgentSkill(
                id="issue_credit",
                name="Issue travel credit",
                description="Record a validated travel credit based on a matched support case.",
                tags=["support", "credit", "compensation"],
                examples=["My flight was delayed six hours and I missed my connection"],
            ),
            AgentSkill(
                id="issue_refund",
                name="Issue refund",
                description="Handle any request for a refund or money back, even when the traveler gives no reason yet. Covers cancelled flights, duplicate charges, and non-refundable fares.",
                tags=["support", "refund", "cancellation"],
                examples=["My flight to Tokyo was cancelled, I want my money back"],
            ),
        ],
    )
