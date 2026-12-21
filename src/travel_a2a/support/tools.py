"""LangChain tools for the Support Agent: past-case search, the traveler's bookings, and confirmed credits and refunds."""

import json
import re
from datetime import datetime, timezone
from typing import Annotated

from langchain_core.tools import BaseTool, InjectedToolCallId, tool
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from travel_a2a.bookings.db import Booking, Flight, Traveler
from travel_a2a.support.db import SupportAction, SupportCase, search_cases

ACTION_TYPES: frozenset[str] = frozenset({"credit", "refund"})
DOLLAR_AMOUNT_PATTERN: re.Pattern[str] = re.compile(r"\$(\d+)")


def case_resolution(session: Session, case_ref: str) -> str | None:
    """Return the stored resolution text for a case.

    :param session: Open SQLAlchemy session.
    :param case_ref: Case reference such as ``SUP-1002``.
    :return: Resolution text, or None if the case does not exist.
    """
    return session.scalar(
        select(SupportCase.resolution).where(SupportCase.case_ref == case_ref)
    )


def traveler_bookings(session: Session, traveler_email: str) -> list[dict[str, object]]:
    """List a traveler's bookings with the price paid for each flight.

    :param session: Open SQLAlchemy session on ``bookings.db``.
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
            "flight_number": flight.flight_number,
            "airline": flight.airline,
            "origin": flight.origin,
            "destination": flight.destination,
            "departure_date": flight.departure_date,
            "price_usd": flight.price_usd,
        }
        for booking, flight in session.execute(stmt).all()
    ]


def allowed_amounts(resolution: str, bookings: list[dict[str, object]]) -> set[int]:
    """Collect the dollar amounts a credit or refund may use.

    An amount is allowed if it is the price of one of the traveler's bookings, or a dollar amount
    written in the matched case's resolution.

    :param resolution: Resolution text of the matched case.
    :param bookings: Rows from ``traveler_bookings``.
    :return: Set of allowed whole-dollar amounts.
    """
    amounts = {int(row["price_usd"]) for row in bookings}  # type: ignore[call-overload]
    amounts.update(int(value) for value in DOLLAR_AMOUNT_PATTERN.findall(resolution))
    return amounts


def find_action_for_case(
    session: Session, traveler_email: str, case_ref: str
) -> dict[str, object] | None:
    """Find a credit or refund already recorded for this traveler and case.

    :param session: Open SQLAlchemy session.
    :param traveler_email: Traveler the action is for.
    :param case_ref: Case reference such as ``SUP-1002``.
    :return: The earlier action as a dictionary, or None.
    """
    action = session.scalar(
        select(SupportAction)
        .where(SupportAction.traveler_email == traveler_email)
        .where(SupportAction.case_ref == case_ref)
        .order_by(SupportAction.id)
    )
    return _action_to_dict(action) if action is not None else None


def _action_to_dict(action: SupportAction) -> dict[str, object]:
    """Convert a ``SupportAction`` row into a plain dictionary for tool output.

    :param action: Saved action row.
    :return: Dictionary with the action reference, case, type, amount, and time.
    """
    return {
        "action_ref": f"SUPACT-{action.id:04d}",
        "case_ref": action.case_ref,
        "action_type": action.action_type,
        "amount_usd": action.amount_usd,
        "created_at": action.created_at,
    }


def find_action_by_request(
    session: Session, request_id: str
) -> dict[str, object] | None:
    """Find an action saved for a given tool call, so a retried confirmation returns it.

    :param session: Open SQLAlchemy session.
    :param request_id: Tool call ID that made the original confirmation.
    :return: The saved action as a dictionary, or None.
    """
    action = session.scalar(
        select(SupportAction).where(SupportAction.request_id == request_id)
    )
    return _action_to_dict(action) if action is not None else None


def record_action(
    engine: Engine,
    traveler_email: str,
    case_ref: str,
    action_type: str,
    amount_usd: int,
    reason: str,
    request_id: str,
) -> dict[str, object]:
    """Save a confirmed credit or refund. Saving the same ``request_id`` twice returns the first row.

    :param engine: SQLAlchemy engine for the support database.
    :param traveler_email: Traveler the action is for.
    :param case_ref: Case the action resolves.
    :param action_type: ``credit`` or ``refund``.
    :param amount_usd: Amount in US dollars.
    :param reason: Short reason shown to the traveler and stored with the action.
    :param request_id: Tool call ID, unique per confirmation.
    :return: The saved action as a dictionary.
    :raises IntegrityError: If the insert fails for a reason other than a repeated ``request_id``.
    """
    with Session(engine) as session:
        saved = find_action_by_request(session, request_id)
        if saved is not None:
            return saved

    try:
        with Session(engine) as session:
            action = SupportAction(
                case_ref=case_ref,
                traveler_email=traveler_email,
                action_type=action_type,
                amount_usd=amount_usd,
                reason=reason,
                status="confirmed",
                created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                request_id=request_id,
            )
            session.add(action)
            session.commit()
            return _action_to_dict(action)
    except IntegrityError:
        with Session(engine) as session:
            saved = find_action_by_request(session, request_id)
            if saved is None:
                raise
            return saved


def make_tools(
    support_engine: Engine, bookings_engine: Engine, traveler_email: str
) -> list[BaseTool]:
    """Build the Support Agent's tools bound to two database engines and one traveler.

    The traveler is fixed here rather than chosen by the model, so the model cannot act for another traveler.

    :param support_engine: SQLAlchemy engine for ``support.db``.
    :param bookings_engine: SQLAlchemy engine for ``bookings.db`` (read-only use).
    :param traveler_email: Email address of the traveler the agent is serving.
    :return: The ``search_past_cases``, ``list_my_bookings``, ``issue_credit``, and ``issue_refund`` tools.
    """

    @tool("search_past_cases")
    def search_past_cases_tool(query: str) -> str:
        """Search resolved support cases that are similar in meaning to the traveler's problem.

        Use a short description of the problem, in the traveler's own words.

        :param query: The traveler's problem in plain language.
        :return: JSON list of the closest cases with case_ref, title, resolution, resolution_type, and distance.
        """
        matches = search_cases(query, limit=3, engine=support_engine)
        return json.dumps(
            [
                {
                    "case_ref": match.case_ref,
                    "title": match.title,
                    "resolution": match.resolution,
                    "resolution_type": match.resolution_type,
                    "distance": round(match.distance, 4),
                }
                for match in matches
            ]
        )

    @tool("list_my_bookings")
    def list_my_bookings_tool() -> str:
        """List the current traveler's bookings, with flight numbers and prices paid.

        :return: JSON list of the traveler's bookings (empty list if none).
        """
        with Session(bookings_engine) as session:
            rows = traveler_bookings(session, traveler_email)
        return json.dumps(rows)

    def _record_support_action(
        action_type: str,
        case_ref: str,
        amount_usd: int,
        reason: str,
        tool_call_id: str,
    ) -> str:
        """Validate a credit or refund and record it.

        :param action_type: ``credit`` or ``refund``.
        :param case_ref: Case the action resolves. Must exist in the support database.
        :param amount_usd: Amount in US dollars. Must be positive and match a booking price or case amount.
        :param reason: Short reason for the action.
        :param tool_call_id: Tool call ID used to make a retried call safe.
        :return: JSON result with status ``recorded`` or ``error``.
        """
        if amount_usd <= 0:
            return json.dumps(
                {"status": "error", "message": "amount_usd must be positive."}
            )

        with Session(support_engine) as session:
            saved = find_action_by_request(session, tool_call_id)
            if saved is not None:
                return json.dumps({"status": "recorded", "action": saved})
            resolution = case_resolution(session, case_ref)
            earlier = (
                find_action_for_case(session, traveler_email, case_ref)
                if resolution is not None
                else None
            )
        if earlier is not None:
            return json.dumps(
                {
                    "status": "error",
                    "message": "A credit or refund has already been recorded for this traveler and case.",
                    "action": earlier,
                }
            )
        if resolution is None:
            return json.dumps(
                {
                    "status": "error",
                    "message": "Unknown case_ref. Use a case_ref returned by search_past_cases.",
                }
            )

        with Session(bookings_engine) as session:
            bookings = traveler_bookings(session, traveler_email)
        if amount_usd not in allowed_amounts(resolution, bookings):
            return json.dumps(
                {
                    "status": "error",
                    "message": (
                        "amount_usd must equal a price from the traveler's bookings (list_my_bookings) "
                        "or a dollar amount stated in the matched case. Use one of those."
                    ),
                }
            )

        action = record_action(
            support_engine,
            traveler_email,
            case_ref,
            action_type,
            amount_usd,
            reason,
            tool_call_id,
        )
        return json.dumps({"status": "recorded", "action": action})

    @tool("issue_credit")
    def issue_credit_tool(
        case_ref: str,
        amount_usd: int,
        reason: str,
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> str:
        """Issue a travel credit for the traveler.

        Use a case_ref returned by search_past_cases and an amount taken from a matched case or from the traveler's bookings.

        :param case_ref: Case the credit resolves, for example "SUP-1001".
        :param amount_usd: Credit amount in US dollars.
        :param reason: Short reason for the credit.
        :param tool_call_id: Identifier of this call, set by the framework.
        :return: JSON result with status "recorded" or "error".
        """
        return _record_support_action(
            "credit", case_ref, amount_usd, reason, tool_call_id
        )

    @tool("issue_refund")
    def issue_refund_tool(
        case_ref: str,
        amount_usd: int,
        reason: str,
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> str:
        """Issue a refund for the traveler.

        Use a case_ref returned by search_past_cases and an amount taken from a matched case or from the traveler's bookings.

        :param case_ref: Case the refund resolves, for example "SUP-1002".
        :param amount_usd: Refund amount in US dollars.
        :param reason: Short reason for the refund.
        :param tool_call_id: Identifier of this call, set by the framework.
        :return: JSON result with status "recorded" or "error".
        """
        return _record_support_action(
            "refund", case_ref, amount_usd, reason, tool_call_id
        )

    return [
        search_past_cases_tool,
        list_my_bookings_tool,
        issue_credit_tool,
        issue_refund_tool,
    ]
