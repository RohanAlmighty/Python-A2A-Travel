"""Authentication routes and session middleware for the Host server."""

import asyncio
import hmac
import os
import time
from collections import deque

from sqlalchemy import Engine
from starlette.authentication import SimpleUser
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from travel_a2a.host.accounts import (
    MAX_NAME_LENGTH,
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE_SECONDS,
    AccountExists,
    check_password_policy,
    create_account,
    create_session,
    delete_session,
    get_session_account,
    is_valid_email,
    normalize_email,
    verify_login,
)

INVITE_CODE_VARIABLE: str = "INVITE_CODE"
RATE_LIMIT_MAX_ATTEMPTS: int = 10
RATE_LIMIT_WINDOW_SECONDS: float = 60.0


class _RateLimiter:
    """In-memory per-IP sliding-window rate limiter for login and sign-up."""

    def __init__(
        self,
        max_attempts: int = RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds: float = RATE_LIMIT_WINDOW_SECONDS,
    ) -> None:
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        """Record one attempt for ``key`` and return whether it is within the limit."""
        now = time.monotonic()
        cutoff = now - self._window_seconds
        bucket = self._hits.setdefault(key, deque())
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self._max_attempts:
            return False
        bucket.append(now)
        return True


def _client_ip(request: Request) -> str:
    """Return the caller's IP address for rate limiting."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    if request.client is not None:
        return request.client.host
    return "unknown"


def _is_https(request: Request) -> bool:
    """Return True when the request arrived over HTTPS (directly or behind a proxy)."""
    proto = (
        request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower()
    )
    return request.url.scheme == "https" or proto == "https"


def _set_session_cookie(response: JSONResponse, token: str, request: Request) -> None:
    """Attach the HttpOnly session cookie to a response."""
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=SESSION_MAX_AGE_SECONDS,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_is_https(request),
    )


def _clear_session_cookie(response: JSONResponse, request: Request) -> None:
    """Expire the session cookie on the client."""
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_is_https(request),
    )


def _invite_matches(provided: str) -> tuple[bool, str]:
    """Check ``provided`` against ``INVITE_CODE`` in constant time."""
    expected = os.getenv(INVITE_CODE_VARIABLE, "")
    if not expected:
        return False, "Sign-up is disabled."
    if not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        return False, "Invalid invite code."
    return True, ""


async def _read_json(request: Request) -> dict[str, object] | None:
    """Parse a JSON object body, or return None if invalid."""
    try:
        body = await request.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def create_auth_routes(
    engine: Engine | None = None,
    *,
    max_attempts: int = RATE_LIMIT_MAX_ATTEMPTS,
    window_seconds: float = RATE_LIMIT_WINDOW_SECONDS,
) -> list[Route]:
    """Build the ``/auth/*`` routes for sign-up, login, logout, and session lookup.

    :param engine: Optional accounts database engine. Defaults to the configured database.
    :param max_attempts: Rate-limit cap per IP per window for login and sign-up.
    :param window_seconds: Rate-limit window length in seconds.
    :return: Starlette routes to mount on the Host app.
    """
    limiter = _RateLimiter(max_attempts=max_attempts, window_seconds=window_seconds)

    async def signup(request: Request) -> JSONResponse:
        if not limiter.allow(_client_ip(request)):
            return JSONResponse(
                {"error": "Too many attempts. Please wait a minute and try again."},
                status_code=429,
            )
        body = await _read_json(request)
        if body is None:
            return JSONResponse({"error": "Invalid JSON body."}, status_code=400)

        invite_code = str(body.get("invite_code", ""))
        ok, reason = _invite_matches(invite_code)
        if not ok:
            return JSONResponse({"error": reason}, status_code=403)

        raw_email = str(body.get("email", ""))
        email = normalize_email(raw_email)
        name = str(body.get("name", "")).strip()
        password = str(body.get("password", ""))

        if not is_valid_email(email):
            return JSONResponse(
                {"error": "Enter a valid email address."}, status_code=400
            )
        if not name or len(name) > MAX_NAME_LENGTH:
            return JSONResponse(
                {"error": f"Name must be 1 to {MAX_NAME_LENGTH} characters."},
                status_code=400,
            )
        try:
            check_password_policy(password)
        except ValueError as error:
            return JSONResponse({"error": str(error)}, status_code=400)

        try:
            account = await asyncio.to_thread(
                create_account, email, name, password, engine
            )
        except AccountExists:
            return JSONResponse(
                {"error": "An account with this email already exists."},
                status_code=409,
            )

        token = await asyncio.to_thread(create_session, account.id, engine)
        response = JSONResponse(
            {"email": account.email, "name": account.name}, status_code=201
        )
        _set_session_cookie(response, token, request)
        return response

    async def login(request: Request) -> JSONResponse:
        if not limiter.allow(_client_ip(request)):
            return JSONResponse(
                {"error": "Too many attempts. Please wait a minute and try again."},
                status_code=429,
            )
        body = await _read_json(request)
        if body is None:
            return JSONResponse({"error": "Invalid JSON body."}, status_code=400)

        email = str(body.get("email", ""))
        password = str(body.get("password", ""))
        if not email.strip() or not password:
            return JSONResponse(
                {"error": "Email and password are required."}, status_code=400
            )

        account = await asyncio.to_thread(verify_login, email, password, engine)
        if account is None:
            return JSONResponse(
                {"error": "Invalid email or password."}, status_code=401
            )

        token = await asyncio.to_thread(create_session, account.id, engine)
        response = JSONResponse({"email": account.email, "name": account.name})
        _set_session_cookie(response, token, request)
        return response

    async def logout(request: Request) -> JSONResponse:
        token = request.cookies.get(SESSION_COOKIE_NAME, "")
        if token:
            await asyncio.to_thread(delete_session, token, engine)
        response = JSONResponse({"status": "ok"})
        _clear_session_cookie(response, request)
        return response

    async def me(request: Request) -> JSONResponse:
        token = request.cookies.get(SESSION_COOKIE_NAME, "")
        account = (
            await asyncio.to_thread(get_session_account, token, engine)
            if token
            else None
        )
        if account is None:
            response = JSONResponse({"error": "Not signed in."}, status_code=401)
            if token:
                _clear_session_cookie(response, request)
            return response
        return JSONResponse({"email": account.email, "name": account.name})

    return [
        Route("/auth/signup", signup, methods=["POST"]),
        Route("/auth/login", login, methods=["POST"]),
        Route("/auth/logout", logout, methods=["POST"]),
        Route("/auth/me", me, methods=["GET"]),
    ]


PUBLIC_FIRST_SEGMENTS: frozenset[str] = frozenset(
    {"static", "auth", "reset", "health", ".well-known"}
)
PROTECTED_SEGMENTS: tuple[str, ...] = (
    "message:send",
    "message:stream",
    "tasks",
    "extendedAgentCard",
)


def _is_protected_path(path: str) -> bool:
    """Return True for A2A REST routes that require a signed-in session."""
    parts = [part for part in path.split("/") if part]
    if not parts or parts[0] in PUBLIC_FIRST_SEGMENTS:
        return False
    # Direct A2A route (/message:send, /tasks/...) or tenant-prefixed (/{tenant}/...).
    candidates = (parts[0], parts[1]) if len(parts) >= 2 else (parts[0],)
    return any(
        segment == prefix or segment.startswith(f"{prefix}:")
        for segment in candidates
        for prefix in PROTECTED_SEGMENTS
    )


class SessionAuthMiddleware:
    """ASGI middleware that requires a valid session cookie on Host A2A routes.

    Sets ``scope["user"]`` to ``SimpleUser(account.email)`` so A2A's
    ``DefaultServerCallContextBuilder`` and ``InMemoryTaskStore`` scope tasks to the caller.
    """

    def __init__(self, app: ASGIApp, engine: Engine | None = None) -> None:
        self._app = app
        self._engine = engine

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not _is_protected_path(scope.get("path", "")):
            await self._app(scope, receive, send)
            return

        token = Request(scope).cookies.get(SESSION_COOKIE_NAME, "")
        account = (
            await asyncio.to_thread(get_session_account, token, self._engine)
            if token
            else None
        )
        if account is None:
            response = JSONResponse(
                {"error": "Authentication required."}, status_code=401
            )
            await response(scope, receive, send)
            return

        scope["user"] = SimpleUser(account.email)
        await self._app(scope, receive, send)
