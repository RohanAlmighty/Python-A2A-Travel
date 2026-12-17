"""Shared paths and environment configuration for Python-A2A-Travel."""

from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
DATA_DIR: Path = PROJECT_ROOT / "data"

# Load .env into os.environ without overriding variables already set in the shell.
load_dotenv(PROJECT_ROOT / ".env", override=False)


def db_path(filename: str) -> Path:
    """Return the path to a SQLite database file inside the project's ``data/`` folder.

    :param filename: Database filename (for example ``bookings.db``).
    :return: Absolute path to the database file. The ``data/`` directory is created if missing.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename
