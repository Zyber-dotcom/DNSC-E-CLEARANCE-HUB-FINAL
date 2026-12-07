"""Walks through login, tokens and permissions with the sample accounts, and shows the audit log."""
import os
from datetime import datetime, timedelta, timezone

from app import db
from app.auth import AuthError, authenticate, login, logout
from app.permissions import can_sign_off, can_view_admin_data, can_view_student


def attempt(label, action):
    try:
        print(f"  {label}: {action()}")
    except AuthError as error:
        print(f"  {label}: REFUSED [{error.code}] (HTTP {error.status})")


conn = db.get_connection()
try:
    student_pw = os.environ.get("SEED_STUDENT_PASSWORD", "")
    staff_pw = os.environ.get("SEED_STAFF_PASSWORD", "")
    admin_pw = os.environ.get("SEED_ADMIN_PASSWORD", "")

    print("1. Student login")
    attempt("wrong password   ", lambda: login(conn, "navarro.mark", "not-the-password"))
    attempt("unknown username ", lambda: login(conn, "nobody.here", "not-the-password"))
    session = login(conn, "navarro.mark", student_pw)
    token = session["token"]
    print(f"  correct password : OK, token {token[:6]}... expires {session['expires_at']}")

    print("\n2. What the token says about its owner")
    me = authenticate(conn, token)
    print(f"  {me['username']} is a {me['role']} for student {me['student_id']}")

    print("\n3. Student permissions")
    print(f"  view own clearance (2026-29417)   : {can_view_student(me, '2026-29417')}")
    print(f"  view Rhea Santos (2024-46072)     : {can_view_student(me, '2024-46072')}")
    print(f"  sign off at the Library           : {can_sign_off(me, 'LIBRARY')}")

    print("\n4. Staff and admin permissions")
    staff_session = login(conn, "staff_library", staff_pw)
    admin_session = login(conn, "admin1", admin_pw)
    staff = authenticate(conn, staff_session["token"])
    admin = authenticate(conn, admin_session["token"])
    print(f"  Library staff sign off at LIBRARY    : {can_sign_off(staff, 'LIBRARY')}")
    print(f"  Library staff sign off at ACCOUNTING : {can_sign_off(staff, 'ACCOUNTING')}")
    print(f"  Library staff view any student       : {can_view_student(staff, '2024-46072')}")
    print(f"  Admin sign off at LIBRARY            : {can_sign_off(admin, 'LIBRARY')}")
    print(f"  Admin sees imports/rejects/audit log : {can_view_admin_data(admin)}")
    print(f"  Library staff see admin data         : {can_view_admin_data(staff)}")

    print("\n5. Expiry and logout")
    later = datetime.now(timezone.utc) + timedelta(minutes=61)
    attempt("token used 61 minutes from now", lambda: authenticate(conn, token, now=later))
    session = login(conn, "navarro.mark", student_pw)
    logout(conn, session["token"])
    attempt("token used after logout        ", lambda: authenticate(conn, session["token"]))
    logout(conn, staff_session["token"])      # tidy up: close the sessions this demo opened
    logout(conn, admin_session["token"])

    print("\n6. Latest audit log entries")
    for row in conn.execute("SELECT a.created_at, COALESCE(u.username, '(unknown)') AS who, a.action, a.detail "
                            "FROM audit_log a LEFT JOIN users u ON u.user_id = a.user_id ORDER BY a.audit_id DESC LIMIT 8"):
        print(f"  {row['created_at']}  {row['who']:<16} {row['action']:<13} {row['detail'] or ''}")
finally:
    conn.close()