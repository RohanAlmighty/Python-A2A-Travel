"""Serve the Host Agent over A2A (REST binding) and its web page, on port 8000 by default."""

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
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from travel_a2a.config import host_bind, host_public_url
from travel_a2a.host.accounts import ensure_demo_accounts
from travel_a2a.host.agent import HostAgent
from travel_a2a.host.agent_card import build_agent_card
from travel_a2a.host.auth import SessionAuthMiddleware, create_auth_routes
from travel_a2a.host.discovery import discover_routes
from travel_a2a.host.executor import HostExecutor
from travel_a2a.host.reset import create_reset_routes
from travel_a2a.host.routing import create_decision_client
from travel_a2a.host.web_page import create_page_route

WEB_DIR: Path = Path(__file__).with_name("web")


async def health(_request: Request) -> JSONResponse:
    """Report that the Host is up, for hosting platforms that poll a health URL.

    :param _request: Incoming request, not used.
    :return: JSON response with ``{"status": "ok"}``.
    """
    return JSONResponse({"status": "ok"})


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
        Route("/health", health),
        *create_reset_routes(host),
        *create_auth_routes(),
        create_page_route(WEB_DIR / "index.html", card, agent_cards),
        Mount("/static", StaticFiles(directory=WEB_DIR)),
        *create_agent_card_routes(card),
        *create_rest_routes(handler),
    ]
    return Starlette(
        routes=routes,
        middleware=[Middleware(SessionAuthMiddleware)],
    )


def create_server() -> uvicorn.Server:
    """Discover the specialists and prepare the Host A2A server (``HOST``/``PORT``, default port 8000).

    :return: Server that is ready to run.
    :raises SystemExit: If a specialist Agent Card cannot be fetched.
    """
    bind_host, bind_port = host_bind()
    ensure_demo_accounts()
    try:
        routes = asyncio.run(discover_routes())
    except A2AError as error:
        raise SystemExit(
            f"Start the Bookings and Support servers first. {error}"
        ) from error
    host = HostAgent(routes, create_decision_client())
    # Each skill has its own route, so the same card appears once per skill.
    cards = {route.card.name: route.card for route in routes.values()}
    app = build_app(host_public_url(bind_port), host, list(cards.values()))
    return uvicorn.Server(uvicorn.Config(app, host=bind_host, port=bind_port))


def main() -> None:
    """Start the Host A2A server.

    :return: None.
    :raises SystemExit: If a specialist Agent Card cannot be fetched.
    """
    create_server().run()


if __name__ == "__main__":
    main()
