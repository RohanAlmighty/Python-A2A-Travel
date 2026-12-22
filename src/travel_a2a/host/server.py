"""Serve the Host Agent over A2A (REST binding) on port 8000."""

import asyncio

import uvicorn
from a2a.client.errors import A2AError
from a2a.server.request_handlers.default_request_handler_v2 import (
    DefaultRequestHandlerV2,
)
from a2a.server.routes import create_agent_card_routes, create_rest_routes
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from starlette.applications import Starlette

from travel_a2a.host.agent import HostAgent
from travel_a2a.host.agent_card import build_agent_card
from travel_a2a.host.discovery import discover_routes
from travel_a2a.host.executor import HostExecutor
from travel_a2a.host.routing import create_decision_client

HOST_HOST: str = "127.0.0.1"
HOST_PORT: int = 8000


def build_app(url: str, host: HostAgent) -> Starlette:
    """Build the ASGI app with the A2A REST routes and the Host Agent Card.

    :param url: Base URL advertised in the Agent Card.
    :param host: Host Agent that answers the messages.
    :return: Starlette application to run with uvicorn.
    """
    card = build_agent_card(url)
    handler = DefaultRequestHandlerV2(
        agent_executor=HostExecutor(host),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    # The card route must come first: the REST routes include a `/{tenant}` mount that would shadow it.
    routes = [*create_agent_card_routes(card), *create_rest_routes(handler)]
    return Starlette(routes=routes)


def main() -> None:
    """Discover the specialists and start the Host A2A server on port 8000.

    :return: None.
    :raises SystemExit: If a specialist Agent Card cannot be fetched.
    """
    try:
        routes = asyncio.run(discover_routes())
    except A2AError as error:
        raise SystemExit(
            f"Start the Bookings and Support servers first. {error}"
        ) from error
    host = HostAgent(routes, create_decision_client())
    app = build_app(f"http://{HOST_HOST}:{HOST_PORT}", host)
    uvicorn.run(app, host=HOST_HOST, port=HOST_PORT)


if __name__ == "__main__":
    main()
