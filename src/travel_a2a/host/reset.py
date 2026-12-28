"""Token-protected routes that reset and re-seed the demo data.

``/reset`` clears bookings and support and keeps accounts. ``/reset/all`` also clears every account
and recreates the demo travelers from their passwords in the environment.
"""

import asyncio
import hmac
import logging
import os

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from travel_a2a.bookings.db import init_and_seed as init_bookings
from travel_a2a.database import using_postgres
from travel_a2a.host.accounts import (
    check_demo_passwords,
    delete_all_accounts,
    ensure_demo_accounts,
)
from travel_a2a.host.agent import HostAgent
from travel_a2a.support.db import init_and_seed as init_support

RESET_TOKEN_VARIABLE: str = "RESET_TOKEN"
RESET_PAGE_HTML: str = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Reset Demo Data</title>
  <style>
    body { font: 15px/1.5 system-ui, sans-serif; max-width: 480px; margin: 40px auto; padding: 0 20px; }
    h2 { font-size: 17px; margin: 24px 0 4px; }
    p.note { margin: 0 0 10px; color: #555; }
    button { font: inherit; padding: 8px 14px; border: 1px solid #888; border-radius: 8px; background: #f4f4f4; cursor: pointer; }
    button.danger { border-color: #c00; color: #c00; }
  </style>
</head>
<body>
<h1>Reset demo data</h1>
<p>Each button asks for the reset token, then wipes and re-seeds the data selected by <code>DB_BACKEND</code>.</p>
<h2>Bookings and support</h2>
<p class="note">Deletes bookings, support cases, credits and refunds. Accounts and sign-ins are kept.</p>
<button type="button" data-path="/reset">Reset bookings and support</button>
<h2>Everything</h2>
<p class="note">Also deletes all accounts and signs everyone out. Aarav and Maya are recreated with the passwords in the environment.</p>
<button type="button" class="danger" data-path="/reset/all">Reset everything</button>
<p id="statusLine" role="status"></p>
<p><a href="/">Back to Travel Assistant</a></p>
<script>
  const statusLine = document.getElementById("statusLine");
  for (const button of document.querySelectorAll("button[data-path]")) {
    button.addEventListener("click", async () => {
      const token = prompt("Enter the reset token:");
      if (!token) { statusLine.textContent = "Cancelled."; return; }
      statusLine.textContent = "Resetting and re-seeding…";
      try {
        const res = await fetch(button.dataset.path, { method: "POST", headers: { "X-Reset-Token": token } });
        const data = await res.json();
        if (!res.ok) { statusLine.textContent = `Error (${res.status}): ${data.message}`; return; }
        const accounts = data.demo_accounts === undefined ? "" : ` Demo accounts created: ${data.demo_accounts.join(", ") || "none"}.`;
        statusLine.textContent = `Done (${data.backend}).${accounts}`;
      } catch (err) {
        statusLine.textContent = `Request failed: ${err.message}`;
      }
    });
  }
</script>
</body>
</html>"""

logger = logging.getLogger(__name__)


def reset_databases(*, include_accounts: bool) -> list[str]:
    """Delete and re-seed the bookings and support data, and optionally the accounts.

    Support goes first because it calls Gemini for embeddings before it deletes anything. If that
    call fails, nothing is changed. Demo passwords are checked before anything is deleted.

    :param include_accounts: True to also delete every account and sign-in, then recreate the demo travelers.
    :return: Emails of the demo accounts created. Empty when accounts were kept.
    """
    if include_accounts:
        check_demo_passwords()
    init_support(reset=True)
    init_bookings(reset=True)
    if not include_accounts:
        return []
    delete_all_accounts()
    return ensure_demo_accounts()


def _error(message: str, status_code: int) -> JSONResponse:
    """Build an error response.

    :param message: Text that explains the problem.
    :param status_code: HTTP status code.
    :return: JSON response with status ``error``.
    """
    return JSONResponse(
        {"status": "error", "message": message}, status_code=status_code
    )


def create_reset_routes(host: HostAgent) -> list[Route]:
    """Create ``/reset`` and ``/reset/all``. Both are disabled unless ``RESET_TOKEN`` is set.

    :param host: Host Agent whose conversations are dropped after a reset.
    :return: Starlette routes for ``GET`` (token page) and ``POST`` (reset).
    """
    lock = asyncio.Lock()

    def make_handler(include_accounts: bool):
        async def reset(request: Request) -> HTMLResponse | JSONResponse:
            """Serve the reset page on ``GET``, or reset on ``POST`` with ``X-Reset-Token``.

            :param request: Incoming ``GET`` (page) or ``POST`` (with the ``X-Reset-Token`` header).
            :return: HTML page on ``GET``, or JSON with the backend and created accounts on ``POST``.
            """
            if request.method == "GET":
                return HTMLResponse(RESET_PAGE_HTML)

            expected = os.getenv(RESET_TOKEN_VARIABLE, "").strip()
            if not expected:
                return _error(f"Set {RESET_TOKEN_VARIABLE} to enable the reset.", 403)
            given = request.headers.get("X-Reset-Token", "")
            # Compared as bytes, because compare_digest rejects text with non-ASCII characters.
            if not hmac.compare_digest(given.strip().encode(), expected.encode()):
                return _error("Invalid or missing reset token.", 403)

            if include_accounts:
                try:
                    check_demo_passwords()
                except ValueError as error:
                    return _error(f"Demo account passwords are invalid. {error}", 500)

            async with lock:
                try:
                    created = await asyncio.to_thread(
                        reset_databases, include_accounts=include_accounts
                    )
                except Exception:
                    logger.exception("Database reset failed")
                    return _error("The reset failed. See the server log.", 500)
            host.clear_conversations()
            payload: dict[str, object] = {
                "status": "ok",
                "backend": "postgres" if using_postgres() else "sqlite",
                "accounts": "reset" if include_accounts else "kept",
            }
            if include_accounts:
                payload["demo_accounts"] = created
            return JSONResponse(payload)

        return reset

    return [
        Route("/reset", make_handler(False), methods=["GET", "POST"]),
        Route("/reset/all", make_handler(True), methods=["GET", "POST"]),
    ]
