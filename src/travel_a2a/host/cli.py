"""Command-line runner for the Host Agent: route a question and answer confirmation prompts."""

import argparse
import asyncio
import uuid

from a2a.client.errors import A2AError

from travel_a2a.host.agent import INPUT_REQUIRED_STATE, HostAgent
from travel_a2a.host.discovery import discover_routes
from travel_a2a.host.routing import create_decision_client


async def run(question: str, traveler: str) -> None:
    """Discover the specialists, answer one question, and prompt while a specialist needs input.

    :param question: Traveler question.
    :param traveler: Traveler email forwarded to the specialist.
    :return: None.
    """
    host = HostAgent(await discover_routes(), create_decision_client())
    context_id = str(uuid.uuid4())
    answer = await host.answer(question, traveler, context_id)
    print(
        f"Route: {answer.skill_id or 'none'} ({answer.agent_name or 'no specialist'})"
    )
    print(answer.text)
    while answer.state == INPUT_REQUIRED_STATE:
        reply = input("> ").strip()
        if not reply:
            continue
        answer = await host.answer(reply, traveler, context_id)
        print(answer.text)


def main() -> None:
    """Parse CLI arguments and run one question.

    :return: None.
    :raises SystemExit: If the question is empty or a specialist agent fails.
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
    question = args.question.strip()
    if not question:
        raise SystemExit("Question cannot be empty.")

    try:
        asyncio.run(run(question, args.traveler))
    except A2AError as error:
        raise SystemExit(f"A specialist agent call failed: {error}") from error


if __name__ == "__main__":
    main()
