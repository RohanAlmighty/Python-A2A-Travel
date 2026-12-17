"""Command-line runner for the Travel & Bookings Agent (M2, no A2A)."""

import argparse

from langchain_core.messages import HumanMessage

from travel_a2a.bookings.db import init_and_seed
from travel_a2a.bookings.graph import build_graph


def main() -> None:
    """Parse CLI arguments, ask the agent one question, and print its answer.

    :return: None.
    """
    parser = argparse.ArgumentParser(
        description="Ask the Travel & Bookings Agent a question."
    )
    parser.add_argument(
        "question",
        nargs="?",
        help="Question to ask (prompted for if omitted).",
    )
    parser.add_argument(
        "--traveler",
        required=True,
        help="Email of the traveler the agent serves, for example aarav.mehta@example.com.",
    )
    args = parser.parse_args()

    question = (args.question or input("Ask a travel question: ")).strip()
    if not question:
        raise SystemExit("Question cannot be empty.")

    init_and_seed()
    graph = build_graph(args.traveler)
    result = graph.invoke({"messages": [HumanMessage(content=question)]})
    print(result["messages"][-1].text)


if __name__ == "__main__":
    main()
