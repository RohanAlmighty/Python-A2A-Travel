"""LangChain tools for the Travel & Bookings Agent, backed by SQLAlchemy queries."""

import json
import uuid
from datetime import datetime, timezone
from typing import Annotated

from langchain_core.tools import BaseTool, InjectedToolCallId, tool
from langgraph.types import interrupt
from sqlalchemy import Engine, func, or_, select, update
from sqlalchemy.exc import IntegrityError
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

    return [flight_to_dict(f) for f in session.scalars(stmt).all()]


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


def flight_to_dict(flight: Flight) -> dict[str, object]:
    """Convert a ``Flight`` row into a plain dictionary for tool output and interrupts.

    :param flight: Flight ORM object.
    :return: Dictionary with flight number, route, schedule, price, and seats.
    """
    return {
        "flight_number": flight.flight_number,
        "airline": flight.airline,
        "origin": flight.origin,
        "destination": flight.destination,
        "departure_date": flight.departure_date,
        "departure_time": flight.departure_time,
        "arrival_time": flight.arrival_time,
        "price_usd": flight.price_usd,
        "seats_available": flight.seats_available,
    }


def check_bookable(
    session: Session, traveler_email: str, flight_number: str
) -> tuple[Flight | None, str | None]:
    """Check, without changing any data, whether a traveler can book a flight.

    :param session: Open SQLAlchemy session.
    :param traveler_email: Email address of the traveler.
    :param flight_number: Flight number to check, for example ``SQ-403``.
    :return: Tuple of the ``Flight`` (or ``None``) and an error message (or ``None`` if bookable).
    """
    flight = session.scalar(
        select(Flight).where(Flight.flight_number == flight_number.strip().upper())
    )
    if flight is None:
        return None, f"No flight numbered {flight_number} exists."
    if flight.seats_available <= 0:
        return flight, f"{flight.flight_number} has no seats left."

    traveler = session.scalar(select(Traveler).where(Traveler.email == traveler_email))
    if traveler is not None:
        existing = session.scalar(
            select(Booking.id).where(
                Booking.traveler_id == traveler.id,
                Booking.flight_id == flight.id,
                Booking.status == "CONFIRMED",
            )
        )
        if existing is not None:
            return (
                flight,
                f"The traveler already has a confirmed booking on {flight.flight_number}.",
            )
    return flight, None


def _booking_result(booking: Booking, flight: Flight) -> dict[str, object]:
    """Build the result returned for a saved booking.

    :param booking: Saved ``Booking`` row.
    :param flight: ``Flight`` the booking is for.
    :return: Dictionary with the booking reference, status, time, and flight details.
    """
    return {
        "booking_ref": booking.booking_ref,
        "booking_status": booking.status,
        "booked_at": booking.booked_at,
        "flight": flight_to_dict(flight),
    }


def find_booking_by_request(
    session: Session, request_id: str
) -> dict[str, object] | None:
    """Find a booking that was saved for a given confirmation request.

    :param session: Open SQLAlchemy session.
    :param request_id: Identifier of the confirmation request (the tool call ID).
    :return: Booking details, or ``None`` if no booking was saved for this request.
    """
    row = session.execute(
        select(Booking, Flight)
        .join(Flight, Booking.flight_id == Flight.id)
        .where(Booking.request_id == request_id)
    ).first()
    if row is None:
        return None
    booking, flight = row
    return _booking_result(booking, flight)


def reserve_seat(
    session: Session, traveler_email: str, flight_number: str, request_id: str
) -> dict[str, object] | None:
    """Create a confirmed booking and take one seat, only if a seat is still free.

    Idempotent per ``request_id``: if a booking already exists for this request, it is returned
    and no second seat is taken. This makes a retried confirmation safe after a failed checkpoint save.

    :param session: Open SQLAlchemy session.
    :param traveler_email: Email address of the traveler.
    :param flight_number: Flight number to book.
    :param request_id: Identifier of the confirmation request (the tool call ID).
    :return: Booking details, or ``None`` if the traveler, flight, or last seat is no longer available.
    """
    existing = find_booking_by_request(session, request_id)
    if existing is not None:
        return existing

    traveler = session.scalar(select(Traveler).where(Traveler.email == traveler_email))
    flight = session.scalar(
        select(Flight).where(Flight.flight_number == flight_number.strip().upper())
    )
    if traveler is None or flight is None:
        return None

    # Conditional update: only succeeds if a seat is still free at write time.
    result = session.execute(
        update(Flight)
        .where(Flight.id == flight.id, Flight.seats_available > 0)
        .values(seats_available=Flight.seats_available - 1)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        session.rollback()
        return None

    booking = Booking(
        traveler_id=traveler.id,
        flight_id=flight.id,
        booking_ref=f"TRV-{uuid.uuid4().hex[:6].upper()}",
        status="CONFIRMED",
        booked_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        request_id=request_id,
    )
    session.add(booking)
    try:
        session.commit()
    except IntegrityError:
        # A concurrent call saved the same request first. Roll back our seat change and return theirs.
        session.rollback()
        saved = find_booking_by_request(session, request_id)
        if saved is None:
            raise
        return saved
    return _booking_result(booking, flight)


def make_tools(engine: Engine, traveler_email: str) -> list[BaseTool]:
    """Build the agent's tools bound to one database engine and one traveler.

    The traveler is fixed here rather than chosen by the model, so the model cannot read or book for another traveler.

    :param engine: SQLAlchemy engine for ``bookings.db``.
    :param traveler_email: Email address of the traveler the agent is serving.
    :return: List containing the ``search_flights``, ``list_my_bookings``, and ``book_flight`` tools.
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

    @tool("book_flight")
    def book_flight_tool(
        flight_number: str, tool_call_id: Annotated[str, InjectedToolCallId]
    ) -> str:
        """Book a flight for the current traveler. The traveler must confirm before the booking is saved.

        Use a flight_number returned by search_flights. Only call this when the traveler asks to book.

        :param flight_number: Flight number to book, for example "SQ-403".
        :param tool_call_id: Identifier of this call, set by the framework. Makes a retried confirmation safe.
        :return: JSON result with status "booked", "cancelled", or "error".
        """
        with Session(engine) as session:
            # A confirmation that already saved a booking (for example, before a failed checkpoint save) is returned as-is.
            saved = find_booking_by_request(session, tool_call_id)
            if saved is not None:
                return json.dumps({"status": "booked", **saved})
            flight, problem = check_bookable(session, traveler_email, flight_number)
            if problem is not None:
                return json.dumps({"status": "error", "message": problem})
            details = flight_to_dict(flight)

        # Pauses the graph here. The CLI shows the question and resumes with the traveler's answer.
        answer = interrupt(
            {
                "action": "confirm_booking",
                "message": (
                    f"Book {details['airline']} {details['flight_number']} from {details['origin']} "
                    f"to {details['destination']} on {details['departure_date']} "
                    f"at {details['departure_time']} for ${details['price_usd']}? Reply yes or no."
                ),
                "flight": details,
            }
        )
        if str(answer).strip().lower() not in {"yes", "y"}:
            return json.dumps(
                {"status": "cancelled", "message": "The traveler declined the booking."}
            )

        with Session(engine) as session:
            booking = reserve_seat(session, traveler_email, flight_number, tool_call_id)
        if booking is None:
            return json.dumps(
                {
                    "status": "error",
                    "message": "The flight sold out before the booking was saved.",
                }
            )
        return json.dumps({"status": "booked", **booking})

    return [search_flights_tool, list_my_bookings_tool, book_flight_tool]
