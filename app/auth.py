"""Login, tokens and logout (R12).

A token is a long random ticket handed to the user at login. We keep only its SHA-256 fingerprint,
so a stolen copy of the database cannot be used to log in. Every token has an expiry time and
is deleted at logout.
"""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from .audit import add_event, log_event
from .security import hash_password, verify_password
from .users import USERNAME_PATTERN, find_user

TOKEN_TTL_MINUTES = 60
MAX_PASSWORD_LENGTH = 200
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{20,100}")


class AuthError(Exception):
    """Login or permission problem. .code says what, .status is the matching HTTP status (401 or 403)."""

    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.status = status


def _utc_now():
    return datetime.now(timezone.utc)


def _iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def _dummy_hash():
    """A hash nobody can match. Checked when the username does not exist, so a missing user takes
    as long to reject as a wrong password (otherwise response time would reveal which usernames exist)."""
    return hash_password("this-is-not-a-real-password")


def _user_context(row):
    """The safe facts about a logged-in user (never the password hash)."""
    return {"user_id": row["user_id"], "username": row["username"], "role": row["role"],
            "student_id": row["student_id"], "office_code": row["office_code"]}


def login(conn, username, password, now=None, ttl_minutes=TOKEN_TTL_MINUTES):
    """Check the password and hand out a token. Every failure looks exactly the same to the caller."""
    now = now or _utc_now()
    input_ok = (isinstance(username, str) and isinstance(password, str)
                and USERNAME_PATTERN.fullmatch(username) is not None
                and 1 <= len(password) <= MAX_PASSWORD_LENGTH)

    user = find_user(conn, username) if input_ok else None
    password_ok = False
    if input_ok:
        password_ok = verify_password(password, user["password_hash"] if user else _dummy_hash())

    if not (user and password_ok):
        who = username if isinstance(username, str) else "(not text)"
        log_event(conn, user["user_id"] if user else None, "LOGIN_FAILED", detail=f"username={who[:50]}", now=_iso(now))
        raise AuthError("INVALID_CREDENTIALS", "Wrong username or password", 401)

    token = secrets.token_urlsafe(32)
    expires = now + timedelta(minutes=ttl_minutes)
    with conn:
        conn.execute("INSERT INTO auth_tokens (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                     (hash_token(token), user["user_id"], _iso(now), _iso(expires)))
        add_event(conn, user["user_id"], "LOGIN_OK", now=_iso(now))
    return {"token": token, "expires_at": _iso(expires), "user": _user_context(user)}


def authenticate(conn, token, now=None):
    """Turn a token into the user it belongs to, or raise AuthError (401)."""
    now = now or _utc_now()
    if not isinstance(token, str) or not token:
        raise AuthError("TOKEN_MISSING", "Login required", 401)
    if not TOKEN_PATTERN.fullmatch(token):
        raise AuthError("TOKEN_INVALID", "Invalid token", 401)

    row = conn.execute(
        "SELECT t.expires_at, u.user_id, u.username, u.role, u.student_id, u.office_code "
        "FROM auth_tokens t JOIN users u ON u.user_id = t.user_id WHERE t.token_hash = ?",
        (hash_token(token),)).fetchone()
    if row is None:
        raise AuthError("TOKEN_INVALID", "Invalid token", 401)
    if row["expires_at"] <= _iso(now):
        with conn:
            conn.execute("DELETE FROM auth_tokens WHERE token_hash = ?", (hash_token(token),))
        raise AuthError("TOKEN_EXPIRED", "Session expired, please log in again", 401)
    return _user_context(row)


def logout(conn, token, now=None):
    """End this session: the token stops working immediately."""
    now = now or _utc_now()
    user = authenticate(conn, token, now)
    with conn:
        conn.execute("DELETE FROM auth_tokens WHERE token_hash = ?", (hash_token(token),))
        add_event(conn, user["user_id"], "LOGOUT", now=_iso(now))


def purge_expired(conn, now=None):
    """Delete tokens that have run out. Returns how many were removed."""
    now = now or _utc_now()
    with conn:
        return conn.execute("DELETE FROM auth_tokens WHERE expires_at <= ?", (_iso(now),)).rowcount