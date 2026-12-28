"""Serve the Host web page with the Agent Cards and models filled in."""

import hashlib
import json
from pathlib import Path

from a2a.types.a2a_pb2 import AgentCard
from google.protobuf.json_format import MessageToDict
from starlette.requests import Request
from starlette.responses import HTMLResponse
from starlette.routing import Route

from travel_a2a.config import load_model_config

CARDS_PLACEHOLDER: str = "__CARDS_JSON__"
MODELS_PLACEHOLDER: str = "__MODELS_JSON__"
MODEL_ROLES: tuple[str, ...] = ("routing", "chat", "embedding")


def _asset_version(asset_path: Path) -> str:
    """Return a short content hash so browsers fetch updated CSS/JS after deploys."""
    return hashlib.sha256(asset_path.read_bytes()).hexdigest()[:8]


def create_page_route(
    page_path: Path, host_card: AgentCard, agent_cards: list[AgentCard]
) -> Route:
    """Create the ``/`` route that returns the chat page.

    :param page_path: HTML file that contains the cards and models placeholders.
    :param host_card: Agent Card of the Host.
    :param agent_cards: Agent Cards of the discovered specialists.
    :return: Starlette route for ``GET /``.
    """
    # Escaping "<" keeps values from closing the script tag that holds this JSON.
    cards = {
        "host": MessageToDict(host_card),
        "agents": [MessageToDict(card) for card in agent_cards],
    }
    cards_json = json.dumps(cards).replace("<", "\\u003c")
    models = {role: load_model_config(role)["model"] for role in MODEL_ROLES}
    models_json = json.dumps(models).replace("<", "\\u003c")
    css_v = _asset_version(page_path.with_name("style.css"))
    js_v = _asset_version(page_path.with_name("app.js"))
    html = (
        page_path.read_text(encoding="utf-8")
        .replace(CARDS_PLACEHOLDER, cards_json)
        .replace(MODELS_PLACEHOLDER, models_json)
        .replace("/static/style.css", f"/static/style.css?v={css_v}")
        .replace("/static/app.js", f"/static/app.js?v={js_v}")
    )

    async def page(_request: Request) -> HTMLResponse:
        """Return the chat page.

        :param _request: Incoming request (unused).
        :return: HTML response.
        """
        return HTMLResponse(html)

    return Route("/", page)
