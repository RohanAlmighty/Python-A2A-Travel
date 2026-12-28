"""Command-line runner for the Support Agent (past-case search, bookings lookup, and credits or refunds)."""

import argparse
import uuid

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from travel_a2a.checkpointing import open_checkpointer
from travel_a2a.support.db import SUPPORT_SCHEMA
from travel_a2a.support.db import init_and_seed as init_support
from travel_a2a.support.graph import build_graph


def main() -> None:
    """Parse CLI arguments, run one support question, and answer any confirmation prompts.

    :return: None.
    :raises SystemExit: If there is nothing to ask or resume.
    """
    parser = argparse.ArgumentParser(
        description="Ask the Support Agent a question about a travel problem."
    )
    parser.add_argument(
        "question",
        nargs="?",
        help="Problem to describe. Omit with --thread-id to resume a paused confirmation.",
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
        question = input("Describe the problem: ").strip()
        if not question:
            raise SystemExit("Problem description cannot be empty.")

    init_support()
    thread_id = args.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    with open_checkpointer(SUPPORT_SCHEMA) as checkpointer:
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
