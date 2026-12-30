"""Host-owned accounts: user logins with salted scrypt password hashes.

Demo travelers Aarav and Maya are created at startup from ``AARAV_PASSWORD`` and ``MAYA_PASSWORD``.
Their passwords are never stored in the repo.
"""

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import Engine, ForeignKey, String, create_engine, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from travel_a2a.config import db_path
from travel_a2a.database import postgres_engine, using_postgres

ACCOUNTS_DB_FILENAME: str = "auth.db"
ACCOUNTS_SCHEMA: str = "accounts"
MIN_PASSWORD_LENGTH: int = 8
MAX_PASSWORD_LENGTH: int = 256
MAX_EMAIL_LENGTH: int = 200
MAX_NAME_LENGTH: int = 120
EMAIL_PATTERN: re.Pattern[str] = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SESSION_COOKIE_NAME: str = "travel_a2a_session"
SESSION_TTL_DAYS: int = 7
SESSION_MAX_AGE_SECONDS: int = SESSION_TTL_DAYS * 86400
# OWASP's minimum scrypt settings (N=2^17, r=8, p=1). Each hash uses about 128 MiB while it runs.
SCRYPT_N: int = 2**17
SCRYPT_R: int = 8
SCRYPT_P: int = 1
SCRYPT_KEY_BYTES: int = 32
SCRYPT_MAX_MEMORY: int = 256 * 1024 * 1024
HASH_SCHEME: str = "scrypt"
# Demo travelers: (email, name, environment variable that holds the password).
DEMO_USERS: tuple[tuple[str, str, str], ...] = (
    ("aarav.mehta@example.com", "Aarav Mehta", "AARAV_PASSWORD"),
    ("maya.lin@example.com", "Maya Lin", "MAYA_PASSWORD"),
)

logger = logging.getLogger(__name__)


class AccountExists(Exception):
    """Raised when sign-up uses an email that already has an account."""


class Base(DeclarativeBase):
    """Base declarative class for account ORM models."""


class User(Base):
    """Registered user. The password is stored only as a salted scrypt hash."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(MAX_EMAIL_LENGTH), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[str] = mapped_column(String(32))


class LoginSession(Base):
    """Signed-in session. Only a hash of the cookie token is stored, never the token itself."""

    __tablename__ = "login_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[str] = mapped_column(String(32))
    expires_at: Mapped[str] = mapped_column(String(32))


@dataclass(frozen=True)
class Account:
    """Signed-in user, without the password hash."""

    id: int
    email: str
    name: str


def accounts_db_path() -> Path:
    """Return the path to the accounts SQLite database.

    :return: Path to ``data/auth.db``.
    """
    return db_path(ACCOUNTS_DB_FILENAME)


def get_engine() -> Engine:
    """Return an engine for the accounts tables in the configured database.

    :return: Shared Postgres engine in the ``accounts`` schema, or a SQLite engine for ``data/auth.db``.
    """
    if using_postgres():
        return postgres_engine(ACCOUNTS_SCHEMA)
    return create_engine(f"sqlite:///{accounts_db_path()}")


def init_tables() -> Engine:
    """Create the accounts tables if they are missing.

    :return: Engine connected to the accounts database.
    """
    engine = get_engine()
    Base.metadata.create_all(engine)
    return engine


def normalize_email(email: str) -> str:
    """Return the form an email is stored and compared in: trimmed and lowercase.

    :param email: Email as typed.
    :return: Normalized email.
    """
    return email.strip().lower()


def check_password_policy(password: str) -> None:
    """Reject passwords that are too short or too long.

    :param password: Password to check.
    :return: None.
    :raises ValueError: If the length is outside the allowed range.
    """
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must be {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters."
        )


def _encode(raw: bytes) -> str:
    """Encode bytes as base64 text for storage.

    :param raw: Bytes to encode.
    :return: Base64 string.
    """
    return base64.b64encode(raw).decode("ascii")


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    """Run scrypt on a password.

    :param password: Password text.
    :param salt: Random salt.
    :param n: CPU and memory cost.
    :param r: Block size.
    :param p: Parallelization.
    :return: Derived key bytes.
    """
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        maxmem=SCRYPT_MAX_MEMORY,
        dklen=SCRYPT_KEY_BYTES,
    )


def hash_password(password: str) -> str:
    """Hash a password with a new random salt.

    The result records the scrypt settings, so they can change later without breaking old hashes.

    :param password: Password text.
    :return: Hash in the form ``scrypt$N$r$p$salt$digest``.
    """
    salt = secrets.token_bytes(16)
    digest = _derive(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    return (
        f"{HASH_SCHEME}${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}"
        f"${_encode(salt)}${_encode(digest)}"
    )


def verify_password(password: str, stored: str) -> bool:
    """Check a password against a stored hash in constant time.

    :param password: Password text as typed.
    :param stored: Hash from ``hash_password``.
    :return: True when the password matches. False for a wrong password or a malformed hash.
    """
    try:
        scheme, n_text, r_text, p_text, salt_text, digest_text = stored.split("$")
        if scheme != HASH_SCHEME:
            return False
        n, r, p = int(n_text), int(r_text), int(p_text)
        salt = base64.b64decode(salt_text, validate=True)
        expected = base64.b64decode(digest_text, validate=True)
    except ValueError:
        return False
    if len(password) > MAX_PASSWORD_LENGTH:
        return False
    return hmac.compare_digest(_derive(password, salt, n, r, p), expected)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    """Return a hash of a random password, used to spend the same time on an unknown email.

    :return: Hash that never matches any login.
    """
    return hash_password(secrets.token_urlsafe(32))


def create_account(
    email: str, name: str, password: str, engine: Engine | None = None
) -> Account:
    """Create a user account.

    :param email: Email address. Stored trimmed and lowercase.
    :param name: Display name.
    :param password: Password, checked against the policy.
    :param engine: Optional engine for the accounts database. Defaults to ``get_engine()``.
    :return: The new account.
    :raises AccountExists: If the email is already registered.
    :raises ValueError: If the password breaks the policy.
    """
    email = normalize_email(email)
    check_password_policy(password)
    engine = engine or init_tables()
    user = User(
        email=email,
        name=name,
        password_hash=hash_password(password),
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    with Session(engine, expire_on_commit=False) as session:
        session.add(user)
        try:
            session.commit()
        except IntegrityError as error:
            session.rollback()
            raise AccountExists(email) from error
        return Account(id=user.id, email=user.email, name=user.name)


def verify_login(
    email: str, password: str, engine: Engine | None = None
) -> Account | None:
    """Check an email and password.

    An unknown email still runs one scrypt check, so the response time does not reveal who has an account.

    :param email: Email as typed.
    :param password: Password as typed.
    :param engine: Optional engine for the accounts database. Defaults to ``get_engine()``.
    :return: The account when both match, otherwise None.
    """
    engine = engine or init_tables()
    with Session(engine, expire_on_commit=False) as session:
        user = session.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        verify_password(password, _dummy_hash())
        return None
    if not verify_password(password, user.password_hash):
        return None
    return Account(id=user.id, email=user.email, name=user.name)


def check_demo_passwords() -> None:
    """Check every demo password that is set, without touching the database.

    :return: None.
    :raises ValueError: If a set demo password breaks the password policy. The message names the variable.
    """
    for _email, _name, variable in DEMO_USERS:
        password = os.getenv(variable, "")
        if not password:
            continue
        try:
            check_password_policy(password)
        except ValueError as error:
            raise ValueError(f"{variable}: {error}") from error


def ensure_demo_accounts(engine: Engine | None = None) -> list[str]:
    """Create the demo accounts that do not exist yet, using passwords from the environment.

    An existing account is left as it is. To change a demo password, reset all accounts with ``/reset/all``.
    A missing password variable skips that account with a warning.

    :param engine: Optional engine for the accounts database. Defaults to ``init_tables()``.
    :return: Emails of the accounts created by this call.
    :raises ValueError: If a demo password is set but breaks the password policy.
    """
    check_demo_passwords()
    engine = engine or init_tables()
    created: list[str] = []
    for email, name, variable in DEMO_USERS:
        password = os.getenv(variable, "")
        if not password:
            logger.warning(
                "%s is not set, so the demo account %s was not created.",
                variable,
                email,
            )
            continue
        with Session(engine) as session:
            exists = session.scalar(select(User.id).where(User.email == email))
        if exists is not None:
            continue
        create_account(email, name, password, engine)
        logger.info("Created demo account %s.", email)
        created.append(email)
    return created


def delete_all_accounts(engine: Engine | None = None) -> None:
    """Delete every account and every sign-in session, so all users are signed out.

    :param engine: Optional engine for the accounts database. Defaults to ``init_tables()``.
    :return: None.
    """
    engine = engine or init_tables()
    with Session(engine) as session:
        # Sessions reference users, so they go first.
        session.execute(delete(LoginSession))
        session.execute(delete(User))
        session.commit()


def is_valid_email(email: str) -> bool:
    """Check that a normalized email looks like an address and fits the column.

    :param email: Email to check.
    :return: True when the format and length are acceptable.
    """
    normalized = normalize_email(email)
    return len(normalized) <= MAX_EMAIL_LENGTH and bool(EMAIL_PATTERN.match(normalized))


def _hash_token(token: str) -> str:
    """Hash a session cookie token with SHA-256 for storage.

    :param token: Raw cookie token.
    :return: 64-character hex digest.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(user_id: int, engine: Engine | None = None) -> str:
    """Create a login session and return the raw cookie token.

    Only the SHA-256 hash of the token is stored in the database.

    :param user_id: ID of the signed-in ``User``.
    :param engine: Optional engine for the accounts database. Defaults to ``init_tables()``.
    :return: Random token to set in the session cookie.
    """
    engine = engine or init_tables()
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    expires = now + timedelta(days=SESSION_TTL_DAYS)
    row = LoginSession(
        user_id=user_id,
        token_hash=_hash_token(token),
        created_at=now.isoformat(timespec="seconds"),
        expires_at=expires.isoformat(timespec="seconds"),
    )
    with Session(engine) as session:
        session.add(row)
        session.commit()
    return token


def get_session_account(token: str, engine: Engine | None = None) -> Account | None:
    """Look up the account for a session cookie token.

    Expired sessions are deleted on read and return None.

    :param token: Raw cookie token.
    :param engine: Optional engine for the accounts database. Defaults to ``init_tables()``.
    :return: The signed-in ``Account``, or None if missing, unknown, or expired.
    """
    if not token:
        return None
    engine = engine or init_tables()
    token_hash = _hash_token(token)
    with Session(engine, expire_on_commit=False) as session:
        row = session.scalar(
            select(LoginSession).where(LoginSession.token_hash == token_hash)
        )
        if row is None:
            return None
        if datetime.fromisoformat(row.expires_at) <= datetime.now(UTC):
            session.delete(row)
            session.commit()
            return None
        user = session.get(User, row.user_id)
        if user is None:
            return None
        return Account(id=user.id, email=user.email, name=user.name)


def delete_session(token: str, engine: Engine | None = None) -> None:
    """Delete a login session by its raw cookie token.

    :param token: Raw cookie token.
    :param engine: Optional engine for the accounts database. Defaults to ``init_tables()``.
    :return: None.
    """
    if not token:
        return
    engine = engine or init_tables()
    with Session(engine) as session:
        session.execute(
            delete(LoginSession).where(LoginSession.token_hash == _hash_token(token))
        )
        session.commit()
