"""Signed digital clearance slips and verification (R15 & R4)."""
import base64
import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timedelta, timezone

from .clearance import get_student_clearance
from .importers.common import STUDENT_ID_PATTERN
from .qr import render_qr_svg

DEFAULT_SLIP_TTL_HOURS = 24
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{20,400}\.[0-9a-f]{64}")
PAYLOAD_FIELDS = {"v", "student_id", "issued_at", "expires_at", "nonce"}


class SlipError(Exception):
    """A slip issuance or verification error with an HTTP status and machine code."""

    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.status = status


class NO_ACTIVE_SLIP(Exception):
    """Raised when there is no active slip to return (for existing=true parameter)."""

    def __init__(self, message="No active slip found", status=404):
        super().__init__(message)
        self.code = "NO_ACTIVE_SLIP"
        self.status = status


def _parse_utc(text):
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise ValueError("timestamp must include a timezone offset")
    return value.astimezone(timezone.utc)


def _format_utc(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sign_encoded(encoded_payload, key):
    if not isinstance(key, str) or not key:
        raise ValueError("HMAC key is empty")
    return hmac.new(key.encode("utf-8"), encoded_payload.encode("ascii"), hashlib.sha256).hexdigest()


def short_code_for_signature(signature_hex):
    """Human-readable short code derived from the HMAC signature (e.g. DNSC-A1B2-C3D4)."""
    upper = signature_hex[:8].upper()
    return f"DNSC-{upper[:4]}-{upper[4:8]}"


def _get_stored_slip(conn, student_id):
    """Get a stored slip for a student if one exists and has not expired. Returns None or the slip dict."""
    row = conn.execute(
        "SELECT token, short_code, issued_at, expires_at FROM clearance_slips WHERE student_id = ?",
        (student_id,)
    ).fetchone()
    if row is None:
        return None
    # Check if expired
    try:
        expires_dt = _parse_utc(row["expires_at"])
        now_dt = datetime.now(timezone.utc)
        if now_dt > expires_dt:
            return None
    except (ValueError, TypeError):
        return None
    # Get additional student info for the response
    clearance = get_student_clearance(conn, student_id)
    if clearance is None or clearance["overall_status"] != "CLEARED":
        return None
    return {
        "student_id": clearance["student_id"],
        "name": clearance["name"],
        "program_code": clearance["program_code"],
        "year_level": clearance["year_level"],
        "overall_status": clearance["overall_status"],
        "issued_at": row["issued_at"],
        "expires_at": row["expires_at"],
        "short_code": row["short_code"],
        "token": row["token"],
        "qr_svg": render_qr_svg(row["token"]),
    }


def _save_slip(conn, student_id, token, short_code, issued_at, expires_at):
    """Store a new slip, replacing any existing one."""
    conn.execute(
        "INSERT OR REPLACE INTO clearance_slips (student_id, token, short_code, issued_at, expires_at) VALUES (?, ?, ?, ?, ?)",
        (student_id, token, short_code, issued_at, expires_at)
    )
    conn.commit()


def issue_clearance_slip(conn, student_id, key, now=None, ttl_hours=DEFAULT_SLIP_TTL_HOURS, existing_only=False):
    """Issue an HMAC-signed clearance slip and QR SVG for a CLEARED student (R15).

    If a valid stored slip exists for this student, return that instead of creating a new one.
    A stored slip is valid if it hasn't expired.

    If existing_only=True and no valid stored slip exists, raise NO_ACTIVE_SLIP.
    Returns None if the student is not found.
    Raises SlipError("NOT_CLEARED", ...) if the student is not fully CLEARED.
    """
    clearance = get_student_clearance(conn, student_id)
    if clearance is None:
        return None
    if clearance["overall_status"] != "CLEARED":
        raise SlipError("NOT_CLEARED", "Clearance slip is available only after all offices are CLEARED.", 409)

    now_dt = _parse_utc(now) if isinstance(now, str) else (now or datetime.now(timezone.utc))
    issued_at = _format_utc(now_dt)
    expires_at = _format_utc(now_dt + timedelta(hours=ttl_hours))

    # Handle existing_only parameter: return existing slip or raise
    if existing_only:
        stored = _get_stored_slip(conn, student_id)
        if stored is not None:
            return stored
        raise NO_ACTIVE_SLIP("No active clearance slip found.", 404)

    # Check for existing unexpired stored slip that can be reused
    stored_row = conn.execute(
        "SELECT token, short_code, issued_at, expires_at FROM clearance_slips WHERE student_id = ?",
        (student_id,)
    ).fetchone()
    if stored_row:
        # Check if not expired
        try:
            expires_dt = _parse_utc(stored_row["expires_at"])
            if now_dt <= expires_dt:
                return {
                    "student_id": clearance["student_id"],
                    "name": clearance["name"],
                    "program_code": clearance["program_code"],
                    "year_level": clearance["year_level"],
                    "overall_status": clearance["overall_status"],
                    "issued_at": stored_row["issued_at"],
                    "expires_at": stored_row["expires_at"],
                    "short_code": stored_row["short_code"],
                    "token": stored_row["token"],
                    "qr_svg": render_qr_svg(stored_row["token"]),
                }
        except (ValueError, TypeError):
            pass  # Fall through to issue new slip if parsing fails

    # Issue a new slip
    payload = {
        "v": 1,
        "student_id": clearance["student_id"],
        "issued_at": issued_at,
        "expires_at": expires_at,
        "nonce": secrets.token_hex(8),
    }
    compact = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    encoded = base64.urlsafe_b64encode(compact).rstrip(b"=").decode("ascii")
    signature = _sign_encoded(encoded, key)
    token = f"{encoded}.{signature}"
    short_code = short_code_for_signature(signature)

    # Save the slip to the database
    _save_slip(conn, student_id, token, short_code, issued_at, expires_at)

    return {
        "student_id": clearance["student_id"],
        "name": clearance["name"],
        "program_code": clearance["program_code"],
        "year_level": clearance["year_level"],
        "overall_status": clearance["overall_status"],
        "issued_at": issued_at,
        "expires_at": expires_at,
        "short_code": short_code,
        "token": token,
        "qr_svg": render_qr_svg(token),
    }


def verify_clearance_slip(conn, token, key, now=None):
    """Verify a signed slip token's HMAC signature, expiry, and current live clearance status."""
    if not isinstance(token, str):
        raise SlipError("INVALID_SLIP", "Slip token must be text.", 400)
    token = token.strip()
    if not TOKEN_PATTERN.fullmatch(token):
        raise SlipError("INVALID_SLIP", "Slip token format is invalid.", 400)

    encoded, _, signature = token.partition(".")
    expected_sig = _sign_encoded(encoded, key)
    if not hmac.compare_digest(expected_sig, signature):
        raise SlipError("INVALID_SLIP", "Slip signature is invalid (forged or altered).", 400)

    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        payload = json.loads(raw)
    except Exception:
        raise SlipError("INVALID_SLIP", "Slip payload could not be decoded.", 400) from None

    if not isinstance(payload, dict) or set(payload) != PAYLOAD_FIELDS:
        raise SlipError("INVALID_SLIP", "Slip payload fields are invalid.", 400)
    if payload["v"] != 1 or not isinstance(payload["student_id"], str) or not STUDENT_ID_PATTERN.fullmatch(payload["student_id"]):
        raise SlipError("INVALID_SLIP", "Slip student number is invalid.", 400)

    try:
        issued_dt = _parse_utc(payload["issued_at"])
        expires_dt = _parse_utc(payload["expires_at"])
    except (TypeError, ValueError):
        raise SlipError("INVALID_SLIP", "Slip timestamps are invalid.", 400) from None

    now_dt = _parse_utc(now) if isinstance(now, str) else (now or datetime.now(timezone.utc))
    if now_dt > expires_dt:
        raise SlipError("SLIP_EXPIRED", "This clearance slip has expired. Ask the student to refresh their slip.", 400)

    clearance = get_student_clearance(conn, payload["student_id"])
    if clearance is None:
        raise SlipError("INVALID_SLIP", "Student record was not found.", 400)

    short_code = short_code_for_signature(signature)
    still_cleared = clearance["overall_status"] == "CLEARED"
    return {
        "valid": still_cleared,
        "status": "VALID" if still_cleared else "REVOKED_HOLD",
        "message": (
            "Verified authentic clearance slip. Student is currently CLEARED across all offices."
            if still_cleared
            else "Signature is authentic, but a HOLD was placed after this slip was issued."
        ),
        "short_code": short_code,
        "student_id": clearance["student_id"],
        "name": clearance["name"],
        "program_code": clearance["program_code"],
        "year_level": clearance["year_level"],
        "overall_status": clearance["overall_status"],
        "issued_at": _format_utc(issued_dt),
        "expires_at": _format_utc(expires_dt),
        "offices": [
            {"office_code": o["office_code"], "office_name": o["office_name"], "status": o["status"]}
            for o in clearance["offices"]
        ],
    }