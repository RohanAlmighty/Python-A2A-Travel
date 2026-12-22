"""Command-line runner for the Travel & Bookings Agent (search, list, and book, change, or cancel with confirmation)."""

import argparse
import uuid

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from travel_a2a.bookings.db import init_and_seed
from travel_a2a.bookings.graph import CHECKPOINTS_FILENAME, build_graph
from travel_a2a.checkpointing import open_checkpointer
from travel_a2a.config import db_path


def main() -> None:
    """Parse CLI arguments, run one question, and answer any confirmation prompts.

    :return: None.
    :raises SystemExit: If there is nothing to ask or resume.
    """
    parser = argparse.ArgumentParser(
        description="Ask the Travel & Bookings Agent a question."
    )
    parser.add_argument(
        "question",
        nargs="?",
        help="Question to ask. Omit with --thread-id to resume a paused confirmation.",
    )
    parser.add_argument(
        "--traveler",
        required=True,
        help="Email of the traveler the agent serves, for example aarav.mehta@example.com.",
    )
    parser.add_argument(
        "--thread-id",
        help="Conversation thread to continue or resume (printed when a confirmation is pending).",
    )
    args = parser.parse_args()

    question = args.question.strip() if args.question else None
    if not question and not args.thread_id:
        question = input("Ask a travel question: ").strip()
        if not question:
            raise SystemExit("Question cannot be empty.")

    init_and_seed()
    thread_id = args.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    with open_checkpointer(db_path(CHECKPOINTS_FILENAME)) as checkpointer:
        graph = build_graph(args.traveler, checkpointer=checkpointer)
        if question:
            graph.invoke({"messages": [HumanMessage(content=question)]}, config)

        state = graph.get_state(config)
        while state.interrupts:
            print(f"\nThread ID: {thread_id}")
            print(state.interrupts[0].value["message"])
            answer = input("> ").strip()
            graph.invoke(Command(resume=answer), config)
            state = graph.get_state(config)

        messages = graph.get_state(config).values.get("messages", [])
        if not messages:
            raise SystemExit("Nothing to show for this thread.")
        print(messages[-1].text)


if __name__ == "__main__":
    main()
