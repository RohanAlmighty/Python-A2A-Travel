"""Shared paths and environment configuration for Python-A2A-Travel."""

import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
DATA_DIR: Path = PROJECT_ROOT / "data"
CHAT_MODEL: str = "gemini-3.5-flash-lite"

# Load .env into os.environ without overriding variables already set in the shell.
load_dotenv(PROJECT_ROOT / ".env", override=False)


def create_chat_model() -> ChatGoogleGenerativeAI:
    """Create the Gemini chat model used by the agents.

    :return: Configured ``ChatGoogleGenerativeAI`` instance using ``CHAT_MODEL``.
    :raises ValueError: If ``GEMINI_API_KEY`` is not set.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Set GEMINI_API_KEY in .env or your shell environment.")
    return ChatGoogleGenerativeAI(model=CHAT_MODEL, google_api_key=api_key)


def db_path(filename: str) -> Path:
    """Return the path to a SQLite database file inside the project's ``data/`` folder.

    :param filename: Database filename (for example ``bookings.db``).
    :return: Absolute path to the database file. The ``data/`` directory is created if missing.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename
