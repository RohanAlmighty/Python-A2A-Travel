"""Serve the Host web page with the discovered agents filled in."""

import json
from pathlib import Path

from starlette.requests import Request
from starlette.responses import HTMLResponse
from starlette.routing import Route

from travel_a2a.config import load_model_config

AGENTS_PLACEHOLDER: str = "__AGENTS_JSON__"
MODELS_PLACEHOLDER: str = "__MODELS_JSON__"
MODEL_ROLES: tuple[str, ...] = ("routing", "chat", "embedding")


def create_page_route(page_path: Path, agent_names: list[str]) -> Route:
    """Create the ``/`` route that returns the chat page.

    :param page_path: HTML file that contains the agents and models placeholders.
    :param agent_names: Names of the discovered specialists to draw on the page.
    :return: Starlette route for ``GET /``.
    """
    # Escaping "<" keeps values from closing the script tag that holds this JSON.
    agents_json = json.dumps(agent_names).replace("<", "\\u003c")
    models = {role: load_model_config(role)["model"] for role in MODEL_ROLES}
    models_json = json.dumps(models).replace("<", "\\u003c")
    html = (
        page_path.read_text(encoding="utf-8")
        .replace(AGENTS_PLACEHOLDER, agents_json)
        .replace(MODELS_PLACEHOLDER, models_json)
    )

    async def page(_request: Request) -> HTMLResponse:
        """Return the chat page.

        :param _request: Incoming request (unused).
        :return: HTML response.
        """
        return HTMLResponse(html)

    return Route("/", page)
