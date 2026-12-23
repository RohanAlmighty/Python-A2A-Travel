"""SQLAlchemy models, vector index (sqlite-vec or pgvector), and seed and search helpers for the Support Agent."""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import sqlite_vec
from sqlalchemy import (
    Engine,
    String,
    Text,
    create_engine,
    event,
    func,
    select,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from travel_a2a.config import db_path
from travel_a2a.database import EXTENSIONS_SCHEMA, postgres_engine, using_postgres
from travel_a2a.support.embeddings import (
    EMBEDDING_DIMENSIONS,
    embed_documents,
    embed_query,
)

SUPPORT_DB_FILENAME: str = "support.db"
SUPPORT_SCHEMA: str = "support"
SEED_DATA_PATH: Path = Path(__file__).with_name("seed_data.json")
CASE_VECTORS_TABLE: str = "case_vectors"


class Base(DeclarativeBase):
    """Base declarative class for support ORM models."""


class SupportCase(Base):
    """Resolved support case. Its embedding lives in ``case_vectors`` under the same ID."""

    __tablename__ = "support_cases"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_ref: Mapped[str] = mapped_column(String(20), unique=True)
    category: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(160))
    problem: Mapped[str] = mapped_column(String(500))
    resolution: Mapped[str] = mapped_column(String(500))
    resolution_type: Mapped[str] = mapped_column(String(30))
    # Set for a non-refundable fare: a credit is the booking price minus this fee, and needs a cancelled booking.
    cancellation_fee_usd: Mapped[int | None] = mapped_column(nullable=True)


class SupportAction(Base):
    """Validated credit or refund for a traveler. ``request_id`` makes a retried call safe."""

    __tablename__ = "support_actions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_ref: Mapped[str] = mapped_column(String(20))
    traveler_email: Mapped[str] = mapped_column(String(200))
    action_type: Mapped[str] = mapped_column(String(20))
    amount_usd: Mapped[int]
    # Written by the model, so its length is not limited. Postgres rejects text over a set length.
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[str] = mapped_column(String(32))
    request_id: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True
    )
    # Set for credits: one year after they are issued. Refunds do not expire.
    expires_at: Mapped[str | None] = mapped_column(String(32), nullable=True)


@dataclass(frozen=True)
class CaseMatch:
    """One search result. A lower ``distance`` means the case is closer to the question."""

    case_ref: str
    title: str
    resolution: str
    resolution_type: str
    distance: float
    cancellation_fee_usd: int | None = None


def support_db_path() -> Path:
    """Return the path to the support SQLite database.

    :return: Path to ``data/support.db``.
    """
    return db_path(SUPPORT_DB_FILENAME)


def load_seed_data(path: Path = SEED_DATA_PATH) -> list[dict[str, Any]]:
    """Read the synthetic resolved cases from the seed JSON file.

    :param path: Path to the seed JSON file. Defaults to ``seed_data.json`` next to this module.
    :return: List of case dictionaries with ``case_ref``, ``category``, ``title``, ``problem``,
        ``resolution``, and ``resolution_type`` keys.
    """
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def get_engine() -> Engine:
    """Return a SQLAlchemy engine for the support tables in the configured database.

    SQLite connections load ``sqlite-vec`` and use rollback-journal mode, the same as the bookings
    database, so the file works on synced folders.

    :return: Shared Postgres engine, or a SQLite engine.
    """
    if using_postgres():
        return postgres_engine(SUPPORT_SCHEMA)
    engine = create_engine(f"sqlite:///{support_db_path()}")

    @event.listens_for(engine, "connect")
    def _load_vector_extension(
        dbapi_connection: object, _connection_record: object
    ) -> None:
        connection = dbapi_connection  # type: ignore[assignment]
        connection.enable_load_extension(True)  # type: ignore[attr-defined]
        sqlite_vec.load(connection)  # type: ignore[arg-type]
        connection.enable_load_extension(False)  # type: ignore[attr-defined]
        cursor = connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA journal_mode=DELETE;")
        cursor.close()

    return engine


def _create_schema(engine: Engine) -> None:
    """Create the support tables and the table that stores one vector per case.

    :param engine: Engine connected to the support database.
    :return: None.
    """
    Base.metadata.create_all(engine)
    if using_postgres():
        with engine.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {EXTENSIONS_SCHEMA}"))
            conn.execute(
                text(
                    f"CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA {EXTENSIONS_SCHEMA}"
                )
            )
            conn.execute(
                text(
                    f"CREATE TABLE IF NOT EXISTS {CASE_VECTORS_TABLE} ("
                    "case_id integer PRIMARY KEY REFERENCES support_cases (id), "
                    f"embedding vector({EMBEDDING_DIMENSIONS}) NOT NULL)"
                )
            )
        return
    with engine.begin() as conn:
        conn.execute(
            text(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS {CASE_VECTORS_TABLE} "
                f"USING vec0(embedding float[{EMBEDDING_DIMENSIONS}])"
            )
        )


def _vector_param(vector: list[float]) -> str | bytes:
    """Encode a vector for the configured database.

    :param vector: Embedding values.
    :return: pgvector text such as ``[0.1,0.2]``, or packed floats for ``sqlite-vec``.
    """
    if using_postgres():
        return json.dumps(vector)
    return sqlite_vec.serialize_float32(vector)


def _document_content(case: dict[str, Any]) -> str:
    """Build the text that is embedded for one case: the problem followed by the resolution.

    :param case: Case dictionary from the seed file.
    :return: Combined problem and resolution text.
    """
    return f"{case['problem']} Resolution: {case['resolution']}"


def _is_seeded(engine: Engine) -> bool:
    """Tell whether the support database already holds cases, adding any tables it is missing.

    :param engine: Engine connected to the support database.
    :return: True when at least one case is stored.
    """
    if not using_postgres() and not support_db_path().exists():
        return False
    _create_schema(engine)
    with Session(engine) as session:
        return (session.scalar(select(func.count(SupportCase.id))) or 0) > 0


def init_and_seed(*, reset: bool = False) -> Engine:
    """Create the support tables and embed the seed cases if the database is empty.

    Embeddings are computed before anything is deleted or written, so a failed embedding call
    leaves the stored data unchanged.

    :param reset: When ``True``, delete all support data and embed every case again.
    :return: Engine connected to the initialized database.
    """
    engine = get_engine()
    if not reset and _is_seeded(engine):
        return engine

    # Close the file during the network calls. A file that stayed open during a long embedding
    # run hit "attempt to write a readonly database" on the OneDrive folder.
    engine.dispose()
    cases = load_seed_data()
    vectors = embed_documents(
        [(case["title"], _document_content(case)) for case in cases]
    )

    if reset:
        with engine.begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {CASE_VECTORS_TABLE}"))
        Base.metadata.drop_all(engine)
    _create_schema(engine)
    insert_vector = text(
        f"INSERT INTO {CASE_VECTORS_TABLE} (case_id, embedding) "
        "VALUES (:case_id, CAST(:vector AS vector))"
        if using_postgres()
        else f"INSERT INTO {CASE_VECTORS_TABLE} (rowid, embedding) VALUES (:case_id, :vector)"
    )
    with Session(engine) as session:
        for item, vector in zip(cases, vectors, strict=True):
            case = SupportCase(**item)
            session.add(case)
            session.flush()
            session.execute(
                insert_vector, {"case_id": case.id, "vector": _vector_param(vector)}
            )
        session.commit()

    return engine


def search_cases(
    query: str, limit: int = 3, engine: Engine | None = None
) -> list[CaseMatch]:
    """Find the resolved cases closest in meaning to a traveler's question.

    :param query: Question text from the traveler.
    :param limit: Maximum number of matches to return.
    :param engine: Optional engine for the support database. Defaults to ``get_engine()``.
    :return: Matches ordered from closest to farthest.
    """
    engine = engine or get_engine()
    query_vector = _vector_param(embed_query(query))
    # Both backends rank by Euclidean distance, so results and distances match.
    nearest = text(
        f"SELECT case_id, embedding <-> CAST(:vector AS vector) AS distance "
        f"FROM {CASE_VECTORS_TABLE} ORDER BY distance LIMIT :limit"
        if using_postgres()
        else f"SELECT rowid, distance FROM {CASE_VECTORS_TABLE} "
        "WHERE embedding MATCH :vector AND k = :limit ORDER BY distance"
    )

    with Session(engine) as session:
        rows = session.execute(nearest, {"vector": query_vector, "limit": limit}).all()
        distances = {int(row[0]): float(row[1]) for row in rows}
        cases = {
            case.id: case
            for case in session.scalars(
                select(SupportCase).where(SupportCase.id.in_(list(distances)))
            ).all()
        }

    return [
        CaseMatch(
            case_ref=cases[case_id].case_ref,
            title=cases[case_id].title,
            resolution=cases[case_id].resolution,
            resolution_type=cases[case_id].resolution_type,
            distance=distance,
            cancellation_fee_usd=cases[case_id].cancellation_fee_usd,
        )
        for case_id, distance in distances.items()
        if case_id in cases
    ]


def main() -> None:
    """Seed the support index, or search it with ``--search``.

    :return: None.
    """
    parser = argparse.ArgumentParser(
        description="Seed and search the Support Agent's resolved case index."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete all support data in the configured database and embed every case again.",
    )
    parser.add_argument(
        "--search",
        metavar="QUERY",
        help="Search past cases for QUERY and print the closest matches.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=3,
        help="Number of matches to print for --search (default: 3).",
    )
    args = parser.parse_args()

    if args.search is not None:
        if not _is_seeded(get_engine()):
            parser.error("No support cases yet. Run without --search first.")
        matches = search_cases(args.search, limit=args.limit)
        for match in matches:
            print(
                f"  {match.case_ref} | distance {match.distance:.4f} | "
                f"{match.title} ({match.resolution_type})"
            )
            print(f"      {match.resolution}")
        return

    engine = init_and_seed(reset=args.reset)
    print(f"Support database ready: {engine.url.render_as_string(hide_password=True)}")


if __name__ == "__main__":
    main()
