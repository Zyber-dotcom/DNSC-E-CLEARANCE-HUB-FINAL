"""Login, token and permission tests. Run from the project root with:  python -m tests.test_auth"""
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import db
from app.auth import AuthError, authenticate, hash_token, login, logout, purge_expired
from app.permissions import (
    can_sign_off, can_view_admin_data, can_view_office_holds, can_view_student, require,
)
from app.students import sync_students
from app.users import create_user

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def auth_error(func, *args, **kwargs):
    """Return (code, status) of the AuthError raised, or ('OK', None) if nothing was raised."""
    try:
        func(*args, **kwargs)
    except AuthError as error:
        return error.code, error.status
    return "OK", None


def student(number):
    return {"student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": "Juan", "middle_initial": "A",
            "program_code": "IT", "program_name": "BS Information Technology", "year_level": 2,
            "email": f"s{number}@dnsc.edu.ph", "status": "ENROLLED"}


PASSWORD = "Str0ng-Pass!"
T0 = datetime(2026, 11, 23, 9, 0, 0, tzinfo=timezone.utc)   # a fixed "now" so expiry tests are exact

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    path = Path(tmp) / "a.db"
    db.init_db(path)
    conn = db.get_connection(path)
    sync_students(conn, [student(1), student(2)])
    create_user(conn, "stud.one", PASSWORD, "student", student_id="2026-00001")
    create_user(conn, "stud.two", PASSWORD, "student", student_id="2026-00002")
    create_user(conn, "staff.lib", PASSWORD, "staff", office_code="LIBRARY")
    create_user(conn, "staff.acc", PASSWORD, "staff", office_code="ACCOUNTING")
    create_user(conn, "admin.one", PASSWORD, "admin")

    # --- login ------------------------------------------------------------------
    result = login(conn, "stud.one", PASSWORD, now=T0)
    token = result["token"]
    check("correct login returns a token, the user's role, and an expiry 60 minutes ahead",
          len(token) >= 40 and result["user"]["role"] == "student" and result["expires_at"] == "2026-11-23T10:00:00Z")
    check("the login result never contains the password hash", "password_hash" not in result["user"] and "pbkdf2" not in str(result))
    stored = conn.execute("SELECT token_hash FROM auth_tokens").fetchall()
    check("the database stores only a fingerprint of the token, never the token itself",
          len(stored) == 1 and stored[0]["token_hash"] == hash_token(token) and stored[0]["token_hash"] != token
          and conn.execute("SELECT COUNT(*) FROM auth_tokens WHERE token_hash = ?", (token,)).fetchone()[0] == 0)
    check("two logins give two different tokens", login(conn, "stud.one", PASSWORD, now=T0)["token"] != token)

    wrong = auth_error(login, conn, "stud.one", "wrong-password", T0)
    unknown = auth_error(login, conn, "nobody.here", PASSWORD, T0)
    check("wrong password is refused with 401 INVALID_CREDENTIALS", wrong == ("INVALID_CREDENTIALS", 401))
    check("unknown username gets exactly the same answer as a wrong password (no username guessing)", unknown == wrong)
    try:
        login(conn, "stud.one", "wrong-password", now=T0)
    except AuthError as error:
        message_wrong = str(error)
    try:
        login(conn, "nobody.here", "wrong-password", now=T0)
    except AuthError as error:
        message_unknown = str(error)
    check("the error text is identical for both cases", message_wrong == message_unknown)

    users_before = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    check("SQL injection in the username is refused and the users table is intact",
          auth_error(login, conn, "admin.one' OR '1'='1", "x", T0) == ("INVALID_CREDENTIALS", 401)
          and auth_error(login, conn, "x'; DROP TABLE users;--", "x", T0) == ("INVALID_CREDENTIALS", 401)
          and conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == users_before)
    check("SQL injection in the password does not log anyone in",
          auth_error(login, conn, "admin.one", "' OR '1'='1", T0) == ("INVALID_CREDENTIALS", 401))
    check("malformed input (nothing, wrong types, a 10,000-character password) is refused without crashing",
          all(auth_error(login, conn, u, p, T0) == ("INVALID_CREDENTIALS", 401)
              for u, p in [(None, None), ("", ""), (123, PASSWORD), ("stud.one", None), ("stud.one", "x" * 10000), ("stud.one", "")]))

    failed = conn.execute("SELECT * FROM audit_log WHERE action = 'LOGIN_FAILED'").fetchall()
    check("every failed login is written to the audit log",
          len(failed) >= 8 and all(r["created_at"] for r in failed))
    check("the audit log never contains a password",
          not any("wrong-password" in (r["detail"] or "") or PASSWORD in (r["detail"] or "")
                  for r in conn.execute("SELECT detail FROM audit_log").fetchall()))
    ok = conn.execute("SELECT * FROM audit_log WHERE action = 'LOGIN_OK'").fetchall()
    check("successful logins are logged with the user", len(ok) == 2 and ok[0]["user_id"] is not None)

    # --- tokens ---------------------------------------------------------------------
    me = authenticate(conn, token, now=T0 + timedelta(minutes=5))
    check("a valid token identifies its owner, with role and student number",
          me["username"] == "stud.one" and me["role"] == "student" and me["student_id"] == "2026-00001")
    check("a token still works one minute before it expires", authenticate(conn, token, now=T0 + timedelta(minutes=59))["username"] == "stud.one")
    check("no token gives 401 TOKEN_MISSING",
          auth_error(authenticate, conn, None) == ("TOKEN_MISSING", 401) and auth_error(authenticate, conn, "") == ("TOKEN_MISSING", 401))
    check("a made-up token gives 401 TOKEN_INVALID", auth_error(authenticate, conn, "A" * 43) == ("TOKEN_INVALID", 401))
    check("SQL injection in a token is refused", auth_error(authenticate, conn, "' OR '1'='1") == ("TOKEN_INVALID", 401))
    flipped = token[:-1] + ("A" if token[-1] != "A" else "B")
    check("a token with one character changed is refused", auth_error(authenticate, conn, flipped) == ("TOKEN_INVALID", 401))

    old = login(conn, "staff.lib", PASSWORD, now=T0)["token"]
    check("an expired token gives 401 TOKEN_EXPIRED", auth_error(authenticate, conn, old, T0 + timedelta(minutes=61)) == ("TOKEN_EXPIRED", 401))
    check("an expired token is deleted when it is noticed",
          conn.execute("SELECT COUNT(*) FROM auth_tokens WHERE token_hash = ?", (hash_token(old),)).fetchone()[0] == 0)
    check("an expired token cannot be used again (now simply invalid)",
          auth_error(authenticate, conn, old, T0) == ("TOKEN_INVALID", 401))

    # --- logout ------------------------------------------------------------------------
    second = login(conn, "stud.one", PASSWORD, now=T0)["token"]
    logout(conn, second, now=T0 + timedelta(minutes=1))
    check("after logout the token stops working immediately", auth_error(authenticate, conn, second, T0 + timedelta(minutes=2)) == ("TOKEN_INVALID", 401))
    check("logging out one session leaves the user's other session working", authenticate(conn, token, now=T0 + timedelta(minutes=2))["username"] == "stud.one")
    check("logout is written to the audit log", conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'LOGOUT'").fetchone()[0] == 1)

    short = login(conn, "stud.two", PASSWORD, now=T0, ttl_minutes=1)["token"]
    removed = purge_expired(conn, now=T0 + timedelta(minutes=30))
    check("purge removes only the expired tokens",
          removed >= 1 and auth_error(authenticate, conn, short, T0 + timedelta(minutes=2)) == ("TOKEN_INVALID", 401)
          and authenticate(conn, token, now=T0 + timedelta(minutes=30))["username"] == "stud.one")

    # --- permissions ---------------------------------------------------------------------
    s1 = authenticate(conn, token, now=T0 + timedelta(minutes=3))
    staff_lib = authenticate(conn, login(conn, "staff.lib", PASSWORD, now=T0)["token"], now=T0)
    staff_acc = authenticate(conn, login(conn, "staff.acc", PASSWORD, now=T0)["token"], now=T0)
    admin = authenticate(conn, login(conn, "admin.one", PASSWORD, now=T0)["token"], now=T0)

    check("a student can view their own clearance", can_view_student(s1, "2026-00001"))
    check("a student can NOT view another student's clearance", not can_view_student(s1, "2026-00002"))
    check("staff and admin can look up any student", can_view_student(staff_lib, "2026-00002") and can_view_student(admin, "2026-00002"))
    check("staff can sign off or place a hold at their own office only",
          can_sign_off(staff_lib, "LIBRARY") and not can_sign_off(staff_lib, "ACCOUNTING") and can_sign_off(staff_acc, "ACCOUNTING")
          and not can_sign_off(staff_acc, "LIBRARY"))
    check("a student cannot sign off or place holds", not can_sign_off(s1, "LIBRARY"))
    check("an admin cannot sign off or place holds (separation of duties)", not can_sign_off(admin, "LIBRARY"))
    check("only an admin sees imports, rejects, the audit log and reports",
          can_view_admin_data(admin) and not can_view_admin_data(staff_lib) and not can_view_admin_data(s1))
    check("an office's hold list is visible to its own staff and to admins only",
          can_view_office_holds(staff_lib, "LIBRARY") and not can_view_office_holds(staff_lib, "ACCOUNTING")
          and can_view_office_holds(admin, "ACCOUNTING") and not can_view_office_holds(s1, "LIBRARY"))
    check("a failed permission raises 403 FORBIDDEN", auth_error(require, can_sign_off(s1, "LIBRARY")) == ("FORBIDDEN", 403))
    check("a passed permission raises nothing", auth_error(require, can_view_student(s1, "2026-00001")) == ("OK", None))
    check("a role claimed by a client does not matter: the role always comes from the database",
          authenticate(conn, token, now=T0 + timedelta(minutes=3))["role"] == "student")
    conn.close()

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)