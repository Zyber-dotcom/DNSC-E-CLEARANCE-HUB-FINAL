"""Who may do what (role-based access control, R12).

Rules for the three roles:
  student - sees only their own clearance
  staff   - looks up any student; signs off or places holds ONLY at their own office
  admin   - sees everything (imports, rejects, audit log, reports) but does NOT sign students off
"""
from .auth import AuthError


def can_view_student(user, student_id):
    if user["role"] in ("staff", "admin"):
        return True
    return user["role"] == "student" and user["student_id"] == student_id


def can_sign_off(user, office_code):
    """Sign off or place a hold. Only staff of that same office; admins cannot (separation of duties)."""
    return user["role"] == "staff" and user["office_code"] == office_code


def can_view_office_holds(user, office_code):
    return user["role"] == "admin" or (user["role"] == "staff" and user["office_code"] == office_code)


def can_view_admin_data(user):
    """Import history, rejected records, audit log, and Registrar reports."""
    return user["role"] == "admin"


def require(allowed, message="You are not allowed to do that"):
    """Raise a 403 error unless `allowed` is true."""
    if not allowed:
        raise AuthError("FORBIDDEN", message, 403)