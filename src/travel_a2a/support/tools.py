"""LangChain tools for the Support Agent: past-case search, A2A bookings lookup, and validated credits and refunds."""

import asyncio
import json
import os
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

import httpx
from a2a.client.card_resolver import A2ACardResolver
from a2a.client.errors import A2AError
from langchain_core.tools import BaseTool, InjectedToolCallId, tool
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from travel_a2a.host.delegate import send_to_agent
from travel_a2a.support.db import SupportAction, SupportCase, search_cases

DEFAULT_BOOKINGS_URL: str = "http://127.0.0.1:9001"
BOOKINGS_URL_ENV: str = "BOOKINGS_AGENT_URL"
BOOKINGS_LOOKUP_PROMPT: str = (
    "List all of my bookings, including cancelled ones, with booking reference, "
    "flight number, route, departure date, status, and price in USD (for example $650)."
)
DOLLAR_AMOUNT_PATTERN: re.Pattern[str] = re.compile(
    r"\$(\d[\d,]*)|\b(\d[\d,]*)\s*USD\b", re.IGNORECASE
)

# Called with (step, target_agent_name, skill_id) around an A2A hop to another specialist.
HopCallback = Callable[[str, str, str], None]


def case_resolution(session: Session, case_ref: str) -> str | None:
    """Return the stored resolution text for a case.

    :param session: Open SQLAlchemy session.
    :param case_ref: Case reference such as ``SUP-1002``.
    :return: Resolution text, or None if the case does not exist.
    """
    return session.scalar(
        select(SupportCase.resolution).where(SupportCase.case_ref == case_ref)
    )


def _extract_amounts(text: str) -> set[int]:
    """Extract whole-dollar amounts such as ``$650`` or ``650 USD`` from text.

    :param text: Resolution or bookings reply text.
    :return: Set of whole-dollar amounts found.
    """
    amounts: set[int] = set()
    for dollar, usd in DOLLAR_AMOUNT_PATTERN.findall(text):
        raw = (dollar or usd).replace(",", "")
        if raw.isdigit():
            amounts.add(int(raw))
    return amounts


def allowed_amounts(resolution: str, bookings_text: str) -> set[int]:
    """Collect the dollar amounts a credit or refund may use.

    An amount is allowed if it appears as a price in the traveler's bookings reply from
    the Travel & Bookings Agent, or as a dollar amount in the matched case's resolution.

    :param resolution: Resolution text of the matched case.
    :param bookings_text: Reply text from the Travel & Bookings Agent (may be empty).
    :return: Set of allowed whole-dollar amounts.
    """
    return _extract_amounts(resolution) | _extract_amounts(bookings_text)


async def _fetch_bookings_async(
    traveler_email: str,
    bookings_url: str,
    on_hop: HopCallback | None = None,
) -> str:
    """Fetch the traveler's bookings from the Travel & Bookings Agent over A2A.

    :param traveler_email: Traveler email forwarded in A2A request metadata.
    :param bookings_url: Base URL of the Travel & Bookings A2A server.
    :param on_hop: Optional callback notified before and after the A2A call.
    :return: Reply text from the Travel & Bookings Agent.
    :raises a2a.client.errors.A2AError: If the agent card or message call fails.
    :raises httpx.HTTPError: If the Bookings server cannot be reached.
    """
    async with httpx.AsyncClient(timeout=30.0) as http_client:
        card = await A2ACardResolver(http_client, bookings_url).get_agent_card()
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
    return reply.text


def fetch_bookings_over_a2a(
    traveler_email: str,
    bookings_url: str | None = None,
    on_hop: HopCallback | None = None,
) -> str:
    """Synchronously fetch the traveler's bookings from the Bookings Agent over A2A.

    :param traveler_email: Traveler email forwarded in A2A request metadata.
    :param bookings_url: Base URL of the Bookings A2A server. Defaults to ``BOOKINGS_AGENT_URL`` or port 9001.
    :param on_hop: Optional callback notified before and after the A2A call.
    :return: Reply text from the Travel & Bookings Agent.
    """
    url = bookings_url or os.environ.get(BOOKINGS_URL_ENV, DEFAULT_BOOKINGS_URL)
    return asyncio.run(_fetch_bookings_async(traveler_email, url, on_hop=on_hop))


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
) -> dict[str, object]:
    """Save a validated credit or refund. Saving the same ``request_id`` twice returns the first row.

    :param engine: SQLAlchemy engine for the support database.
    :param traveler_email: Traveler the action is for.
    :param case_ref: Case the action resolves.
    :param action_type: ``credit`` or ``refund``.
    :param amount_usd: Amount in US dollars.
    :param reason: Short reason shown to the traveler and stored with the action.
    :param request_id: Tool call ID, unique per action.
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
    bookings_url: str | None = None,
    on_hop: HopCallback | None = None,
) -> list[BaseTool]:
    """Build the Support Agent's tools bound to the support database and one traveler.

    The traveler is fixed here rather than chosen by the model, so the model cannot act for another traveler.
    Booking details are fetched from the Travel & Bookings Agent over A2A (read-only, one hop).

    :param support_engine: SQLAlchemy engine for ``support.db``.
    :param traveler_email: Email address of the traveler the agent is serving.
    :param bookings_url: Optional URL of the Travel & Bookings A2A server.
    :param on_hop: Optional callback notified around the A2A call to Bookings.
    :return: The ``search_past_cases``, ``list_my_bookings``, ``issue_credit``, and ``issue_refund`` tools.
    """
    # Cache the Bookings reply for this request so listing and validating a refund make one A2A hop.
    cached_bookings_text: str | None = None

    def _get_bookings_text() -> tuple[str | None, str | None]:
        """Return ``(bookings_text, error_message)`` from the Bookings Agent over A2A."""
        nonlocal cached_bookings_text
        if cached_bookings_text is not None:
            return cached_bookings_text, None
        try:
            cached_bookings_text = fetch_bookings_over_a2a(
                traveler_email, bookings_url=bookings_url, on_hop=on_hop
            )
            return cached_bookings_text, None
        except (A2AError, httpx.HTTPError, OSError):
            return None, (
                "Could not reach the Travel & Bookings Agent to verify your bookings."
            )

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
        """Ask the Travel & Bookings Agent for the current traveler's bookings, flight numbers, and prices paid.

        :return: JSON object with the bookings details or an error message if Bookings is unavailable.
        """
        bookings_text, error = _get_bookings_text()
        if error is not None:
            return json.dumps({"status": "error", "message": error})
        return json.dumps({"status": "ok", "bookings": bookings_text})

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

        if amount_usd not in _extract_amounts(resolution):
            bookings_text, error = _get_bookings_text()
            if error is not None:
                return json.dumps({"status": "error", "message": error})
            if amount_usd not in allowed_amounts(resolution, bookings_text or ""):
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
