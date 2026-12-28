"""Token-protected route that resets and re-seeds the demo databases."""

import asyncio
import hmac
import logging
import os

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from travel_a2a.bookings.db import init_and_seed as init_bookings
from travel_a2a.database import using_postgres
from travel_a2a.host.agent import HostAgent
from travel_a2a.support.db import init_and_seed as init_support

RESET_TOKEN_VARIABLE: str = "RESET_TOKEN"
RESET_PAGE_HTML: str = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Reset Demo Data</title></head>
<body>
<p id="status">Waiting for token…</p>
<p><a href="/">Back to Travel Assistant</a></p>
<script>
(async () => {
  const status = document.getElementById("status");
  const token = prompt("Enter reset token to wipe and re-seed the database:");
  if (!token) { status.textContent = "Cancelled."; return; }
  status.textContent = "Resetting and re-seeding…";
  try {
    const res = await fetch("/reset", { method: "POST", headers: { "X-Reset-Token": token } });
    const data = await res.json();
    status.textContent = res.ok ? `Done (${data.backend}).` : `Error (${res.status}): ${data.message}`;
  } catch (err) {
    status.textContent = `Request failed: ${err.message}`;
  }
})();
</script>
</body>
</html>"""

logger = logging.getLogger(__name__)


def reset_databases() -> None:
    """Delete all bookings and support data in the configured database, then seed it again.

    Support goes first because it calls Gemini for embeddings before it deletes anything. If that
    call fails, both databases are left unchanged.

    :return: None.
    """
    init_support(reset=True)
    init_bookings(reset=True)


def _error(message: str, status_code: int) -> JSONResponse:
    """Build an error response.

    :param message: Text that explains the problem.
    :param status_code: HTTP status code.
    :return: JSON response with status ``error``.
    """
    return JSONResponse(
        {"status": "error", "message": message}, status_code=status_code
    )


def create_reset_route(host: HostAgent) -> Route:
    """Create the ``/reset`` route. It is disabled unless ``RESET_TOKEN`` is set.

    :param host: Host Agent whose conversations are dropped after a reset.
    :return: Starlette route for ``GET`` and ``POST /reset``.
    """
    lock = asyncio.Lock()

    async def reset(request: Request) -> HTMLResponse | JSONResponse:
        """Serve the token prompt on ``GET``, or reset the databases on ``POST`` with ``X-Reset-Token``.

        :param request: Incoming ``GET`` (browser prompt) or ``POST`` (with ``X-Reset-Token`` header).
        :return: HTML prompt page on ``GET``, or JSON response with the reset backend on ``POST``.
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

        async with lock:
            try:
                await asyncio.to_thread(reset_databases)
            except Exception:
                logger.exception("Database reset failed")
                return _error("The reset failed. See the server log.", 500)
            host.clear_conversations()
        backend = "postgres" if using_postgres() else "sqlite"
        return JSONResponse({"status": "ok", "backend": backend})

    return Route("/reset", reset, methods=["GET", "POST"])
