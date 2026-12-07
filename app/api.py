"""The Hub REST API (R7). Every endpoint checks the token and the caller's permissions."""
import re
from functools import wraps

from flask import Blueprint, Response, current_app, g, jsonify, request
from werkzeug.exceptions import HTTPException

from . import config, db, deadline
from .admin_data import list_audit, list_imports, list_rejects
from .audit import log_event
from .auth import AuthError, authenticate, login, logout
from .clearance import OFFICE_CODES, OVERALL_STATUSES, get_student_clearance, list_clearances, set_office_status, summarize
from .importers.common import STUDENT_ID_PATTERN
from .permissions import can_sign_off, can_view_admin_data, can_view_office_holds, can_view_student, require
from .reports import REPORT_FORMATS, render_registrar_report
from .slip import NO_ACTIVE_SLIP, SlipError, issue_clearance_slip, verify_clearance_slip

bp = Blueprint("api", __name__, url_prefix="/api")

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 50
NUMBER_PATTERN = re.compile(r"[0-9]{1,6}")
MAX_REASON_LENGTH = 200
IMPORT_SOURCES = ("LIBRARY", "ACCOUNTING")
ACTION_PATTERN = re.compile(r"[A-Z_]{1,30}")
ALLOWED_LIST_PARAMS = {"status", "hold_office", "page", "size"}
ALLOWED_REPORT_PARAMS = {"format", "status", "masked"}
BOOLEAN_TEXT = {"true": True, "false": False}
LIST_FIELDS = ("student_id", "name", "program_code", "year_level", "registrar_status", "overall_status", "holds")


class ApiError(Exception):
    """A request problem we can describe to the caller (bad input, not found...)."""

    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.status = status


# ----- plumbing: database, errors, security headers -----------------------------------------

def get_db():
    """One database connection per request, closed automatically afterwards."""
    if "db" not in g:
        g.db = db.get_connection(current_app.config["DATABASE_PATH"])
    return g.db


@bp.teardown_app_request
def close_db(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def error_response(code, message, status):
    """Every error has the same shape: {"error": {"code": ..., "message": ...}}."""
    response = jsonify({"error": {"code": code, "message": message}})
    response.status_code = status
    if status == 401:
        response.headers["WWW-Authenticate"] = 'Bearer realm="e-clearance-hub"'
    return response


@bp.app_errorhandler(AuthError)
def handle_auth_error(error):
    return error_response(error.code, str(error), error.status)


@bp.app_errorhandler(ApiError)
def handle_api_error(error):
    return error_response(error.code, str(error), error.status)


@bp.app_errorhandler(SlipError)
def handle_slip_error(error):
    return error_response(error.code, str(error), error.status)


@bp.app_errorhandler(NO_ACTIVE_SLIP)
def handle_no_active_slip(error):
    return error_response("NO_ACTIVE_SLIP", str(error), error.status)


@bp.app_errorhandler(HTTPException)
def handle_http_error(error):
    return error_response(error.name.upper().replace(" ", "_"), error.description, error.code)


@bp.app_errorhandler(Exception)
def handle_unexpected_error(error):
    current_app.logger.exception("Unexpected error")     # details go to the server log only
    return error_response("SERVER_ERROR", "Something went wrong on the server", 500)


@bp.after_app_request
def add_security_headers(response):
    if request.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"          # never keep student data in a cache
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


# ----- plumbing: login check and input checking --------------------------------------------

def login_required(view):
    """Run the view only for a valid token. Sets g.user (who is calling) and g.token."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise AuthError("TOKEN_MISSING", "Login required", 401)
        g.token = token.strip()
        g.user = authenticate(get_db(), g.token)
        return view(*args, **kwargs)
    return wrapper


def read_json_body(fields):
    """Accept a JSON object with exactly these fields (allow-list, R11)."""
    if not request.is_json:
        raise ApiError("UNSUPPORTED_MEDIA_TYPE", "Send JSON with Content-Type: application/json", 415)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError("INVALID_JSON", "The body must be a JSON object", 400)
    missing, unexpected = set(fields) - set(body), set(body) - set(fields)
    if missing or unexpected:
        raise ApiError("INVALID_FIELDS", f"The body must contain exactly: {', '.join(fields)}", 400)
    return body


def int_param(name, default, low, high):
    text = request.args.get(name)
    if text is None:
        return default
    if not NUMBER_PATTERN.fullmatch(text) or not low <= int(text) <= high:
        raise ApiError("INVALID_PARAMETER", f"{name} must be a whole number from {low} to {high}", 400)
    return int(text)


def limit_reasons(clearance, user):
    """Need-to-know: staff see the reason for their OWN office only. For other offices they see
    that there is a HOLD, but not the details (for example, tuition amounts)."""
    if user["role"] != "staff":
        return clearance

    def hide(entry):
        if entry["office_code"] == user["office_code"] or entry["reason"] is None:
            return entry
        return {**entry, "reason": f"Details are held by the {entry['office_name']} office"}

    result = dict(clearance)
    if "offices" in clearance:
        result["offices"] = [hide(o) for o in clearance["offices"]]
    result["holds"] = [hide(h) for h in clearance["holds"]]
    return result


def _hmac_key():
    return current_app.config.get("HUB_HMAC_KEY") or config.HUB_HMAC_KEY


# ----- endpoints --------------------------------------------------------------------------

@bp.get("/health")
def health():
    return jsonify({"status": "ok", "service": "dnsc-eclearance-hub"})


@bp.post("/login")
def api_login():
    body = read_json_body(("username", "password"))
    if not isinstance(body["username"], str) or not isinstance(body["password"], str):
        raise ApiError("INVALID_FIELDS", "username and password must be text", 400)
    return jsonify(login(get_db(), body["username"], body["password"]))


@bp.post("/logout")
@login_required
def api_logout():
    logout(get_db(), g.token)
    return "", 204


@bp.get("/me")
@login_required
def api_me():
    return jsonify(g.user)


@bp.get("/clearance/<student_id>")
@login_required
def api_clearance_one(student_id):
    if not STUDENT_ID_PATTERN.fullmatch(student_id):
        raise ApiError("INVALID_STUDENT_ID", "Student number must look like 2026-12345", 400)
    # Permission is checked BEFORE looking the student up, so a student gets the same 403 for another
    # student's number and for a number that does not exist (no way to discover which numbers are real).
    require(can_view_student(g.user, student_id), "You may only view your own clearance")
    clearance = get_student_clearance(get_db(), student_id)
    if clearance is None:
        raise ApiError("NOT_FOUND", "No such student", 404)
    if g.user["role"] != "student":      # looking up someone else's record is recorded
        log_event(get_db(), g.user["user_id"], "VIEW_CLEARANCE", student_id=student_id)
    return jsonify(limit_reasons(clearance, g.user))


@bp.get("/clearance")
@login_required
def api_clearance_list():
    user = g.user
    require(user["role"] in ("staff", "admin"), "Staff or admin only")

    unknown = set(request.args) - ALLOWED_LIST_PARAMS
    if unknown:
        raise ApiError("UNKNOWN_PARAMETER", f"Unknown parameter(s): {', '.join(sorted(unknown))}", 400)
    status = request.args.get("status")
    hold_office = request.args.get("hold_office")
    if status is not None and status not in OVERALL_STATUSES:
        raise ApiError("INVALID_PARAMETER", "status must be HOLD or CLEARED", 400)
    if hold_office is not None and hold_office not in OFFICE_CODES:
        raise ApiError("INVALID_PARAMETER", f"hold_office must be one of: {', '.join(OFFICE_CODES)}", 400)
    page = int_param("page", 1, 1, 100000)
    size = int_param("size", DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE)

    if user["role"] == "staff":
        require(hold_office is not None and can_view_office_holds(user, hold_office),
                "Staff may only list students on hold at their own office (use hold_office)")

    results = list_clearances(get_db(), overall=status, hold_office=hold_office)
    start = (page - 1) * size
    items = [{field: c[field] for field in LIST_FIELDS} for c in (limit_reasons(c, user) for c in results[start:start + size])]
    return jsonify({"page": page, "size": size, "total": len(results), "items": items})


# ----- write endpoints (Step 16): staff sign off or place a hold at THEIR OWN office ---------------

def _write_target(student_id, office_code):
    """Shared checks for both write endpoints. Order matters (R11): format, then permission, then lookup."""
    if not STUDENT_ID_PATTERN.fullmatch(student_id):
        raise ApiError("INVALID_STUDENT_ID", "Student number must look like 2026-12345", 400)
    if office_code not in OFFICE_CODES:
        raise ApiError("INVALID_OFFICE", f"Office must be one of: {', '.join(OFFICE_CODES)}", 400)
    require(can_sign_off(g.user, office_code), "Only staff of this office may sign off or place holds here")


def _finish_write(student_id):
    clearance = get_student_clearance(get_db(), student_id)
    return jsonify(limit_reasons(clearance, g.user))


@bp.post("/clearance/<student_id>/<office_code>/signoff")
@login_required
def api_signoff(student_id, office_code):
    _write_target(student_id, office_code)
    read_json_body(())                                    # the body must be exactly {}
    if get_student_clearance(get_db(), student_id) is None:
        raise ApiError("NOT_FOUND", "No such student", 404)
    set_office_status(get_db(), g.user["user_id"], student_id, office_code, "CLEARED")
    return _finish_write(student_id)


@bp.post("/clearance/<student_id>/<office_code>/hold")
@login_required
def api_hold(student_id, office_code):
    _write_target(student_id, office_code)
    body = read_json_body(("reason",))
    reason = body["reason"]
    if not isinstance(reason, str):
        raise ApiError("INVALID_FIELDS", "reason must be text", 400)
    reason = " ".join(reason.split())                     # trim and collapse whitespace/newlines
    if not 1 <= len(reason) <= MAX_REASON_LENGTH or not reason.isprintable():
        raise ApiError("INVALID_REASON", f"reason must be 1 to {MAX_REASON_LENGTH} printable characters", 400)
    if get_student_clearance(get_db(), student_id) is None:
        raise ApiError("NOT_FOUND", "No such student", 404)
    set_office_status(get_db(), g.user["user_id"], student_id, office_code, "HOLD", reason)
    return _finish_write(student_id)


# ----- admin endpoints (Step 20): read-only, admin only ------------------------------------------

def _admin_query(allowed):
    """Shared start of every admin endpoint: admin only, no unknown parameters, then the paging numbers."""
    require(can_view_admin_data(g.user), "Admins only")
    unknown = set(request.args) - (set(allowed) | {"page", "size"})
    if unknown:
        raise ApiError("UNKNOWN_PARAMETER", f"Unknown parameter(s): {', '.join(sorted(unknown))}", 400)
    return int_param("page", 1, 1, 100000), int_param("size", DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE)


def _paged(page, size, total, items):
    return jsonify({"page": page, "size": size, "total": total, "items": items})


@bp.get("/summary")
@login_required
def api_summary():
    _admin_query(())
    return jsonify(summarize(list_clearances(get_db())))


@bp.get("/imports")
@login_required
def api_imports():
    page, size = _admin_query(("source",))
    source = request.args.get("source")
    if source is not None and source not in IMPORT_SOURCES:
        raise ApiError("INVALID_PARAMETER", f"source must be one of: {', '.join(IMPORT_SOURCES)}", 400)
    total, items = list_imports(get_db(), source, page, size)
    return _paged(page, size, total, items)


@bp.get("/rejects")
@login_required
def api_rejects():
    page, size = _admin_query(("batch_id",))
    batch_id = int_param("batch_id", None, 1, 999999)
    total, items = list_rejects(get_db(), batch_id, page, size)
    return _paged(page, size, total, items)


@bp.get("/audit")
@login_required
def api_audit():
    page, size = _admin_query(("action", "student_id", "office_code"))
    action = request.args.get("action")
    student_id = request.args.get("student_id")
    office_code = request.args.get("office_code")
    if action is not None and not ACTION_PATTERN.fullmatch(action):
        raise ApiError("INVALID_PARAMETER", "action must be capital letters and underscores, like SIGNOFF", 400)
    if student_id is not None and not STUDENT_ID_PATTERN.fullmatch(student_id):
        raise ApiError("INVALID_PARAMETER", "student_id must look like 2026-12345", 400)
    if office_code is not None and office_code not in OFFICE_CODES:
        raise ApiError("INVALID_PARAMETER", f"office_code must be one of: {', '.join(OFFICE_CODES)}", 400)
    total, items = list_audit(get_db(), action, student_id, office_code, page, size)
    return _paged(page, size, total, items)


# ----- Registrar reports (Step 22, R10 & R16): admin only, CSV / JSON / XML, masked IDs ----------

@bp.get("/reports/registrar")
@login_required
def api_registrar_report():
    require(can_view_admin_data(g.user), "Admins only")
    unknown = set(request.args) - ALLOWED_REPORT_PARAMS
    if unknown:
        raise ApiError("UNKNOWN_PARAMETER", f"Unknown parameter(s): {', '.join(sorted(unknown))}", 400)

    fmt = request.args.get("format", "csv")
    if fmt not in REPORT_FORMATS:
        raise ApiError("INVALID_PARAMETER", f"format must be one of: {', '.join(REPORT_FORMATS)}", 400)

    status = request.args.get("status")
    if status is not None and status not in OVERALL_STATUSES:
        raise ApiError("INVALID_PARAMETER", "status must be HOLD or CLEARED", 400)

    masked_text = request.args.get("masked", "true")
    if masked_text not in BOOLEAN_TEXT:
        raise ApiError("INVALID_PARAMETER", "masked must be true or false", 400)
    masked = BOOLEAN_TEXT[masked_text]

    conn = get_db()
    body, mimetype, filename = render_registrar_report(conn, fmt=fmt, status=status, masked=masked)
    detail = f"format={fmt}, masked={masked}" + (f", status={status}" if status else "")
    log_event(conn, g.user["user_id"], "EXPORT_REPORT", detail=detail)

    response = Response(body, status=200, mimetype=mimetype)
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


# ----- Clearance slips (Step 23, R15 & R4): signed token + QR code issuance and verification ------

@bp.get("/slip/<student_id>")
@login_required
def api_slip_issue(student_id):
    if not STUDENT_ID_PATTERN.fullmatch(student_id):
        raise ApiError("INVALID_STUDENT_ID", "Student number must look like 2026-12345", 400)
    require(can_view_student(g.user, student_id), "You may only access your own clearance slip")

    # Check for query parameters
    existing_only = request.args.get("existing")
    if existing_only is not None and existing_only.lower() not in ("true", "false"):
        raise ApiError("INVALID_PARAMETER", "existing must be true or false", 400)
    if request.args:
        # Unknown query parameter (any param other than "existing")
        unknown = set(request.args) - {"existing"}
        if unknown:
            raise ApiError("UNKNOWN_PARAMETER", f"Unknown parameter(s): {', '.join(sorted(unknown))}", 400)

    conn = get_db()
    existing_param = existing_only and existing_only.lower() == "true"
    slip = issue_clearance_slip(conn, student_id, _hmac_key(), existing_only=existing_param)
    if slip is None:
        raise ApiError("NOT_FOUND", "No such student", 404)
    log_event(conn, g.user["user_id"], "ISSUE_SLIP", student_id=student_id, detail=f"code={slip['short_code']}")
    return jsonify(slip)


@bp.post("/slip/verify")
@login_required
def api_slip_verify():
    require(g.user["role"] in ("staff", "admin"), "Only office staff or administrators may verify clearance slips")
    body = read_json_body(("token",))
    if not isinstance(body["token"], str):
        raise ApiError("INVALID_FIELDS", "token must be text", 400)

    conn = get_db()
    result = verify_clearance_slip(conn, body["token"], _hmac_key())
    log_event(
        conn,
        g.user["user_id"],
        "VERIFY_SLIP",
        student_id=result["student_id"],
        office_code=g.user["office_code"],
        detail=f"code={result['short_code']}, status={result['status']}",
    )
    return jsonify(result)


# ----- clearance deadline (Step 21, R6): the same for everybody, so any logged-in user may read it, admin may update it -----

@bp.get("/deadline")
@login_required
def api_deadline():
    unknown = set(request.args)
    if unknown:
        raise ApiError("UNKNOWN_PARAMETER", f"Unknown parameter(s): {', '.join(sorted(unknown))}", 400)
    try:
        calendar = deadline.load_holidays(current_app.config["HOLIDAYS_PATH"])
        period = deadline.load_period(current_app.config["PERIOD_PATH"])
    except deadline.CalendarError as error:
        current_app.logger.error("Deadline calendar problem: %s", error)      # the detail goes to the server log only
        raise ApiError("CALENDAR_UNAVAILABLE", "The deadline calendar is not set up correctly. Please tell the administrator.", 503)
    today = current_app.config.get("CLEARANCE_TODAY") or deadline.today_ph()
    return jsonify(deadline.deadline_status(period, calendar, today))


@bp.put("/deadline")
@login_required
def api_update_deadline():
    """Update the clearance period (admin only). Validates and writes to clearance_period.json."""
    require(can_view_admin_data(g.user), "Admins only")

    from datetime import date

    body = request.get_json(silent=True) or {}

    # Extract and validate label
    label = body.get("label", "Clearance period")
    if not isinstance(label, str) or not label.strip():
        raise ApiError("INVALID_PARAMETER", "label must be a non-empty string", 400)
    label = label.strip()[:80]  # Max 80 chars

    # Extract and validate start_date
    start_date = body.get("start_date")
    if not start_date:
        raise ApiError("INVALID_PARAMETER", "start_date is required", 400)
    if not isinstance(start_date, str):
        raise ApiError("INVALID_PARAMETER", "start_date must be a string", 400)
    if not deadline.DATE_PATTERN.fullmatch(start_date):
        raise ApiError("INVALID_PARAMETER", "start_date must look like YYYY-MM-DD", 400)
    try:
        parsed_start = date.fromisoformat(start_date)
    except ValueError:
        raise ApiError("INVALID_PARAMETER", "start_date is not a valid date", 400)

    # Extract and validate deadline_date (required for new format, working_days allowed for backward compat)
    deadline_date = body.get("deadline_date")
    working_days = body.get("working_days")  # Allowed but ignored

    if not deadline_date:
        raise ApiError("INVALID_PARAMETER", "deadline_date is required", 400)
    if not isinstance(deadline_date, str):
        raise ApiError("INVALID_PARAMETER", "deadline_date must be a string", 400)
    if not deadline.DATE_PATTERN.fullmatch(deadline_date):
        raise ApiError("INVALID_PARAMETER", "deadline_date must look like YYYY-MM-DD", 400)
    try:
        parsed_deadline = date.fromisoformat(deadline_date)
    except ValueError:
        raise ApiError("INVALID_PARAMETER", "deadline_date is not a valid date", 400)

    # Load holidays for validation
    try:
        calendar = deadline.load_holidays(current_app.config["HOLIDAYS_PATH"])
    except deadline.CalendarError as error:
        current_app.logger.error("Holiday file unavailable: %s", error)
        raise ApiError("CALENDAR_UNAVAILABLE", "The holiday calendar is not available. Please tell the administrator.", 503)

    # Validate deadline_date > start_date
    if not parsed_deadline > parsed_start:
        raise ApiError("INVALID_PARAMETER", "deadline_date must be after start_date", 400)

    # Validate deadline_date is a working day (Mon-Fri, not a holiday)
    if not deadline.is_working_day(parsed_deadline, calendar["days"]):
        raise ApiError("INVALID_PARAMETER", deadline.DEADLINE_ERROR, 400)

    # Write the new period file (only label, start_date, deadline_date - no working_days)
    import json
    from pathlib import Path
    period_data = {
        "label": label,
        "start_date": start_date,
        "deadline_date": deadline_date
    }
    period_path = Path(current_app.config["PERIOD_PATH"])
    try:
        period_path.write_text(json.dumps(period_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError as error:
        current_app.logger.error("Failed to write period file: %s", error)
        raise ApiError("INTERNAL_ERROR", "Could not save the deadline settings", 500)

    # Audit log the change
    from .audit import log_event
    log_event(
        get_db(),
        g.user["user_id"],
        "UPDATE_DEADLINE",
        detail=f"label={label!r}, start_date={start_date}, deadline_date={deadline_date}"
    )

    return jsonify({"status": "updated", "label": label, "start_date": start_date, "deadline_date": deadline_date})