"""Saving the Registrar's official students into the Hub database."""
from datetime import datetime, timezone

UPSERT_SQL = """
INSERT INTO students (student_id, last_name, first_name, middle_initial, program_code,
                      program_name, year_level, email, reg_status, synced_at)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (student_id) DO UPDATE SET
    last_name      = excluded.last_name,
    first_name     = excluded.first_name,
    middle_initial = excluded.middle_initial,
    program_code   = excluded.program_code,
    program_name   = excluded.program_name,
    year_level     = excluded.year_level,
    email          = excluded.email,
    reg_status     = excluded.reg_status,
    synced_at      = excluded.synced_at
"""


def utc_now():
    """Current time in UTC, written like 2026-11-22T10:30:00Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sync_students(conn, students, now=None):
    """Insert new students and update existing ones. All-or-nothing.

    Returns a dict with how many rows were inserted and updated.
    """
    now = now or utc_now()
    existing = {row["student_id"] for row in conn.execute("SELECT student_id FROM students")}
    inserted = 0
    updated = 0

    with conn:  # commits if everything works, undoes everything if anything fails
        for s in students:
            conn.execute(UPSERT_SQL, (
                s["student_id"], s["last_name"], s["first_name"], s.get("middle_initial"),
                s["program_code"], s["program_name"], s["year_level"], s["email"],
                s["status"],  # the Registrar calls it "status"; our column is reg_status
                now,
            ))
            if s["student_id"] in existing:
                updated += 1
            else:
                inserted += 1

    return {"inserted": inserted, "updated": updated, "total": len(students)}