"""SQLAlchemy models and seed loader for the Bookings Agent."""

import argparse
import json
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, ForeignKey, String, create_engine, event, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from travel_a2a.config import db_path
from travel_a2a.database import postgres_engine, using_postgres

BOOKINGS_DB_FILENAME: str = "bookings.db"
BOOKINGS_SCHEMA: str = "bookings"
SEED_DATA_PATH: Path = Path(__file__).with_name("seed_data.json")


class Base(DeclarativeBase):
    """Base declarative class for bookings ORM models."""


class Traveler(Base):
    """Synthetic traveler profile."""

    __tablename__ = "travelers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    loyalty_tier: Mapped[str] = mapped_column(String(40))
    home_airport: Mapped[str] = mapped_column(String(10))


class Flight(Base):
    """Scheduled flight available for search and booking."""

    __tablename__ = "flights"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    flight_number: Mapped[str] = mapped_column(String(20), unique=True)
    airline: Mapped[str] = mapped_column(String(80))
    origin: Mapped[str] = mapped_column(String(10))
    destination: Mapped[str] = mapped_column(String(10))
    departure_date: Mapped[str] = mapped_column(String(10))
    departure_time: Mapped[str] = mapped_column(String(10))
    arrival_time: Mapped[str] = mapped_column(String(10))
    price_usd: Mapped[int]
    seats_available: Mapped[int]


class Booking(Base):
    """Flight reservation belonging to a traveler."""

    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    traveler_id: Mapped[int] = mapped_column(ForeignKey("travelers.id"))
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))
    booking_ref: Mapped[str] = mapped_column(String(20), unique=True)
    status: Mapped[str] = mapped_column(String(30))
    booked_at: Mapped[str] = mapped_column(String(32))
    # "traveler" or "airline" once cancelled, otherwise empty. It decides between a credit and a full refund.
    cancelled_by: Mapped[str | None] = mapped_column(String(20), nullable=True)
    request_id: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True
    )


class BookingChange(Base):
    """Confirmed cancellation or flight change. ``request_id`` makes a retried confirmation safe."""

    __tablename__ = "booking_changes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"))
    old_flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))
    # Empty for a cancellation.
    new_flight_id: Mapped[int | None] = mapped_column(
        ForeignKey("flights.id"), nullable=True
    )
    changed_at: Mapped[str] = mapped_column(String(32))
    request_id: Mapped[str] = mapped_column(String(64), unique=True)


class Itinerary(Base):
    """High-level trip itinerary for a traveler."""

    __tablename__ = "itineraries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    traveler_id: Mapped[int] = mapped_column(ForeignKey("travelers.id"))
    title: Mapped[str] = mapped_column(String(160))
    start_date: Mapped[str] = mapped_column(String(10))
    end_date: Mapped[str] = mapped_column(String(10))


class ItineraryDay(Base):
    """Daily plan entry inside an itinerary."""

    __tablename__ = "itinerary_days"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    itinerary_id: Mapped[int] = mapped_column(ForeignKey("itineraries.id"))
    day_number: Mapped[int]
    date: Mapped[str] = mapped_column(String(10))
    summary: Mapped[str] = mapped_column(String(300))


class Airport(Base):
    """Airport code and the city it serves, used to resolve city names in searches."""

    __tablename__ = "airports"

    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    city: Mapped[str] = mapped_column(String(80))


class PreferenceNote(Base):
    """Traveler preference note (seat, meal, or loyalty preference)."""

    __tablename__ = "preference_notes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    traveler_id: Mapped[int] = mapped_column(ForeignKey("travelers.id"))
    category: Mapped[str] = mapped_column(String(40))
    note: Mapped[str] = mapped_column(String(300))


def bookings_db_path() -> Path:
    """Return the path to the bookings SQLite database.

    :return: Path to ``data/bookings.db``.
    """
    return db_path(BOOKINGS_DB_FILENAME)


def load_seed_data(path: Path = SEED_DATA_PATH) -> dict[str, Any]:
    """Read the synthetic seed dataset from its JSON file.

    :param path: Path to the seed JSON file. Defaults to ``seed_data.json`` next to this module.
    :return: Parsed dictionary with ``travelers``, ``flights``, and ``bookings`` keys.
    """
    return json.loads(path.read_text(encoding="utf-8"))


def get_engine() -> Engine:
    """Return a SQLAlchemy engine for the bookings tables in the configured database.

    :return: Shared Postgres engine, or a SQLite engine with foreign keys enabled.
    """
    if using_postgres():
        return postgres_engine(BOOKINGS_SCHEMA)
    engine = create_engine(f"sqlite:///{bookings_db_path()}")

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(
        dbapi_connection: object, _connection_record: object
    ) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys = ON;")
        cursor.close()

    return engine


def init_and_seed(*, reset: bool = False) -> Engine:
    """Create all bookings tables and insert the JSON seed data if the database is empty.

    :param reset: When ``True``, delete all bookings data before seeding.
    :return: Engine connected to the initialized database.
    """
    engine = get_engine()
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    seed = load_seed_data()

    with Session(engine) as session:
        if (session.scalar(select(func.count(Flight.id))) or 0) > 0:
            return engine

        travelers_by_email: dict[str, Traveler] = {}
        for item in seed["travelers"]:
            traveler = Traveler(
                name=item["name"],
                email=item["email"],
                loyalty_tier=item["loyalty_tier"],
                home_airport=item["home_airport"],
            )
            session.add(traveler)
            travelers_by_email[traveler.email] = traveler
        session.flush()

        for item in seed["travelers"]:
            traveler = travelers_by_email[item["email"]]
            for pref in item.get("preferences", []):
                session.add(
                    PreferenceNote(
                        traveler_id=traveler.id,
                        category=pref["category"],
                        note=pref["note"],
                    )
                )
            for itin in item.get("itineraries", []):
                itinerary = Itinerary(
                    traveler_id=traveler.id,
                    title=itin["title"],
                    start_date=itin["start_date"],
                    end_date=itin["end_date"],
                )
                session.add(itinerary)
                session.flush()
                for day in itin.get("days", []):
                    session.add(
                        ItineraryDay(
                            itinerary_id=itinerary.id,
                            day_number=day["day_number"],
                            date=day["date"],
                            summary=day["summary"],
                        )
                    )

        for item in seed.get("airports", []):
            session.add(Airport(code=item["code"], city=item["city"]))

        flights_by_number: dict[str, Flight] = {}
        for item in seed["flights"]:
            flight = Flight(**item)
            session.add(flight)
            flights_by_number[flight.flight_number] = flight
        session.flush()

        for item in seed["bookings"]:
            session.add(
                Booking(
                    traveler_id=travelers_by_email[item["traveler_email"]].id,
                    flight_id=flights_by_number[item["flight_number"]].id,
                    booking_ref=item["booking_ref"],
                    status=item["status"],
                    booked_at=item["booked_at"],
                    cancelled_by=item.get("cancelled_by"),
                )
            )

        session.commit()

    return engine


def list_sample_flights(engine: Engine, limit: int = 5) -> list[Flight]:
    """Fetch a sample of flights ordered by departure date.

    :param engine: Engine connected to the bookings database.
    :param limit: Maximum number of flights to return.
    :return: List of ``Flight`` ORM objects.
    """
    with Session(engine) as session:
        stmt = select(Flight).order_by(Flight.departure_date.asc()).limit(limit)
        return list(session.scalars(stmt).all())


def main() -> None:
    """Seed the bookings database and print a sample of flights.

    :return: None.
    """
    parser = argparse.ArgumentParser(
        description="Initialize and seed the bookings database."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete all bookings data in the configured database before seeding.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Number of sample flights to print (default: 5).",
    )
    args = parser.parse_args()

    engine = init_and_seed(reset=args.reset)
    flights = list_sample_flights(engine, limit=args.limit)

    print(f"Database ready: {engine.url.render_as_string(hide_password=True)}")
    print(f"Showing {len(flights)} sample flights:")
    for flight in flights:
        print(
            f"  {flight.flight_number} ({flight.airline}): "
            f"{flight.origin} -> {flight.destination} on {flight.departure_date} "
            f"({flight.departure_time}-{flight.arrival_time}) | "
            f"${flight.price_usd} | {flight.seats_available} seats"
        )


if __name__ == "__main__":
    main()
