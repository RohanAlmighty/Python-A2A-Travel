"""Serve the Travel & Bookings Agent over A2A (REST binding) on port 9001."""

from collections.abc import AsyncIterator
from contextlib import ExitStack, asynccontextmanager

import uvicorn
from a2a.server.request_handlers.default_request_handler_v2 import (
    DefaultRequestHandlerV2,
)
from a2a.server.routes import create_agent_card_routes, create_rest_routes
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from starlette.applications import Starlette

from travel_a2a.bookings.agent_card import build_agent_card
from travel_a2a.bookings.db import BOOKINGS_SCHEMA, init_and_seed
from travel_a2a.bookings.executor import BookingsExecutor
from travel_a2a.checkpointing import open_checkpointer

BOOKINGS_HOST: str = "127.0.0.1"
BOOKINGS_PORT: int = 9001


def build_app(url: str) -> Starlette:
    """Build the ASGI app with the A2A REST routes, the Agent Card, and a persistent checkpointer.

    :param url: Base URL advertised in the Agent Card.
    :return: Starlette application to run with uvicorn.
    """
    stack = ExitStack()
    checkpointer = stack.enter_context(open_checkpointer(BOOKINGS_SCHEMA))
    card = build_agent_card(url)
    handler = DefaultRequestHandlerV2(
        agent_executor=BookingsExecutor(checkpointer),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        """Close the checkpoint database when the server shuts down.

        :param _app: The Starlette application (unused).
        :return: Async context that lives for the server's lifetime.
        """
        yield
        stack.close()

    # The card route must come first: the REST routes include a `/{tenant}` mount that would shadow it.
    routes = [*create_agent_card_routes(card), *create_rest_routes(handler)]
    return Starlette(routes=routes, lifespan=lifespan)


def create_server() -> uvicorn.Server:
    """Seed the bookings database if needed and prepare the A2A server.

    :return: Server that is ready to run.
    """
    init_and_seed()
    url = f"http://{BOOKINGS_HOST}:{BOOKINGS_PORT}"
    app = build_app(url)
    return uvicorn.Server(uvicorn.Config(app, host=BOOKINGS_HOST, port=BOOKINGS_PORT))


def main() -> None:
    """Seed the bookings database if needed and start the A2A server on port 9001.

    :return: None.
    """
    create_server().run()


if __name__ == "__main__":
    main()
