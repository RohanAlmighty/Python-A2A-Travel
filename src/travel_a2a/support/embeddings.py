"""Gemini Embedding 2 calls for the Support Agent's case index.

Gemini Embedding 2 does not accept a ``task_type``. The task is written into the text instead,
so queries and documents each use their own prefix.
"""

import os
from collections.abc import Sequence

from google import genai
from google.genai import types

from travel_a2a.config import load_model_config

EMBEDDING_DIMENSIONS: int = 768
QUERY_TEMPLATE: str = "task: search result | query: {query}"
DOCUMENT_TEMPLATE: str = "title: {title} | text: {content}"


def create_embedding_client() -> genai.Client:
    """Create the Gemini client used for embeddings.

    :return: ``genai.Client`` configured with ``GEMINI_API_KEY``.
    :raises ValueError: If ``GEMINI_API_KEY`` is not set.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Set GEMINI_API_KEY in .env or your shell environment.")
    return genai.Client(api_key=api_key)


def _embed(texts: Sequence[str]) -> list[list[float]]:
    """Embed already-formatted texts with the embedding model from ``models.json``.

    Each text is sent in its own request. Gemini Embedding 2 treats a list of strings in one
    request as parts of a single input, which would return one vector for the whole list.

    :param texts: Texts to embed, already in the prefix format the caller chose.
    :return: One vector per text, in the same order. Each has ``EMBEDDING_DIMENSIONS`` values.
    :raises ValueError: If the API does not return exactly one vector for a text.
    """
    client = create_embedding_client()
    model = load_model_config("embedding")["model"]
    config = types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSIONS)
    vectors: list[list[float]] = []
    for text in texts:
        response = client.models.embed_content(
            model=model, contents=text, config=config
        )
        embeddings = response.embeddings or []
        if len(embeddings) != 1:
            raise ValueError(f"Expected 1 embedding per text, got {len(embeddings)}.")
        vectors.append(list(embeddings[0].values or []))
    return vectors


def embed_documents(documents: Sequence[tuple[str, str]]) -> list[list[float]]:
    """Embed resolved cases for storage, using the document prefix.

    :param documents: Pairs of ``(title, content)``.
    :return: One ``EMBEDDING_DIMENSIONS``-length vector per document, in the same order.
    """
    return _embed(
        [
            DOCUMENT_TEMPLATE.format(title=title, content=content)
            for title, content in documents
        ]
    )


def embed_query(query: str) -> list[float]:
    """Embed a traveler's question for search, using the query prefix.

    :param query: Question text from the traveler.
    :return: One ``EMBEDDING_DIMENSIONS``-length vector.
    """
    return _embed([QUERY_TEMPLATE.format(query=query)])[0]
