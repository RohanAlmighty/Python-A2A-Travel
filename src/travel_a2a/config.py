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


def create_chat_model() -> ChatGoogleGenerativeAI:
    """Create the Gemini chat model used by the agents.

    :return: Configured ``ChatGoogleGenerativeAI`` instance using the ``chat`` model from ``models.json``.
    :raises ValueError: If ``GEMINI_API_KEY`` is not set.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Set GEMINI_API_KEY in .env or your shell environment.")
    return ChatGoogleGenerativeAI(
        model=load_model_config("chat")["model"], google_api_key=api_key
    )


def db_path(filename: str) -> Path:
    """Return the path to a SQLite database file inside the project's ``data/`` folder.

    :param filename: Database filename (for example ``bookings.db``).
    :return: Absolute path to the database file. The ``data/`` directory is created if missing.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename
