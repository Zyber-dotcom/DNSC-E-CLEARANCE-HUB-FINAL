"""Schema tests. Run from the project root with:  python -m tests.test_schema"""
import sqlite3
import sys
import tempfile
from pathlib import Path

from app import db

NOW = "2026-11-22T00:00:00"
EXPECTED_TABLES = {"students", "offices", "users", "clearance_records",
                   "import_batches", "reject_log", "audit_log"}
results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def is_rejected(conn, sql, params=()):
    """True if the database refuses the statement (a constraint was violated)."""
    try:
        conn.execute(sql, params)
        return False
    except sqlite3.IntegrityError:
        return True


CLEARANCE_SQL = ("INSERT INTO clearance_records "
                 "(student_id, office_code, status, reason, source, updated_at) "
                 "VALUES (?, ?, ?, ?, ?, ?)")
USER_SQL = "INSERT INTO users (username, password_hash, role, student_id, office_code) VALUES (?, ?, ?, ?, ?)"
BATCH_SQL = ("INSERT INTO import_batches (source, file_name, file_sha256, nonce, imported_at) "
             "VALUES (?, ?, ?, ?, ?)")

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "test.db"
    db.init_db(path)
    conn = db.get_connection(path)
    try:
        tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        check("all 7 tables exist", EXPECTED_TABLES <= tables)

        n_offices = conn.execute("SELECT COUNT(*) FROM offices").fetchone()[0]
        check("3 offices are created", n_offices == 3)

        conn.execute(
            "INSERT INTO students (student_id, last_name, first_name, middle_initial, program_code, "
            "program_name, year_level, email, reg_status, synced_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("2026-00001", "Doe", "Jane", "A", "IT", "BS Information Technology", 3,
             "jane.doe@dnsc.edu.ph", "ENROLLED", NOW))

        check("clearance for an unknown student is rejected (foreign key)",
              is_rejected(conn, CLEARANCE_SQL, ("9999-99999", "LIBRARY", "CLEARED", None, "IMPORT", NOW)))

        check("valid clearance row is accepted",
              not is_rejected(conn, CLEARANCE_SQL, ("2026-00001", "LIBRARY", "CLEARED", None, "IMPORT", NOW)))

        check("second row for the same student and office is rejected (composite key)",
              is_rejected(conn, CLEARANCE_SQL, ("2026-00001", "LIBRARY", "HOLD", "Late book", "MANUAL", NOW)))

        check("different office for the same student is accepted",
              not is_rejected(conn, CLEARANCE_SQL, ("2026-00001", "ACCOUNTING", "HOLD", "Unpaid 1,500.00", "IMPORT", NOW)))

        check("HOLD without a reason is rejected",
              is_rejected(conn, CLEARANCE_SQL, ("2026-00001", "STUDENT_AFFAIRS", "HOLD", None, "MANUAL", NOW)))

        check("invalid status value is rejected",
              is_rejected(conn, CLEARANCE_SQL, ("2026-00001", "STUDENT_AFFAIRS", "MAYBE", None, "MANUAL", NOW)))

        check("staff user without an office is rejected",
              is_rejected(conn, USER_SQL, ("staff1", "hash", "staff", None, None)))

        check("student user without a student_id is rejected",
              is_rejected(conn, USER_SQL, ("stud1", "hash", "student", None, None)))

        check("unknown role is rejected",
              is_rejected(conn, USER_SQL, ("boss", "hash", "superuser", None, None)))

        check("valid admin user is accepted",
              not is_rejected(conn, USER_SQL, ("admin1", "hash", "admin", None, None)))

        check("duplicate username is rejected",
              is_rejected(conn, USER_SQL, ("admin1", "hash", "admin", None, None)))

        check("first import batch is accepted",
              not is_rejected(conn, BATCH_SQL, ("LIBRARY", "a.xml", "abc", "nonce-1", NOW)))

        check("replayed nonce is rejected",
              is_rejected(conn, BATCH_SQL, ("LIBRARY", "a.xml", "abc", "nonce-1", NOW)))
    finally:
        conn.close()

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)