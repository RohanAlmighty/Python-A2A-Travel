"""Route a traveler question to one specialist skill with a Gemini Decision 2 choice question."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

from google import genai

from travel_a2a.config import load_model_config
from travel_a2a.host.discovery import SkillRoute

ROUTE_QUESTION_KEY: str = "route"
OTHER_CHOICE: str = "other"
# A skill needs a majority of the probability. Out-of-scope questions are handled by the `other` option.
ROUTE_CONFIDENCE_THRESHOLD: float = 0.5
ROUTE_INSTRUCTIONS: str = (
    "Which skill should handle this traveler message? Choose other if no skill fits."
)
OTHER_DESCRIPTION: str = (
    "Anything outside the skills listed, such as small talk or unrelated topics."
)


# Added only when there is an earlier exchange, so first messages are routed on their own.
FOLLOW_UP_INSTRUCTIONS: str = (
    " Judge the new message. Use the earlier exchange only to understand a short follow-up, "
    "and ignore it if the new message changes the subject."
)


@dataclass(frozen=True)
class Exchange:
    """Last message a specialist answered in a conversation.

    :ivar message: What the traveler wrote.
    :ivar skill_id: Skill that handled it.
    :ivar reply: What the specialist answered.
    """

    message: str
    skill_id: str
    reply: str


@dataclass(frozen=True)
class RouteDecision:
    """Result of the routing question.

    :ivar choice: Top option, either a skill ID or ``other``.
    :ivar confidence: Calibrated probability of the top option, from 0 to 1.
    :ivar probabilities: Probability of every option. Sums to 1.
    """

    choice: str
    confidence: float
    probabilities: dict[str, float]

    def target(self, threshold: float = ROUTE_CONFIDENCE_THRESHOLD) -> str | None:
        """Return the skill to call, or ``None`` when no specialist should be called.

        :param threshold: Minimum confidence needed to act on the top option.
        :return: Skill ID, or ``None`` when the choice is ``other`` or confidence is too low.
        """
        if self.choice == OTHER_CHOICE or self.confidence < threshold:
            return None
        return self.choice


def create_decision_client() -> genai.Client:
    """Create the Gemini client for the Decisions API (``v1beta``).

    :return: Client configured with ``GEMINI_API_KEY``.
    :raises ValueError: If ``GEMINI_API_KEY`` is not set.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Set GEMINI_API_KEY in .env or your shell environment.")
    return genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})


def build_criteria(routes: Mapping[str, SkillRoute]) -> dict[str, str]:
    """Describe each skill, plus an ``other`` option, as choice criteria.

    :param routes: Discovered skills keyed by skill ID.
    :return: Mapping of option key to description, as the Decisions API expects.
    :raises ValueError: If no skills were discovered, or a skill is named ``other``.
    """
    if not routes:
        raise ValueError("No specialist skills were discovered.")
    if OTHER_CHOICE in routes:
        raise ValueError(f"Skill ID {OTHER_CHOICE!r} is reserved for routing.")
    criteria = {
        skill_id: f"{route.name}. {route.description}"
        for skill_id, route in routes.items()
    }
    criteria[OTHER_CHOICE] = OTHER_DESCRIPTION
    return criteria


def build_input(message: str, previous: Exchange | None) -> str:
    """Build the text the routing model reads.

    :param message: New traveler message.
    :param previous: Last exchange in the conversation, or ``None`` for a first message.
    :return: The message alone, or the earlier exchange followed by the message.
    """
    if previous is None:
        return message
    return (
        f"Earlier traveler message: {previous.message}\n"
        f"Skill used: {previous.skill_id}\n"
        f"Agent reply: {previous.reply}\n\n"
        f"New traveler message: {message}"
    )


def decide_route(
    client: genai.Client,
    message: str,
    routes: Mapping[str, SkillRoute],
    previous: Exchange | None = None,
) -> RouteDecision:
    """Ask the routing model which skill fits the message. Blocking; run it in a worker thread.

    :param client: Gemini client from ``create_decision_client``.
    :param message: Traveler question. Must not be empty.
    :param routes: Discovered skills keyed by skill ID.
    :param previous: Last exchange in the conversation, used to understand a short follow-up.
    :return: The top option with its confidence and per-option probabilities.
    """
    model = load_model_config("routing")["model"]
    instructions = ROUTE_INSTRUCTIONS
    if previous is not None:
        instructions += FOLLOW_UP_INSTRUCTIONS
    result = client.decisions.create(
        model=model,
        input=build_input(message, previous),
        questions={
            ROUTE_QUESTION_KEY: {
                "type": "choice",
                "instructions": instructions,
                "criteria": build_criteria(routes),
            }
        },
    )
    answer = result.answers[ROUTE_QUESTION_KEY]
    return RouteDecision(
        choice=answer.choice,
        confidence=answer.confidence,
        probabilities=dict(answer.probabilities),
    )
