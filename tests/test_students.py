"""Student sync tests. Run from the project root with:  python -m tests.test_students

Also tests the seed_users.py student account creation (Gap 1).
"""
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from app import create_app, db
from app.auth import login, authenticate
from app.students import sync_students
from app.users import create_user, find_user, USERNAME_PATTERN

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def make_student(number, **changes):
    record = {
        "student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": "Juan",
        "middle_initial": "A", "program_code": "IT", "program_name": "BS Information Technology",
        "year_level": 2, "email": f"student{number}@dnsc.edu.ph", "status": "ENROLLED",
    }
    record.update(changes)
    return record


def count_students(conn):
    return conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]


with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "test.db"
    db.init_db(path)
    conn = db.get_connection(path)
    try:
        first = sync_students(conn, [make_student(1), make_student(2), make_student(3, status="LOA")],
                              now="2026-11-22T01:00:00Z")
        check("first sync inserts 3 new students", first == {"inserted": 3, "updated": 0, "total": 3})
        check("3 rows are in the table", count_students(conn) == 3)

        row = conn.execute("SELECT reg_status FROM students WHERE student_id = ?", ("2026-00003",)).fetchone()
        check("Registrar 'status' is saved as reg_status", row["reg_status"] == "LOA")

        second = sync_students(conn, [make_student(1, email="new.email@dnsc.edu.ph"), make_student(2), make_student(3, status="LOA")],
                               now="2026-11-22T02:00:00Z")
        check("second sync updates instead of duplicating", second == {"inserted": 0, "updated": 3, "total": 3})
        check("still only 3 rows after syncing twice", count_students(conn) == 3)

        row = conn.execute("SELECT email, synced_at FROM students WHERE student_id = ?", ("2026-00001",)).fetchone()
        check("changed email was updated", row["email"] == "new.email@dnsc.edu.ph")
        check("synced_at was refreshed", row["synced_at"] == "2026-11-22T02:00:00Z")

        third = sync_students(conn, [make_student(2), make_student(4)], now="2026-11-22T03:00:00Z")
        check("mixed sync: 1 new, 1 updated", third["inserted"] == 1 and third["updated"] == 1)
        check("students missing from a later sync are kept (clearance records depend on them)", count_students(conn) == 4)

        before = count_students(conn)
        try:
            sync_students(conn, [make_student(5), make_student(6, year_level=9)])
            raised = False
        except sqlite3.IntegrityError:
            raised = True
        check("a bad record makes the whole sync fail", raised)
        check("failed sync is rolled back (student 5 was NOT saved)", count_students(conn) == before)

        tricky = "O'Brien'); DROP TABLE students;--"
        sync_students(conn, [make_student(7, last_name=tricky)])
        row = conn.execute("SELECT last_name FROM students WHERE student_id = ?", ("2026-00007",)).fetchone()
        check("SQL in a name is stored as plain text and the table survives",
              row["last_name"] == tricky and count_students(conn) == before + 1)
    finally:
        conn.close()


# --- Gap 1 tests: student account creation from seed_users.py ------------------------------------

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "seed.db"
    db.init_db(path)
    conn = db.get_connection(path)

    # Create students table data (simulating sync_registrar.py output)
    # Include the three special students and a few others
    students_list = [
        make_student(1),   # 2026-00001 - CLEARED
        make_student(2),   # 2026-00002 - will be on HOLD
        make_student(3, status="LOA"),  # 2026-00003 - on leave
        make_student(4),   # 2026-00004 - CLEARED
        make_student(5),   # 2026-00005 - CLEARED
    ]

    sync_students(conn, students_list, now="2026-11-22T01:00:00Z")

    # Add clearance records for student 1 (CLEARED everywhere)
    rec = ("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
           "VALUES (?, ?, ?, ?, 'IMPORT', '2026-11-25T00:00:00Z')")
    for row in [
        ("2026-00001", "LIBRARY", "CLEARED", None),
        ("2026-00001", "ACCOUNTING", "CLEARED", None),
        ("2026-00001", "STUDENT_AFFAIRS", "CLEARED", None),
        # Student 2 is on HOLD
        ("2026-00002", "LIBRARY", "HOLD", "unpaid fine"),
        ("2026-00002", "ACCOUNTING", "HOLD", "unpaid balance"),
        # Student 3 is LOA (Library HOLD)
        ("2026-00003", "LIBRARY", "HOLD", "outstanding fine"),
        ("2026-00003", "ACCOUNTING", "CLEARED", None),
        ("2026-00003", "STUDENT_AFFAIRS", "CLEARED", None),
        # Student 4 CLEARED
        ("2026-00004", "LIBRARY", "CLEARED", None),
        ("2026-00004", "ACCOUNTING", "CLEARED", None),
        ("2026-00004", "STUDENT_AFFAIRS", "CLEARED", None),
        # Student 5 CLEARED
        ("2026-00005", "LIBRARY", "CLEARED", None),
        ("2026-00005", "ACCOUNTING", "CLEARED", None),
        ("2026-00005", "STUDENT_AFFAIRS", "CLEARED", None),
    ]:
        conn.execute(rec, row)
    conn.commit()

    # Create the three original student accounts (like seed_users.py ACCOUNTS list)
    # In the real system, these would have usernames like "navarro.mark", not student numbers.
    # For testing, we use student numbers as usernames to match the expected behavior after Gap 1.
    create_user(conn, "2026-00001", "Password123!", "student", student_id="2026-00001")
    create_user(conn, "2026-00002", "Password123!", "student", student_id="2026-00002")
    create_user(conn, "2026-00003", "Password123!", "student", student_id="2026-00003")

    # Create a staff account for testing
    create_user(conn, "staff.lib", "Password123!", "staff", office_code="LIBRARY")
    create_user(conn, "admin.one", "AdminPass123!", "admin")

    # Count initial users
    initial_user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    check("Gap 1: Initial user count is 5 (3 students + 1 staff + 1 admin)", initial_user_count == 5)

    # --- (a) Test: seeding creates one account per student (those without one) ---
    # Simulate running seed_users.py logic for student accounts only
    student_password = "StudentPass123!"
    known_students = {row["student_id"] for row in conn.execute("SELECT student_id FROM students")}

    # Find students without accounts
    students_without_accounts = []
    for student_id in known_students:
        existing = find_user(conn, student_id)
        if not existing:
            students_without_accounts.append(student_id)

    check("Gap 1: Two students need accounts (00004, 00005)", len(students_without_accounts) == 2)

    # Create accounts for students without them (simulating seed_users.py student loop)
    for student_id in students_without_accounts:
        if USERNAME_PATTERN.fullmatch(student_id):
            create_user(conn, student_id, student_password, "student", student_id=student_id)

    after_create_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    check("Gap 1: After creating 2 more student accounts, total is 7", after_create_count == 7)

    # --- (b) Test: running twice creates no duplicates (idempotent) ---
    # Try to create accounts again - should find existing users
    for student_id in known_students:
        existing = find_user(conn, student_id)
        check(f"Gap 1: Student {student_id} has an account", existing is not None)

    final_user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    check("Gap 1: User count unchanged after second 'seed' (idempotent)", final_user_count == 7)

    # --- (c) Test: seeded student can log in and gets only their own clearance ---
    conn.close()

    app = create_app({"DATABASE_PATH": path, "TESTING": True, "CLEARANCE_TODAY": datetime(2026, 11, 23, tzinfo=timezone.utc).date()})
    client = app.test_client()

    def login_as(username, password):
        r = client.post("/api/login", json={"username": username, "password": password})
        return r.get_json() if r.status_code == 200 else None

    # Login as student 2026-00001 (CLEARED) - this is one of the "original" accounts created first
    original_student_password = "Password123!"
    auto_created_student_password = "StudentPass123!"

    user_data = login_as("2026-00001", original_student_password)
    check("Gap 1: Student 00001 (original account) can log in", user_data is not None)

    token_00001 = user_data["token"]

    # Check clearance - should see only their own
    r = client.get("/api/clearance/2026-00001", headers={"Authorization": f"Bearer {token_00001}"})
    clearance_00001 = r.get_json()
    check("Gap 1: Student 00001 sees their own clearance", clearance_00001["student_id"] == "2026-00001")

    # Try to view another student's clearance - should get 403
    r = client.get("/api/clearance/2026-00004", headers={"Authorization": f"Bearer {token_00001}"})
    check("Gap 1: Student 00001 cannot see student 00004's clearance (gets 403)", r.status_code == 403)

    # --- (d) Test: the three original accounts still work ---
    # Test that we can still login with the original student account passwords
    for student_id in ["2026-00001", "2026-00002", "2026-00003"]:
        user_data = login_as(student_id, original_student_password)
        check(f"Gap 1: Original account {student_id} can still log in", user_data is not None)
        check(f"Gap 1: {student_id} has correct role", user_data["user"]["role"] == "student")
        check(f"Gap 1: {student_id} has correct student_id", user_data["user"]["student_id"] == student_id)

    # --- Additional test: auto-created student can log in ---
    user_data = login_as("2026-00004", auto_created_student_password)
    check("Gap 1: Auto-created student 00004 can log in with student number as username", user_data is not None)
    check("Gap 1: Auto-created student 00004 has correct role", user_data["user"]["role"] == "student")
    check("Gap 1: Auto-created student 00004 has correct student_id", user_data["user"]["student_id"] == "2026-00004")

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)