"""LangChain tools for the Travel & Bookings Agent, backed by SQLAlchemy queries."""

import json

from langchain_core.tools import BaseTool, tool
from sqlalchemy import Engine, func, or_, select
from sqlalchemy.orm import Session

from travel_a2a.bookings.db import Airport, Booking, Flight, Traveler


def resolve_airport_codes(session: Session, value: str) -> list[str]:
    """Map an airport code or city name to the matching airport codes.

    :param session: Open SQLAlchemy session.
    :param value: Airport code (for example ``NRT``) or city name (for example ``Tokyo``), case-insensitive.
    :return: Matching airport codes. Empty list if nothing matches.
    """
    needle = value.strip()
    stmt = select(Airport.code).where(
        or_(
            func.upper(Airport.code) == needle.upper(),
            func.lower(Airport.city) == needle.lower(),
        )
    )
    return list(session.scalars(stmt).all())


def search_flights(
    session: Session,
    origin: str,
    destination: str,
    departure_date: str | None = None,
) -> list[dict[str, object]]:
    """Find flights with seats available between two airports or cities.

    :param session: Open SQLAlchemy session.
    :param origin: Origin airport code or city name.
    :param destination: Destination airport code or city name.
    :param departure_date: Optional full date (``YYYY-MM-DD``) or month prefix (``YYYY-MM``).
    :return: Matching flights ordered by departure date and time.
    """
    origins = resolve_airport_codes(session, origin)
    destinations = resolve_airport_codes(session, destination)
    if not origins or not destinations:
        return []

    stmt = (
        select(Flight)
        .where(
            Flight.origin.in_(origins),
            Flight.destination.in_(destinations),
            Flight.seats_available > 0,
        )
        .order_by(Flight.departure_date, Flight.departure_time)
    )
    if departure_date:
        stmt = stmt.where(Flight.departure_date.startswith(departure_date.strip()))

    return [
        {
            "flight_number": f.flight_number,
            "airline": f.airline,
            "origin": f.origin,
            "destination": f.destination,
            "departure_date": f.departure_date,
            "departure_time": f.departure_time,
            "arrival_time": f.arrival_time,
            "price_usd": f.price_usd,
            "seats_available": f.seats_available,
        }
        for f in session.scalars(stmt).all()
    ]


def list_bookings(session: Session, traveler_email: str) -> list[dict[str, object]]:
    """List every booking belonging to a traveler, with flight details.

    :param session: Open SQLAlchemy session.
    :param traveler_email: Email address identifying the traveler.
    :return: Bookings ordered by departure date. Empty list if the traveler is unknown.
    """
    stmt = (
        select(Booking, Flight)
        .join(Flight, Booking.flight_id == Flight.id)
        .join(Traveler, Booking.traveler_id == Traveler.id)
        .where(Traveler.email == traveler_email)
        .order_by(Flight.departure_date, Flight.departure_time)
    )
    return [
        {
            "booking_ref": booking.booking_ref,
            "status": booking.status,
            "booked_at": booking.booked_at,
            "flight_number": flight.flight_number,
            "airline": flight.airline,
            "origin": flight.origin,
            "destination": flight.destination,
            "departure_date": flight.departure_date,
            "departure_time": flight.departure_time,
            "arrival_time": flight.arrival_time,
        }
        for booking, flight in session.execute(stmt).all()
    ]


def make_tools(engine: Engine, traveler_email: str) -> list[BaseTool]:
    """Build the agent's tools bound to one database engine and one traveler.

    The traveler is fixed here rather than chosen by the model, so the model cannot read another traveler's bookings.

    :param engine: SQLAlchemy engine for ``bookings.db``.
    :param traveler_email: Email address of the traveler the agent is serving.
    :return: List containing the ``search_flights`` and ``list_my_bookings`` tools.
    """

    @tool("search_flights")
    def search_flights_tool(
        origin: str,
        destination: str,
        departure_date: str | None = None,
    ) -> str:
        """Search flights with seats available between two airports or cities.

        Use airport codes or city names (for example "DEL" or "Tokyo"). Set departure_date to
        a full date (YYYY-MM-DD) or a month (YYYY-MM), or leave it empty to search all dates.

        :param origin: Origin airport code or city name.
        :param destination: Destination airport code or city name.
        :param departure_date: Optional full date (YYYY-MM-DD) or month (YYYY-MM).
        :return: JSON list of matching flights (empty list if none).
        """
        with Session(engine) as session:
            rows = search_flights(session, origin, destination, departure_date)
        return json.dumps(rows)

    @tool("list_my_bookings")
    def list_my_bookings_tool() -> str:
        """List the current traveler's bookings with flight details.

        :return: JSON list of the traveler's bookings (empty list if none).
        """
        with Session(engine) as session:
            rows = list_bookings(session, traveler_email)
        return json.dumps(rows)

    return [search_flights_tool, list_my_bookings_tool]
