"""Creates sample accounts for each role. Passwords come from .env, never from code."""
import os

from app import db
from app.users import create_user, find_user, USERNAME_PATTERN

# (username, name of the .env variable holding the password, role, office, student number)
ACCOUNTS = [
    ("admin1", "SEED_ADMIN_PASSWORD", "admin", None, None),
    ("staff_library", "SEED_STAFF_PASSWORD", "staff", "LIBRARY", None),
    ("staff_accounting", "SEED_STAFF_PASSWORD", "staff", "ACCOUNTING", None),
    ("staff_affairs", "SEED_STAFF_PASSWORD", "staff", "STUDENT_AFFAIRS", None),
    ("navarro.mark", "SEED_STUDENT_PASSWORD", "student", None, "2026-29417"),   # CLEARED everywhere
    ("santos.rhea", "SEED_STUDENT_PASSWORD", "student", None, "2024-46072"),    # HOLD at two offices
    ("morales.ana", "SEED_STUDENT_PASSWORD", "student", None, "2025-81367"),    # on leave, Library HOLD
]

db.init_db()
conn = db.get_connection()
try:
    known_students = {row["student_id"] for row in conn.execute("SELECT student_id FROM students")}
    for username, env_name, role, office, student_id in ACCOUNTS:
        password = os.environ.get(env_name)
        if not password:
            print(f"[SKIP] {username}: {env_name} is not set in .env")
            continue
        if find_user(conn, username):
            print(f"[EXISTS] {username}")
            continue
        if student_id and student_id not in known_students:
            print(f"[SKIP] {username}: student {student_id} is not in the database yet (run sync_registrar.py first)")
            continue
        try:
            create_user(conn, username, password, role, student_id=student_id, office_code=office)
            print(f"[CREATED] {username} ({role}, {office or student_id or 'all offices'})")
        except ValueError as error:
            print(f"[REJECTED] {username}: {error}")

    # Create student accounts for all students in the database who don't have one yet.
    # Student number is used as username (e.g., "2026-29417"). The pattern accepts this format.
    student_password = os.environ.get("SEED_STUDENT_PASSWORD")
    if student_password:
        for student_id in known_students:
            # Skip if already has a user account with a student_id
            existing = conn.execute(
                "SELECT username FROM users WHERE student_id = ?", (student_id,)
            ).fetchone()
            if existing:
                print(f"[EXISTS] {student_id}")
                continue
            # Try to create account with student number as username
            # The USERNAME_PATTERN allows "2026-29417" format with hyphens
            if USERNAME_PATTERN.fullmatch(student_id):
                try:
                    create_user(conn, student_id, student_password, "student", student_id=student_id)
                    print(f"[CREATED] {student_id} (student)")
                except ValueError as error:
                    print(f"[SKIP] {student_id}: {error}")
            else:
                print(f"[SKIP] {student_id}: username pattern does not allow student number")
    else:
        print("[SKIP] Student accounts: SEED_STUDENT_PASSWORD is not set in .env")

    print("\nUsers in the database:")
    for row in conn.execute("SELECT username, role, office_code, student_id, password_hash FROM users ORDER BY user_id"):
        # Show only the method and iteration count, never the hash itself.
        print(f"  {row['username']:<18} {row['role']:<8} {row['office_code'] or row['student_id'] or '-':<16} {row['password_hash'].split('$')[0]}")
finally:
    conn.close()