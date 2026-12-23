"""Shared paths and environment configuration for Python-A2A-Travel."""

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
DATA_DIR: Path = PROJECT_ROOT / "data"
MODELS_PATH: Path = Path(__file__).with_name("models.json")
# Request metadata key that tells an agent which traveler it serves.
TRAVELER_METADATA_KEY: str = "traveler_email"

# Load .env into os.environ without overriding variables already set in the shell.
load_dotenv(PROJECT_ROOT / ".env", override=False)


def load_model_config(role: str) -> dict[str, Any]:
    """Read the model settings for one role from ``models.json``.

    :param role: Model role key, one of ``chat``, ``routing``, or ``embedding``.
    :return: Dictionary with ``model``, ``stage``, and ``purpose`` keys.
    :raises KeyError: If the role is not defined in ``models.json``.
    """
    models: dict[str, dict[str, Any]] = json.loads(
        MODELS_PATH.read_text(encoding="utf-8")
    )
    return models[role]


def gemini_api_key() -> str:
    """Return the Gemini API key used for chat, routing, and embeddings.

    :return: Value of ``GEMINI_API_KEY``.
    :raises ValueError: If ``GEMINI_API_KEY`` is not set.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Set GEMINI_API_KEY in .env or your shell environment.")
    return api_key


def create_chat_model() -> ChatGoogleGenerativeAI:
    """Create the Gemini chat model used by the agents.

    :return: Configured ``ChatGoogleGenerativeAI`` instance using the ``chat`` model from ``models.json``.
    :raises ValueError: If ``GEMINI_API_KEY`` is not set.
    """
    return ChatGoogleGenerativeAI(
        model=load_model_config("chat")["model"], google_api_key=gemini_api_key()
    )


def host_bind() -> tuple[str, int]:
    """Return the address and port the Host Agent listens on.

    ``HOST`` defaults to ``127.0.0.1``, so the server stays on this machine. Hosting platforms
    need ``HOST=0.0.0.0`` and read the port from ``PORT``, which defaults to ``8000``.

    :return: Tuple of bind address and port.
    :raises ValueError: If ``PORT`` is not a whole number.
    """
    host = os.getenv("HOST", "").strip() or "127.0.0.1"
    port_text = os.getenv("PORT", "").strip() or "8000"
    if not port_text.isdigit():
        raise ValueError(f"PORT must be a whole number, not {port_text!r}.")
    return host, int(port_text)


def host_public_url(port: int) -> str:
    """Return the address the Host advertises in its Agent Card.

    Set ``PUBLIC_URL`` when clients reach the Host through another address, such as a
    hosting platform's HTTPS URL. Otherwise the local address is used.

    :param port: Port the Host listens on, used for the local fallback.
    :return: Base URL without a trailing slash.
    """
    public = os.getenv("PUBLIC_URL", "").strip().rstrip("/")
    return public or f"http://127.0.0.1:{port}"


def db_path(filename: str) -> Path:
    """Return the path to a SQLite database file inside the project's ``data/`` folder.

    :param filename: Database filename (for example ``bookings.db``).
    :return: Absolute path to the database file. The ``data/`` directory is created if missing.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename
