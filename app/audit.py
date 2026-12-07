"""The audit log: who did what, and when (R16)."""
from .students import utc_now


def _clean(text, limit=200):
    """Keep log details short and on one line so they cannot flood or fake log entries."""
    if text is None:
        return None
    return " ".join(str(text).split())[:limit]


def add_event(conn, user_id, action, student_id=None, office_code=None, detail=None, now=None):
    """Write one audit entry WITHOUT committing (the caller commits, so it can be part of a bigger transaction)."""
    conn.execute(
        "INSERT INTO audit_log (user_id, action, student_id, office_code, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, action, student_id, office_code, _clean(detail), now or utc_now()))


def log_event(conn, user_id, action, student_id=None, office_code=None, detail=None, now=None):
    """Write one audit entry and commit it."""
    with conn:
        add_event(conn, user_id, action, student_id, office_code, detail, now)