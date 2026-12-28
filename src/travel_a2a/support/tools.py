"""LangChain tools for the Support Agent: past-case search, A2A bookings lookup, and validated credits and refunds."""

import asyncio
import json
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import httpx
from a2a.client.card_resolver import A2ACardResolver
from a2a.client.errors import A2AError
from langchain_core.tools import BaseTool, InjectedToolCallId, tool
from langgraph.types import interrupt
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from travel_a2a.host.delegate import AgentReply, send_to_agent
from travel_a2a.support.db import SupportAction, SupportCase, search_cases

BOOKINGS_URL: str = "http://127.0.0.1:9001"
BOOKINGS_LOOKUP_PROMPT: str = (
    "List all of my bookings, including cancelled ones, with their prices."
)
COMPLETED_STATE: str = "TASK_STATE_COMPLETED"
DOLLAR_AMOUNT_PATTERN: re.Pattern[str] = re.compile(r"\$(\d+)")
CANCELLED_STATUS: str = "CANCELLED"
BY_TRAVELER: str = "traveler"
BY_AIRLINE: str = "airline"
CANCELLATION_REFUND_CATEGORY: str = "cancellation_refund"
CREDIT_VALIDITY_DAYS: int = 365

# Called with (step, target_agent_name, skill_id) around an A2A hop to another specialist.
HopCallback = Callable[[str, str, str], None]


def _is_yes(answer: object) -> bool:
    """Tell whether the traveler's answer to a confirmation is a yes.

    :param answer: Value the graph was resumed with.
    :return: True for ``yes`` or ``y`` in any case. Anything else counts as no.
    """
    return str(answer).strip().lower() in {"yes", "y"}


def _not_confirmed(answer: object, message: str) -> str:
    """Build the tool result for a confirmation that was not answered with a yes.

    A reply other than yes or no is passed to the model as the traveler's next request.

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
            "message": "Nothing was recorded. The traveler replied with something other than yes or no. Handle traveler_reply as their next request.",
            "traveler_reply": reply,
        }
    )


def find_case(session: Session, case_ref: str) -> SupportCase | None:
    """Return the stored support case row for a case reference.

    :param session: Open SQLAlchemy session.
    :param case_ref: Case reference such as ``SUP-1002``.
    :return: Matching ``SupportCase`` row, or None if the case does not exist.
    """
    return session.scalar(select(SupportCase).where(SupportCase.case_ref == case_ref))


def case_resolution(session: Session, case_ref: str) -> str | None:
    """Return the stored resolution text for a case.

    :param session: Open SQLAlchemy session.
    :param case_ref: Case reference such as ``SUP-1002``.
    :return: Resolution text, or None if the case does not exist.
    """
    return session.scalar(
        select(SupportCase.resolution).where(SupportCase.case_ref == case_ref)
    )


def case_cancellation_fee(session: Session, case_ref: str) -> int | None:
    """Return the cancellation fee stored for a non-refundable fare case.

    :param session: Open SQLAlchemy session.
    :param case_ref: Case reference such as ``SUP-1005``.
    :return: Fee in whole US dollars, or None when the case has no fee.
    """
    return session.scalar(
        select(SupportCase.cancellation_fee_usd).where(SupportCase.case_ref == case_ref)
    )


def case_amounts(resolution: str) -> set[int]:
    """Collect the whole-dollar amounts written in a case resolution, such as ``$200``.

    :param resolution: Resolution text of the matched case.
    :return: Set of whole-dollar amounts found.
    """
    return {int(value) for value in DOLLAR_AMOUNT_PATTERN.findall(resolution)}


def _has_cancelled_booking(
    bookings: list[dict[str, Any]], cancelled_by: str, price_usd: int
) -> bool:
    """Tell whether the traveler has a booking at this price that was cancelled by the given side.

    :param bookings: Booking rows from the Bookings Agent.
    :param cancelled_by: ``traveler`` or ``airline``.
    :param price_usd: Price paid for the booking.
    :return: True when a booking matches.
    """
    return any(
        row["status"] == CANCELLED_STATUS
        and row.get("cancelled_by") == cancelled_by
        and row["price_usd"] == price_usd
        for row in bookings
    )


def _booking_rows(reply: AgentReply) -> list[dict[str, Any]]:
    """Read the booking rows attached to a Bookings reply.

    Only the attached data is used. The reply text is written by a model, so its prices are not trusted.

    :param reply: Reply from the Bookings Agent.
    :return: Booking rows with whole-dollar prices. Empty list if the traveler has none.
    :raises ValueError: If the lookup did not complete or has no booking data.
    """
    if reply.state == COMPLETED_STATE:
        for data in reply.data:
            if isinstance(data, dict) and "bookings" in data:
                # A2A data parts carry every number as a float.
                return [
                    {**row, "price_usd": int(row["price_usd"])}
                    for row in data["bookings"]
                ]
    raise ValueError("The Bookings Agent did not return booking details.")


async def _fetch_bookings_async(
    traveler_email: str,
    on_hop: HopCallback | None = None,
) -> list[dict[str, Any]]:
    """Fetch the traveler's bookings from the Bookings Agent over A2A.

    :param traveler_email: Traveler email forwarded in A2A request metadata.
    :param on_hop: Optional callback notified before and after the A2A call.
    :return: Booking rows, including cancelled bookings.
    :raises ValueError: If the reply has no booking data.
    :raises a2a.client.errors.A2AError: If the agent card or message call fails.
    :raises httpx.HTTPError: If the Bookings server cannot be reached.
    """
    async with httpx.AsyncClient(timeout=30.0) as http_client:
        card = await A2ACardResolver(http_client, BOOKINGS_URL).get_agent_card()
    if on_hop is not None:
        on_hop("hop_sent", card.name, "list_my_bookings")
    try:
        reply = await send_to_agent(
            card,
            BOOKINGS_LOOKUP_PROMPT,
            traveler_email,
            context_id=str(uuid.uuid4()),
        )
    finally:
        if on_hop is not None:
            on_hop("hop_received", card.name, "list_my_bookings")
    return _booking_rows(reply)


def fetch_bookings_over_a2a(
    traveler_email: str,
    on_hop: HopCallback | None = None,
) -> list[dict[str, Any]]:
    """Synchronously fetch the traveler's bookings from the Bookings Agent over A2A.

    :param traveler_email: Traveler email forwarded in A2A request metadata.
    :param on_hop: Optional callback notified before and after the A2A call.
    :return: Booking rows, including cancelled bookings.
    """
    return asyncio.run(_fetch_bookings_async(traveler_email, on_hop=on_hop))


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
        "expires_at": action.expires_at,
    }


def find_action_by_request(
    session: Session, request_id: str
) -> dict[str, object] | None:
    """Find an action saved for a given tool call, so a retried call returns it.

    :param session: Open SQLAlchemy session.
    :param request_id: Tool call ID that recorded the action.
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
    expires_at: str | None = None,
) -> dict[str, object]:
    """Save a validated credit or refund. Saving the same ``request_id`` twice returns the first row.

    :param engine: SQLAlchemy engine for the support database.
    :param traveler_email: Traveler the action is for.
    :param case_ref: Case the action resolves.
    :param action_type: ``credit`` or ``refund``.
    :param amount_usd: Amount in US dollars.
    :param reason: Short reason shown to the traveler and stored with the action.
    :param request_id: Tool call ID, unique per action.
    :param expires_at: Expiry time for a credit, or None for a refund.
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
                created_at=datetime.now(UTC).isoformat(timespec="seconds"),
                request_id=request_id,
                expires_at=expires_at,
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
    support_engine: Engine,
    traveler_email: str,
    on_hop: HopCallback | None = None,
) -> list[BaseTool]:
    """Build the Support Agent's tools bound to the support database and one traveler.

    The traveler is fixed here rather than chosen by the model, so the model cannot act for another traveler.
    Booking details are fetched from the Bookings Agent over A2A (read-only, one hop).

    :param support_engine: SQLAlchemy engine for the support database.
    :param traveler_email: Email address of the traveler the agent is serving.
    :param on_hop: Optional callback notified around the A2A call to Bookings.
    :return: The ``search_past_cases``, ``list_my_bookings``, ``issue_credit``, and ``issue_refund`` tools.
    """
    # Cache the Bookings reply for this request so listing and validating a refund make one A2A hop.
    cached_bookings: list[dict[str, Any]] | None = None

    def _get_bookings() -> tuple[list[dict[str, Any]], str | None]:
        """Fetch the traveler's bookings over A2A, or reuse the ones already fetched.

        :return: Booking rows and an error message, or None if the lookup worked.
        """
        nonlocal cached_bookings
        if cached_bookings is None:
            try:
                cached_bookings = fetch_bookings_over_a2a(traveler_email, on_hop=on_hop)
            except ValueError as error:
                return [], str(error)
            except (A2AError, httpx.HTTPError, OSError):
                return [], (
                    "Could not reach the Bookings Agent to verify your bookings."
                )
        return cached_bookings, None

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
                    "cancellation_fee_usd": match.cancellation_fee_usd,
                }
                for match in matches
            ]
        )

    @tool("list_my_bookings")
    def list_my_bookings_tool() -> str:
        """Ask the Bookings Agent for the current traveler's bookings, flight numbers, and prices paid.

        :return: JSON object with the bookings details or an error message if Bookings is unavailable.
        """
        bookings, error = _get_bookings()
        if error is not None:
            return json.dumps({"status": "error", "message": error})
        return json.dumps({"status": "ok", "bookings": bookings})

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
            case = find_case(session, case_ref)
            earlier = (
                find_action_for_case(session, traveler_email, case_ref)
                if case is not None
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
        if case is None:
            return json.dumps(
                {
                    "status": "error",
                    "message": "Unknown case_ref. Use a case_ref returned by search_past_cases.",
                }
            )

        if case.resolution_type != action_type:
            return json.dumps(
                {
                    "status": "error",
                    "message": f"This case is resolved with a {case.resolution_type}, not a {action_type}.",
                }
            )

        resolution = case.resolution
        fee = case.cancellation_fee_usd

        if fee is not None:
            # A non-refundable fare: the credit is the price of a booking the traveler has cancelled, minus the fee.
            bookings, error = _get_bookings()
            if error is not None:
                return json.dumps({"status": "error", "message": error})
            if not _has_cancelled_booking(bookings, BY_TRAVELER, amount_usd + fee):
                return json.dumps(
                    {
                        "status": "error",
                        "message": (
                            "This case is a non-refundable fare. The amount must be the price of a booking the "
                            f"traveler cancelled, minus the ${fee} cancellation fee. If the booking is still confirmed, "
                            "ask the traveler to cancel it first. If the airline cancelled it, a full refund applies instead."
                        ),
                    }
                )
        elif case.category == CANCELLATION_REFUND_CATEGORY:
            bookings, error = _get_bookings()
            if error is not None:
                return json.dumps({"status": "error", "message": error})
            if not _has_cancelled_booking(bookings, BY_AIRLINE, amount_usd):
                return json.dumps(
                    {
                        "status": "error",
                        "message": (
                            "A full refund needs a booking at this price that the airline cancelled, and the traveler "
                            "has none. A booking the traveler cancelled can only get a travel credit minus the "
                            "cancellation fee. Do not suggest cancelling a confirmed booking to get a refund."
                        ),
                    }
                )
        elif amount_usd not in case_amounts(resolution):
            bookings, error = _get_bookings()
            if error is not None:
                return json.dumps({"status": "error", "message": error})
            if amount_usd not in {row["price_usd"] for row in bookings}:
                return json.dumps(
                    {
                        "status": "error",
                        "message": (
                            "amount_usd must equal a price from the traveler's bookings (list_my_bookings) "
                            "or a dollar amount stated in the matched case. Use one of those."
                        ),
                    }
                )

        if action_type == "credit":
            prompt = (
                f"Issue a ${amount_usd} travel credit (valid for 1 year)? "
                f"Reason: {reason.rstrip('.')}. Reply yes or no."
            )
            decline_message = "The traveler declined the travel credit."
        else:
            prompt = (
                f"Issue a ${amount_usd} refund? "
                f"Reason: {reason.rstrip('.')}. Reply yes or no."
            )
            decline_message = "The traveler declined the refund."

        answer = interrupt(
            {
                "action": f"confirm_{action_type}",
                "message": prompt,
                "case_ref": case_ref,
                "amount_usd": amount_usd,
            }
        )
        if not _is_yes(answer):
            return _not_confirmed(answer, decline_message)

        expires_at = (
            (datetime.now(UTC) + timedelta(days=CREDIT_VALIDITY_DAYS)).isoformat(
                timespec="seconds"
            )
            if action_type == "credit"
            else None
        )
        action = record_action(
            support_engine,
            traveler_email,
            case_ref,
            action_type,
            amount_usd,
            reason,
            tool_call_id,
            expires_at=expires_at,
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
