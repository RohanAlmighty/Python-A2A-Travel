"""Serve the Host Agent over A2A (REST binding) and its web page on port 8000."""

import asyncio
from pathlib import Path

import uvicorn
from a2a.client.errors import A2AError
from a2a.server.request_handlers.default_request_handler_v2 import (
    DefaultRequestHandlerV2,
)
from a2a.server.routes import create_agent_card_routes, create_rest_routes
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from a2a.types.a2a_pb2 import AgentCard
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles

from travel_a2a.host.agent import HostAgent
from travel_a2a.host.agent_card import build_agent_card
from travel_a2a.host.discovery import discover_routes
from travel_a2a.host.executor import HostExecutor
from travel_a2a.host.routing import create_decision_client
from travel_a2a.host.web_page import create_page_route

HOST_HOST: str = "127.0.0.1"
HOST_PORT: int = 8000
WEB_DIR: Path = Path(__file__).with_name("web")


def build_app(url: str, host: HostAgent, agent_cards: list[AgentCard]) -> Starlette:
    """Build the ASGI app with the web page, the A2A REST routes, and the Host Agent Card.

    :param url: Base URL advertised in the Agent Card.
    :param host: Host Agent that answers the messages.
    :param agent_cards: Agent Cards of the discovered specialists, shown on the web page.
    :return: Starlette application to run with uvicorn.
    """
    card = build_agent_card(url)
    handler = DefaultRequestHandlerV2(
        agent_executor=HostExecutor(host),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    # The REST routes must come last: they include a `/{tenant}` mount that would shadow the others.
    routes = [
        create_page_route(WEB_DIR / "index.html", card, agent_cards),
        Mount("/static", StaticFiles(directory=WEB_DIR)),
        *create_agent_card_routes(card),
        *create_rest_routes(handler),
    ]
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
    # Each skill has its own route, so the same card appears once per skill.
    cards = {route.card.name: route.card for route in routes.values()}
    app = build_app(f"http://{HOST_HOST}:{HOST_PORT}", host, list(cards.values()))
    uvicorn.run(app, host=HOST_HOST, port=HOST_PORT)


if __name__ == "__main__":
    main()
