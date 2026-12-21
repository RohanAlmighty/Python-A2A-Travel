"""Command-line runner for the Support Agent (past-case search, bookings lookup, and credits or refunds)."""

import argparse

from langchain_core.messages import HumanMessage

from travel_a2a.bookings.db import init_and_seed as init_bookings
from travel_a2a.support.db import init_and_seed as init_support
from travel_a2a.support.graph import build_graph


def main() -> None:
    """Parse CLI arguments, run one support question, and print the agent's reply.

    :return: None.
    :raises SystemExit: If the problem description is empty.
    """
    parser = argparse.ArgumentParser(
        description="Ask the Support Agent a question about a travel problem."
    )
    parser.add_argument(
        "question",
        nargs="?",
        help="Problem to describe.",
    )
    parser.add_argument(
        "--traveler",
        required=True,
        help="Email of the traveler the agent serves, for example aarav.mehta@example.com.",
    )
    args = parser.parse_args()

    question = (
        args.question.strip()
        if args.question
        else input("Describe the problem: ").strip()
    )
    if not question:
        raise SystemExit("Problem description cannot be empty.")

    init_support()
    init_bookings()
    graph = build_graph(args.traveler)
    result = graph.invoke({"messages": [HumanMessage(content=question)]})
    print(result["messages"][-1].text)


if __name__ == "__main__":
    main()
