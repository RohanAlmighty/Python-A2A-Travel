"""Load prompt templates from the ``prompts/`` folder next to each agent."""

from pathlib import Path


def load_prompt(path: Path, **variables: str) -> str:
    """Read a Markdown prompt template and fill its ``{placeholders}``.

    :param path: Path to the ``.md`` prompt template.
    :param variables: Values for the placeholders in the template.
    :return: The rendered prompt text.
    :raises KeyError: If the template uses a placeholder that is not provided.
    """
    return path.read_text(encoding="utf-8").format(**variables)
