"""LangChain tools for the Bookings Agent, backed by SQLAlchemy queries."""

import json
import re
import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from langchain_core.tools import BaseTool, InjectedToolCallId, tool
from langgraph.types import interrupt
from sqlalchemy import Engine, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from travel_a2a.bookings.db import (
    Airport,
    Booking,
    BookingChange,
    Flight,
    Traveler,
)

CONFIRMED: str = "CONFIRMED"
CANCELLED: str = "CANCELLED"
CANCELLED_BY_TRAVELER: str = "traveler"


def _new_traveler(traveler_email: str) -> Traveler:
    """Build a profile for a signed-up traveler who books for the first time.

    Bookings receives only the email, so the name is taken from it, for example ``rohan.dutta`` becomes ``Rohan Dutta``.

    :param traveler_email: Email of the traveler.
    :return: Unsaved ``Traveler`` with a standard tier and no home airport.
    """
    local_part = traveler_email.split("@", 1)[0]
    words = [word.capitalize() for word in re.split(r"[._\-\s]+", local_part) if word]
    return Traveler(
        name=(" ".join(words) or traveler_email)[:120],
        email=traveler_email,
        loyalty_tier="Standard",
        home_airport="",
    )


def _utc_now() -> str:
    """Return the current UTC time in the format stored in the database.

    :return: Timestamp such as ``2026-12-10T09:15:00Z``.
    """
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_yes(answer: object) -> bool:
    """Tell whether the traveler's answer to a confirmation is a yes.

    :param answer: Value the graph was resumed with.
    :return: True for ``yes`` or ``y`` in any case. Anything else counts as no.
    """
    return str(answer).strip().lower() in {"yes", "y"}


def _not_confirmed(answer: object, message: str) -> str:
    """Build the tool result for a confirmation that was not answered with a yes.

    A reply other than yes or no, such as "the JL-030 one", is passed to the model as a new request.

    :param answer: Value the graph was resumed with.
    :param message: What a plain "no" means for this action.
    :return: JSON result with status ``declined`` or ``not_confirmed``.
    """
    reply = str(answer).strip()
    if reply.lower() in {"no", "n"}:
        return json.dumps({"status": "declined", "message": message})
    return json.dumps(
        {
            "status": "not_confirmed",
            "message": "Nothing was changed. The traveler replied with something other than yes or no. Handle traveler_reply as their next request.",
            "traveler_reply": reply,
        }
    )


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

    cities = airport_cities(session)
    return [flight_to_dict(f, cities) for f in session.scalars(stmt).all()]


def list_bookings(
    session: Session, traveler_email: str, include_cancelled: bool = False
) -> list[dict[str, object]]:
    """List a traveler's bookings, with flight details and prices.

    :param session: Open SQLAlchemy session.
    :param traveler_email: Email address identifying the traveler.
    :param include_cancelled: When ``True``, also return cancelled bookings.
    :return: Bookings ordered by departure date. Empty list if there are none.
    """
    stmt = (
        select(Booking, Flight)
        .join(Flight, Booking.flight_id == Flight.id)
        .join(Traveler, Booking.traveler_id == Traveler.id)
        .where(Traveler.email == traveler_email)
        .order_by(Flight.departure_date, Flight.departure_time)
    )
    if not include_cancelled:
        stmt = stmt.where(Booking.status != CANCELLED)
    cities = airport_cities(session)
    return [
        {
            "booking_ref": booking.booking_ref,
            "status": booking.status,
            "cancelled_by": booking.cancelled_by,
            "booked_at": booking.booked_at,
            "flight_number": flight.flight_number,
            "airline": flight.airline,
            "origin": flight.origin,
            "origin_city": cities.get(flight.origin, flight.origin),
            "destination": flight.destination,
            "destination_city": cities.get(flight.destination, flight.destination),
            "departure_date": flight.departure_date,
            "departure_time": flight.departure_time,
            "arrival_time": format_arrival(flight.arrival_time),
            "price_usd": flight.price_usd,
        }
        for booking, flight in session.execute(stmt).all()
    ]


def airport_cities(session: Session) -> dict[str, str]:
    """Map every airport code to its city, so results and confirmations can name the cities.

    :param session: Open SQLAlchemy session.
    :return: Dictionary of airport code to city name, for example ``{"DEL": "Delhi"}``.
    """
    return dict(session.execute(select(Airport.code, Airport.city)).all())


def format_arrival(arrival_time: str) -> str:
    """Turn a stored arrival such as ``08:45+1`` into ``08:45 (next day)`` for readable replies.

    :param arrival_time: Arrival time as stored, with an optional ``+N`` day offset.
    :return: Time on the same day, or with ``(next day)`` or ``(N days later)`` when it lands later.
    """
    clock, _, offset = arrival_time.partition("+")
    if not offset or offset == "0":
        return clock
    if offset == "1":
        return f"{clock} (next day)"
    return f"{clock} ({offset} days later)"


def flight_to_dict(flight: Flight, cities: dict[str, str]) -> dict[str, object]:
    """Convert a ``Flight`` row into a plain dictionary for tool output and interrupts.

    :param flight: Flight ORM object.
    :param cities: Airport code to city name, from ``airport_cities``.
    :return: Dictionary with flight number, route with city names, schedule, price, and seats.
    """
    return {
        "flight_number": flight.flight_number,
        "airline": flight.airline,
        "origin": flight.origin,
        "origin_city": cities.get(flight.origin, flight.origin),
        "destination": flight.destination,
        "destination_city": cities.get(flight.destination, flight.destination),
        "departure_date": flight.departure_date,
        "departure_time": flight.departure_time,
        "arrival_time": format_arrival(flight.arrival_time),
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
                Booking.status == CONFIRMED,
            )
        )
        if existing is not None:
            return (
                flight,
                f"The traveler already has a confirmed booking on {flight.flight_number}.",
            )
    return flight, None


def _booking_result(
    booking: Booking, flight: Flight, cities: dict[str, str]
) -> dict[str, object]:
    """Build the result returned for a saved booking.

    :param booking: Saved ``Booking`` row.
    :param flight: ``Flight`` the booking is for.
    :param cities: Airport code to city name, from ``airport_cities``.
    :return: Dictionary with the booking reference, status, time, and flight details.
    """
    return {
        "booking_ref": booking.booking_ref,
        "booking_status": booking.status,
        "booked_at": booking.booked_at,
        "flight": flight_to_dict(flight, cities),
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
    return _booking_result(booking, flight, airport_cities(session))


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
    if flight is None:
        return None
    if traveler is None:
        # The first booking by a signed-up traveler creates their profile. A failed booking rolls it back.
        traveler = _new_traveler(traveler_email)
        session.add(traveler)
        session.flush()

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
        status=CONFIRMED,
        booked_at=_utc_now(),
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
    return _booking_result(booking, flight, airport_cities(session))


def check_changeable(
    session: Session, traveler_email: str, booking_ref: str
) -> tuple[Booking | None, Flight | None, str | None]:
    """Check, without changing any data, whether a traveler can cancel or change a booking.

    :param session: Open SQLAlchemy session.
    :param traveler_email: Traveler who must own the booking.
    :param booking_ref: Booking reference, for example ``TRV-8421``.
    :return: Tuple of the booking, its flight, and an error message (or ``None`` if it can change).
    """
    row = session.execute(
        select(Booking, Flight)
        .join(Flight, Booking.flight_id == Flight.id)
        .join(Traveler, Booking.traveler_id == Traveler.id)
        .where(
            Traveler.email == traveler_email,
            Booking.booking_ref == booking_ref.strip().upper(),
        )
    ).first()
    if row is None:
        return None, None, f"The traveler has no booking {booking_ref}."
    booking, flight = row
    if booking.status != CONFIRMED:
        return booking, flight, f"Booking {booking.booking_ref} is already cancelled."
    if flight.departure_date < date.today().isoformat():
        return booking, flight, f"{flight.flight_number} has already departed."
    return booking, flight, None


def _other_bookings_note(session: Session, booking: Booking, flight: Flight) -> str:
    """Name the traveler's other bookings to the same city, in case the agent picked the wrong one.

    :param session: Open SQLAlchemy session.
    :param booking: Booking about to be cancelled or changed.
    :param flight: Flight of that booking.
    :return: Sentence for a confirmation question with a leading space, or an empty string.
    """
    city = select(Airport.city).where(Airport.code == flight.destination)
    rows = session.execute(
        select(Booking.booking_ref, Flight.flight_number, Flight.departure_date)
        .join(Flight, Booking.flight_id == Flight.id)
        .join(Airport, Flight.destination == Airport.code)
        .where(
            Booking.traveler_id == booking.traveler_id,
            Booking.id != booking.id,
            Booking.status == CONFIRMED,
            Airport.city == city.scalar_subquery(),
        )
        .order_by(Flight.departure_date)
    ).all()
    if not rows:
        return ""
    others = ", ".join(f"{ref} ({number} on {day})" for ref, number, day in rows)
    return f" You also have {others} to the same city."


def find_change_by_request(
    session: Session, request_id: str
) -> dict[str, object] | None:
    """Find a cancellation or flight change saved for a given confirmation request.

    :param session: Open SQLAlchemy session.
    :param request_id: Identifier of the confirmation request (the tool call ID).
    :return: Booking reference and flights before and after, or ``None`` if nothing was saved.
    """
    change = session.scalar(
        select(BookingChange).where(BookingChange.request_id == request_id)
    )
    if change is None:
        return None
    result: dict[str, object] = {
        "booking_ref": session.get_one(Booking, change.booking_id).booking_ref,
        "changed_at": change.changed_at,
    }
    cities = airport_cities(session)
    old_flight = session.get_one(Flight, change.old_flight_id)
    if change.new_flight_id is None:
        return {**result, "flight": flight_to_dict(old_flight, cities)}
    new_flight = session.get_one(Flight, change.new_flight_id)
    return {
        **result,
        "old_flight": flight_to_dict(old_flight, cities),
        "new_flight": flight_to_dict(new_flight, cities),
        "price_difference_usd": new_flight.price_usd - old_flight.price_usd,
    }


def save_change(
    session: Session,
    booking: Booking,
    request_id: str,
    new_flight: Flight | None = None,
) -> dict[str, object] | None:
    """Cancel a booking, or move it to another flight, and update the seats in one transaction.

    :param session: Open SQLAlchemy session that loaded ``booking`` and ``new_flight``.
    :param booking: Booking that passed ``check_changeable``.
    :param request_id: Identifier of the confirmation request (the tool call ID).
    :param new_flight: Flight to move to, or ``None`` to cancel the booking.
    :return: The saved change, or ``None`` if the booking changed or the new flight sold out meanwhile.
    """
    booking_id, old_flight_id = booking.id, booking.flight_id
    new_flight_id = new_flight.id if new_flight is not None else None

    # Conditional updates: each succeeds only if the data is still as it was checked.
    booking_update = (
        update(Booking)
        .where(
            Booking.id == booking_id,
            Booking.flight_id == old_flight_id,
            Booking.status == CONFIRMED,
        )
        .execution_options(synchronize_session=False)
    )
    if new_flight_id is None:
        booking_update = booking_update.values(
            status=CANCELLED, cancelled_by=CANCELLED_BY_TRAVELER
        )
    else:
        booking_update = booking_update.values(flight_id=new_flight_id)
    if session.execute(booking_update).rowcount != 1:
        session.rollback()
        # A concurrent call may have saved this same request first. Return its result.
        return find_change_by_request(session, request_id)

    if new_flight_id is not None:
        taken = session.execute(
            update(Flight)
            .where(Flight.id == new_flight_id, Flight.seats_available > 0)
            .values(seats_available=Flight.seats_available - 1)
            .execution_options(synchronize_session=False)
        )
        if taken.rowcount != 1:
            session.rollback()
            return None

    session.execute(
        update(Flight)
        .where(Flight.id == old_flight_id)
        .values(seats_available=Flight.seats_available + 1)
        .execution_options(synchronize_session=False)
    )
    session.add(
        BookingChange(
            booking_id=booking_id,
            old_flight_id=old_flight_id,
            new_flight_id=new_flight_id,
            changed_at=_utc_now(),
            request_id=request_id,
        )
    )
    session.commit()
    return find_change_by_request(session, request_id)


def _describe(flight: Flight, cities: dict[str, str]) -> str:
    """Describe a flight in one line for a confirmation question.

    :param flight: Flight to describe.
    :param cities: Airport code to city name, from ``airport_cities``.
    :return: Airline, number, route with city names, and departure.
    """
    origin_city = cities.get(flight.origin, flight.origin)
    destination_city = cities.get(flight.destination, flight.destination)
    return (
        f"{flight.airline} {flight.flight_number} from {origin_city} ({flight.origin}) "
        f"to {destination_city} ({flight.destination}) "
        f"on {flight.departure_date} at {flight.departure_time}"
    )


def _describe_price_change(difference: int) -> str:
    """Describe the price difference between two flights.

    :param difference: New price minus old price, in US dollars.
    :return: Short sentence for a confirmation question.
    """
    if difference == 0:
        return "The price is the same."
    return f"The new flight costs ${abs(difference)} {'more' if difference > 0 else 'less'}."


def make_tools(engine: Engine, traveler_email: str) -> list[BaseTool]:
    """Build the agent's tools bound to one database engine and one traveler.

    The traveler is fixed here rather than chosen by the model, so the model cannot read, book, or change bookings for another traveler.

    :param engine: SQLAlchemy engine for the bookings database.
    :param traveler_email: Email address of the traveler the agent is serving.
    :return: The ``search_flights``, ``list_my_bookings``, ``book_flight``, ``cancel_booking``, and
        ``modify_booking`` tools.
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
    def list_my_bookings_tool(include_cancelled: bool = False) -> str:
        """List the current traveler's active bookings with flight details and prices.

        :param include_cancelled: Set to true only when the traveler asks about cancelled or past bookings.
        :return: JSON list of the traveler's bookings (empty list if none).
        """
        with Session(engine) as session:
            rows = list_bookings(session, traveler_email, include_cancelled)
        return json.dumps(rows)

    @tool("book_flight")
    def book_flight_tool(
        flight_number: str, tool_call_id: Annotated[str, InjectedToolCallId]
    ) -> str:
        """Book a flight for the current traveler. The traveler must confirm before the booking is saved.

        Use a flight_number returned by search_flights. Only call this when the traveler asks to book.

        :param flight_number: Flight number to book, for example "SQ-403".
        :param tool_call_id: Identifier of this call, set by the framework. Makes a retried confirmation safe.
        :return: JSON result with status "booked", "declined", "not_confirmed", or "error".
        """
        with Session(engine) as session:
            # A confirmation that already saved a booking (for example, before a failed checkpoint save) is returned as-is.
            saved = find_booking_by_request(session, tool_call_id)
            if saved is not None:
                return json.dumps({"status": "booked", **saved})
            flight, problem = check_bookable(session, traveler_email, flight_number)
            if problem is not None:
                return json.dumps({"status": "error", "message": problem})
            cities = airport_cities(session)
            details = flight_to_dict(flight, cities)

        # Pauses the graph here. The CLI shows the question and resumes with the traveler's answer.
        answer = interrupt(
            {
                "action": "confirm_booking",
                "message": (
                    f"Book {details['airline']} {details['flight_number']} from {details['origin_city']} "
                    f"({details['origin']}) to {details['destination_city']} ({details['destination']}) "
                    f"on {details['departure_date']} at {details['departure_time']} "
                    f"for ${details['price_usd']}? Reply yes or no."
                ),
                "flight": details,
            }
        )
        if not _is_yes(answer):
            return _not_confirmed(answer, "The traveler declined the booking.")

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

    @tool("cancel_booking")
    def cancel_booking_tool(
        booking_ref: str, tool_call_id: Annotated[str, InjectedToolCallId]
    ) -> str:
        """Cancel one of the current traveler's bookings. The traveler must confirm before it is cancelled.

        Use a booking_ref returned by list_my_bookings. This does not issue a refund.

        :param booking_ref: Booking to cancel, for example "TRV-8421".
        :param tool_call_id: Identifier of this call, set by the framework. Makes a retried confirmation safe.
        :return: JSON result with status "cancelled", "declined", "not_confirmed", or "error".
        """
        with Session(engine) as session:
            saved = find_change_by_request(session, tool_call_id)
            if saved is not None:
                return json.dumps({"status": "cancelled", **saved})
            booking, flight, problem = check_changeable(
                session, traveler_email, booking_ref
            )
            if problem is not None:
                return json.dumps({"status": "error", "message": problem})

            others = _other_bookings_note(session, booking, flight)
            cities = airport_cities(session)
            answer = interrupt(
                {
                    "action": "confirm_cancellation",
                    "message": (
                        f"Cancel booking {booking.booking_ref}, {_describe(flight, cities)}? "
                        f"This does not issue a refund.{others} Reply yes or no."
                    ),
                }
            )
            if not _is_yes(answer):
                return _not_confirmed(answer, "The traveler kept the booking.")
            change = save_change(session, booking, tool_call_id)
        if change is None:
            return json.dumps(
                {
                    "status": "error",
                    "message": "The booking changed before it could be cancelled.",
                }
            )
        return json.dumps({"status": "cancelled", **change})

    @tool("modify_booking")
    def modify_booking_tool(
        booking_ref: str,
        new_flight_number: str,
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> str:
        """Move one of the current traveler's bookings to another flight. The traveler must confirm first.

        Use a booking_ref returned by list_my_bookings and a flight number returned by search_flights.

        :param booking_ref: Booking to change, for example "TRV-8421".
        :param new_flight_number: Flight to move the booking to, for example "AI-306".
        :param tool_call_id: Identifier of this call, set by the framework. Makes a retried confirmation safe.
        :return: JSON result with status "modified", "declined", "not_confirmed", or "error".
        """
        with Session(engine) as session:
            saved = find_change_by_request(session, tool_call_id)
            if saved is not None:
                return json.dumps({"status": "modified", **saved})
            booking, flight, problem = check_changeable(
                session, traveler_email, booking_ref
            )
            if problem is None:
                new_flight, problem = check_bookable(
                    session, traveler_email, new_flight_number
                )
            if problem is not None:
                return json.dumps({"status": "error", "message": problem})

            price_change = _describe_price_change(
                new_flight.price_usd - flight.price_usd
            )
            others = _other_bookings_note(session, booking, flight)
            cities = airport_cities(session)
            answer = interrupt(
                {
                    "action": "confirm_change",
                    "message": (
                        f"Change booking {booking.booking_ref} from {_describe(flight, cities)}, "
                        f"to {_describe(new_flight, cities)}? {price_change}{others} Reply yes or no."
                    ),
                }
            )
            if not _is_yes(answer):
                return _not_confirmed(answer, "The traveler kept the original flight.")
            change = save_change(session, booking, tool_call_id, new_flight)
        if change is None:
            return json.dumps(
                {
                    "status": "error",
                    "message": "The booking changed or the new flight sold out before it was saved.",
                }
            )
        return json.dumps({"status": "modified", **change})

    return [
        search_flights_tool,
        list_my_bookings_tool,
        book_flight_tool,
        cancel_booking_tool,
        modify_booking_tool,
    ]
