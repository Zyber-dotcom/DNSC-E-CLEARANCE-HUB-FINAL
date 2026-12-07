"""Clearance processing: turns the saved office records into one overall status per student."""
from .audit import add_event
from .students import utc_now

# One line per office, in display order.
# The last two columns say what to show when an office has NO record for a student.
OFFICE_RULES = [
    ("LIBRARY", "CLEARED", None),                           # never borrowed, so nothing is owed
    ("ACCOUNTING", "HOLD", "No accounting record on file"), # every student should have a balance on file
    ("STUDENT_AFFAIRS", "CLEARED", None),                   # no memberships or equipment, so nothing is owed
]
OFFICE_CODES = [code for code, _, _ in OFFICE_RULES]
OVERALL_STATUSES = ("CLEARED", "HOLD")


def display_name(student):
    """'Morales, Ana C.' (the middle initial is optional)."""
    middle = f" {student['middle_initial']}." if student["middle_initial"] else ""
    return f"{student['last_name']}, {student['first_name']}{middle}"


def _build_clearance(student, records, office_names):
    """Combine one student's saved records into the final answer. `records` maps office_code -> row."""
    offices = []
    for code, empty_status, empty_reason in OFFICE_RULES:
        record = records.get(code)
        offices.append({
            "office_code": code,
            "office_name": office_names.get(code, code),
            "status": record["status"] if record else empty_status,
            "reason": record["reason"] if record else empty_reason,
            "has_record": record is not None,
            "source": record["source"] if record else None,
            "updated_at": record["updated_at"] if record else None,
        })

    holds = [{"office_code": o["office_code"], "office_name": o["office_name"], "reason": o["reason"]}
             for o in offices if o["status"] == "HOLD"]

    return {
        "student_id": student["student_id"],
        "name": display_name(student),
        "program_code": student["program_code"],
        "year_level": student["year_level"],
        "registrar_status": student["reg_status"],
        "overall_status": "HOLD" if holds else "CLEARED",   # CLEARED only if every office is CLEARED
        "offices": offices,
        "holds": holds,
    }


def _load(conn, student_id=None):
    """Read students, their office records and the office names (3 queries, however many students)."""
    if student_id is None:
        students = conn.execute("SELECT * FROM students ORDER BY student_id").fetchall()
        record_rows = conn.execute("SELECT * FROM clearance_records").fetchall()
    else:
        students = conn.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchall()
        record_rows = conn.execute("SELECT * FROM clearance_records WHERE student_id = ?", (student_id,)).fetchall()
    records = {}
    for row in record_rows:
        records.setdefault(row["student_id"], {})[row["office_code"]] = row
    office_names = {r["office_code"]: r["office_name"] for r in conn.execute("SELECT * FROM offices")}
    return students, records, office_names


def get_student_clearance(conn, student_id):
    """The full clearance answer for one student, or None if the student is not in the masterlist."""
    students, records, office_names = _load(conn, student_id)
    if not students:
        return None
    return _build_clearance(students[0], records.get(student_id, {}), office_names)


def list_clearances(conn, overall=None, hold_office=None):
    """Clearance answers for all students. Optional filters: overall status, or 'has a HOLD at this office'."""
    if overall is not None and overall not in OVERALL_STATUSES:
        raise ValueError(f"overall must be one of {OVERALL_STATUSES}")
    if hold_office is not None and hold_office not in OFFICE_CODES:
        raise ValueError(f"hold_office must be one of {OFFICE_CODES}")

    students, records, office_names = _load(conn)
    results = [_build_clearance(s, records.get(s["student_id"], {}), office_names) for s in students]
    if overall is not None:
        results = [c for c in results if c["overall_status"] == overall]
    if hold_office is not None:
        results = [c for c in results if any(h["office_code"] == hold_office for h in c["holds"])]
    return results


def summarize(clearances):
    """Counts for dashboards and daily summaries."""
    holds_by_office = {code: 0 for code in OFFICE_CODES}
    for c in clearances:
        for hold in c["holds"]:
            holds_by_office[hold["office_code"]] += 1
    on_hold = sum(1 for c in clearances if c["overall_status"] == "HOLD")
    return {"students": len(clearances), "cleared": len(clearances) - on_hold,
            "hold": on_hold, "holds_by_office": holds_by_office}


# A manual decision by office staff. Same row as an import would write, but source = 'MANUAL', so later
# imports leave it alone (see UPSERT_CLEARANCE in importers/store.py).
UPSERT_MANUAL = """
INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at, updated_by)
VALUES (?, ?, ?, ?, 'MANUAL', ?, ?)
ON CONFLICT (student_id, office_code) DO UPDATE SET
    status     = excluded.status,
    reason     = excluded.reason,
    source     = 'MANUAL',
    updated_at = excluded.updated_at,
    updated_by = excluded.updated_by
"""


def set_office_status(conn, user_id, student_id, office_code, status, reason=None, now=None):
    """Staff sign off (status CLEARED, reason None) or place a hold (status HOLD, reason required).

    The record and its audit entry are saved in ONE transaction: both happen or neither does.
    The caller must already have checked permission and that the student exists.
    Returns the previous status ('NONE' if the office had no record yet).
    """
    if status not in OVERALL_STATUSES:
        raise ValueError(f"status must be one of {OVERALL_STATUSES}")
    if office_code not in OFFICE_CODES:
        raise ValueError(f"office_code must be one of {OFFICE_CODES}")
    if status == "HOLD" and not reason:
        raise ValueError("a hold needs a reason")
    if status == "CLEARED":
        reason = None
    now = now or utc_now()

    with conn:
        previous = conn.execute("SELECT status FROM clearance_records WHERE student_id = ? AND office_code = ?",
                                (student_id, office_code)).fetchone()
        previous = previous["status"] if previous else "NONE"
        conn.execute(UPSERT_MANUAL, (student_id, office_code, status, reason, now, user_id))
        action = "SIGNOFF" if status == "CLEARED" else "HOLD_PLACED"
        detail = f"{previous} -> {status}" + (f": {reason}" if reason else "")
        add_event(conn, user_id, action, student_id=student_id, office_code=office_code, detail=detail, now=now)
    return previous