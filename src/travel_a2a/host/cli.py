"""Command-line runner for the Host Agent: discover specialists, route one question, print the reply."""

import argparse
import asyncio

from a2a.client.errors import A2AError

from travel_a2a.host.agent import HostAnswer, answer_question
from travel_a2a.host.discovery import DEFAULT_AGENT_URLS, discover_routes
from travel_a2a.host.routing import create_decision_client

INPUT_REQUIRED_STATE: str = "TASK_STATE_INPUT_REQUIRED"


async def run(question: str, traveler: str) -> HostAnswer:
    """Discover the specialists, then route and answer one question.

    :param question: Traveler question.
    :param traveler: Traveler email forwarded to the specialist.
    :return: The routed answer.
    """
    routes = await discover_routes(DEFAULT_AGENT_URLS)
    return await answer_question(question, traveler, routes, create_decision_client())


def main() -> None:
    """Parse CLI arguments, route the question, and print the route and the reply.

    :return: None.
    :raises SystemExit: If a specialist agent cannot be reached.
    """
    parser = argparse.ArgumentParser(
        description="Ask the Host Agent. It routes the question to a specialist over A2A."
    )
    parser.add_argument("question", help="Question to ask.")
    parser.add_argument(
        "--traveler",
        required=True,
        help="Email of the traveler, for example aarav.mehta@example.com.",
    )
    args = parser.parse_args()

    try:
        answer = asyncio.run(run(args.question.strip(), args.traveler))
    except A2AError as error:
        raise SystemExit(f"Could not reach a specialist agent: {error}") from error

    skill = answer.skill_id or "none"
    agent = answer.agent_name or "no specialist"
    print(f"Route: {skill} ({agent}, confidence {answer.confidence:.2f})")
    print(answer.text)
    if answer.state == INPUT_REQUIRED_STATE:
        print(
            "The specialist is waiting for your reply. "
            "Multi-turn replies arrive in Host end-to-end."
        )


if __name__ == "__main__":
    main()
