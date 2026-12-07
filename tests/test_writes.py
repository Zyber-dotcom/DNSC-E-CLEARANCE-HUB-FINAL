"""Hub API tests (part 2: sign-off and hold). Run from the project root with:  python -m tests.test_writes"""
import logging
import sqlite3
import sys
import tempfile
from pathlib import Path

from app import create_app, db
from app.clearance import set_office_status
from app.importers.store import UPSERT_CLEARANCE
from app.students import sync_students
from app.users import create_user

logging.disable(logging.CRITICAL)

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def student(number):
    return {"student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": f"Juan{number}", "middle_initial": "A",
            "program_code": "IT", "program_name": "BS Information Technology", "year_level": 2,
            "email": f"s{number}@dnsc.edu.ph", "status": "ENROLLED"}


PASSWORD = "Str0ng-Pass!"
SQL_RECORD = ("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
              "VALUES (?, ?, ?, ?, 'IMPORT', '2026-11-23T00:00:00Z')")

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    path = Path(tmp) / "writes.db"
    db.init_db(path)
    conn = db.get_connection(path)
    sync_students(conn, [student(1), student(2), student(3), student(4)])
    for row in [("2026-00001", "LIBRARY", "CLEARED", None), ("2026-00001", "ACCOUNTING", "CLEARED", None),
                ("2026-00002", "LIBRARY", "HOLD", "1 unreturned book(s)"), ("2026-00002", "ACCOUNTING", "HOLD", "unpaid balance of PHP 9,200.00"),
                ("2026-00003", "LIBRARY", "CLEARED", None), ("2026-00003", "ACCOUNTING", "CLEARED", None)]:
        conn.execute(SQL_RECORD, row)
    conn.commit()
    create_user(conn, "stud.two", PASSWORD, "student", student_id="2026-00002")
    lib_id = create_user(conn, "staff.lib", PASSWORD, "staff", office_code="LIBRARY")
    acc_id = create_user(conn, "staff.acc", PASSWORD, "staff", office_code="ACCOUNTING")
    aff_id = create_user(conn, "staff.aff", PASSWORD, "staff", office_code="STUDENT_AFFAIRS")
    create_user(conn, "admin.one", PASSWORD, "admin")
    conn.close()

    app = create_app({"DATABASE_PATH": path, "TESTING": True})
    client = app.test_client()

    def call(method, url, token=None, **kwargs):
        headers = kwargs.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return client.open(url, method=method, headers=headers, **kwargs)

    def code(response):
        return (response.get_json(silent=True) or {}).get("error", {}).get("code")

    tokens = {n: call("POST", "/api/login", json={"username": n, "password": PASSWORD}).get_json()["token"]
              for n in ("stud.two", "staff.lib", "staff.acc", "staff.aff", "admin.one")}

    def signoff(sid, office, token, body=None):
        return call("POST", f"/api/clearance/{sid}/{office}/signoff", token=token, json={} if body is None else body)

    def hold(sid, office, token, body):
        return call("POST", f"/api/clearance/{sid}/{office}/hold", token=token, json=body)

    def record(sid, office):
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        row = c.execute("SELECT * FROM clearance_records WHERE student_id=? AND office_code=?", (sid, office)).fetchone()
        c.close()
        return row

    def audit_rows(action):
        return sqlite3.connect(path).execute(
            "SELECT user_id, student_id, office_code, detail FROM audit_log WHERE action=?", (action,)).fetchall()

    def count(table):
        return sqlite3.connect(path).execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    # --- sign-off ------------------------------------------------------------------------------
    r = signoff("2026-00002", "LIBRARY", tokens["staff.lib"])
    body = r.get_json()
    lib = next(o for o in body["offices"] if o["office_code"] == "LIBRARY")
    check("Library staff sign off a student whose imported record says HOLD (200, office now CLEARED)",
          r.status_code == 200 and lib["status"] == "CLEARED" and lib["reason"] is None)
    row = record("2026-00002", "LIBRARY")
    check("the record is now a MANUAL decision with the staff member's id and no reason",
          row["source"] == "MANUAL" and row["updated_by"] == lib_id and row["reason"] is None and row["updated_at"].endswith("Z"))
    acc = next(o for o in body["offices"] if o["office_code"] == "ACCOUNTING")
    check("the answer still hides the Accounting details from Library staff",
          acc["reason"] == "Details are held by the Accounting / Cashier office" and "9,200" not in str(body))
    check("the student is still on HOLD overall because Accounting is on hold", body["overall_status"] == "HOLD")
    check("the sign-off is audit-logged with who, which student, which office and old -> new status",
          audit_rows("SIGNOFF") == [(lib_id, "2026-00002", "LIBRARY", "HOLD -> CLEARED")])

    # --- imports never overwrite a manual decision -----------------------------------------------
    c = db.get_connection(path)
    with c:
        outcome = c.execute(UPSERT_CLEARANCE, ("2026-00002", "LIBRARY", "HOLD", "1 unreturned book(s)", "2026-11-24T00:00:00Z"))
    c.close()
    check("a later import does not overwrite the manual sign-off",
          outcome.rowcount == 0 and record("2026-00002", "LIBRARY")["status"] == "CLEARED")

    # --- all three offices cleared ---------------------------------------------------------------
    r = signoff("2026-00002", "ACCOUNTING", tokens["staff.acc"])
    check("Accounting staff sign off their own office and the student becomes CLEARED overall",
          r.status_code == 200 and r.get_json()["overall_status"] == "CLEARED")

    # --- hold ------------------------------------------------------------------------------------
    r = hold("2026-00001", "LIBRARY", tokens["staff.lib"], {"reason": "  Lost   book:\nIntro to IT  "})
    body = r.get_json()
    check("Library staff place a hold with a reason (200); whitespace is tidied",
          r.status_code == 200 and body["overall_status"] == "HOLD" and body["holds"][0]["reason"] == "Lost book: Intro to IT")
    row = record("2026-00001", "LIBRARY")
    check("the hold is saved as MANUAL with the staff member's id",
          row["status"] == "HOLD" and row["source"] == "MANUAL" and row["updated_by"] == lib_id)
    check("the hold is audit-logged as HOLD_PLACED with the reason",
          audit_rows("HOLD_PLACED") == [(lib_id, "2026-00001", "LIBRARY", "CLEARED -> HOLD: Lost book: Intro to IT")])
    c = db.get_connection(path)
    with c:
        outcome = c.execute(UPSERT_CLEARANCE, ("2026-00001", "LIBRARY", "CLEARED", None, "2026-11-24T00:00:00Z"))
    c.close()
    check("a later import does not overwrite a manual hold either", outcome.rowcount == 0 and record("2026-00001", "LIBRARY")["status"] == "HOLD")

    # --- Student Affairs has no import: staff create its records by hand ----------------------------
    r = hold("2026-00004", "STUDENT_AFFAIRS", tokens["staff.aff"], {"reason": "Unreturned projector"})
    check("Student Affairs staff place a hold where no record existed (200)", r.status_code == 200 and record("2026-00004", "STUDENT_AFFAIRS")["status"] == "HOLD")
    check("the audit entry says the office had NONE before", ("NONE -> HOLD: Unreturned projector") in [a[3] for a in audit_rows("HOLD_PLACED")])
    r = signoff("2026-00004", "STUDENT_AFFAIRS", tokens["staff.aff"])
    check("Student Affairs staff then sign the same student off (200)", r.status_code == 200 and record("2026-00004", "STUDENT_AFFAIRS")["status"] == "CLEARED")

    # --- repeating an action is not an error ---------------------------------------------------------
    before = len(audit_rows("SIGNOFF"))
    r = signoff("2026-00004", "STUDENT_AFFAIRS", tokens["staff.aff"])
    check("signing off an already CLEARED office succeeds again (200) and is logged", r.status_code == 200 and len(audit_rows("SIGNOFF")) == before + 1)

    # --- who may write -------------------------------------------------------------------------------
    snapshot = (count("clearance_records"), count("audit_log"))
    check("Library staff cannot sign off at ANOTHER office (403)", signoff("2026-00003", "ACCOUNTING", tokens["staff.lib"]).status_code == 403)
    check("Library staff cannot place a hold at ANOTHER office (403)", hold("2026-00003", "ACCOUNTING", tokens["staff.lib"], {"reason": "x"}).status_code == 403)
    check("an admin cannot sign off (separation of duties, 403)", signoff("2026-00003", "LIBRARY", tokens["admin.one"]).status_code == 403)
    check("an admin cannot place a hold (403)", hold("2026-00003", "LIBRARY", tokens["admin.one"], {"reason": "x"}).status_code == 403)
    check("a student cannot sign themselves off (403)", signoff("2026-00002", "LIBRARY", tokens["stud.two"]).status_code == 403)
    check("no token gives 401", call("POST", "/api/clearance/2026-00003/LIBRARY/signoff", json={}).status_code == 401)
    check("refused requests change nothing: no new records and no new audit entries", (count("clearance_records"), count("audit_log")) == snapshot)

    # --- anti-enumeration: permission before lookup --------------------------------------------------
    r = signoff("2026-00999", "LIBRARY", tokens["staff.lib"])
    check("staff of the right office signing off an unknown student gets 404 NOT_FOUND", r.status_code == 404 and code(r) == "NOT_FOUND")
    r = signoff("2026-00999", "ACCOUNTING", tokens["staff.lib"])
    check("the wrong office gets 403 for an unknown student too (existence is not revealed)", r.status_code == 403)
    check("an unknown student gets no record and no audit entry", count("clearance_records") == snapshot[0] and count("audit_log") == snapshot[1])

    # --- input checks --------------------------------------------------------------------------------
    for bad, description in (("abc", "letters"), ("2026-1234", "too short"), ("x'; DROP TABLE students;--", "SQL injection"),
                             ("２０２６-００００１", "full-width digits")):
        r = signoff(bad, "LIBRARY", tokens["staff.lib"])
        check(f"a malformed student number is refused ({description})", r.status_code in (400, 404) and r.status_code != 500)
    r = signoff("2026-00003", "CANTEEN", tokens["staff.lib"])
    check("an unknown office gives 400 INVALID_OFFICE", r.status_code == 400 and code(r) == "INVALID_OFFICE")
    check("lower-case office codes are refused (400)", signoff("2026-00003", "library", tokens["staff.lib"]).status_code == 400)
    check("sign-off with an extra field gives 400 INVALID_FIELDS", code(signoff("2026-00003", "LIBRARY", tokens["staff.lib"], {"reason": "x"})) == "INVALID_FIELDS")
    check("sign-off without a JSON body gives 415", call("POST", "/api/clearance/2026-00003/LIBRARY/signoff", token=tokens["staff.lib"]).status_code == 415)
    check("hold without a reason gives 400 INVALID_FIELDS", code(hold("2026-00003", "LIBRARY", tokens["staff.lib"], {})) == "INVALID_FIELDS")
    check("hold with an extra field gives 400 INVALID_FIELDS", code(hold("2026-00003", "LIBRARY", tokens["staff.lib"], {"reason": "x", "status": "CLEARED"})) == "INVALID_FIELDS")
    check("hold with a reason that is not text gives 400", hold("2026-00003", "LIBRARY", tokens["staff.lib"], {"reason": 123}).status_code == 400)
    for bad_reason, description in (("", "empty"), ("   \n ", "blank"), ("x" * 201, "201 characters"), ("bad\x00reason", "control character")):
        r = hold("2026-00003", "LIBRARY", tokens["staff.lib"], {"reason": bad_reason})
        check(f"a bad hold reason is refused with 400 INVALID_REASON ({description})", r.status_code == 400 and code(r) == "INVALID_REASON")
    check("a hold reason of exactly 200 characters is accepted", hold("2026-00003", "LIBRARY", tokens["staff.lib"], {"reason": "y" * 200}).status_code == 200)
    r = hold("2026-00003", "LIBRARY", tokens["staff.lib"], {"reason": "x'; DROP TABLE students;--"})
    check("SQL injection in the reason is stored as plain text and the students table survives",
          r.status_code == 200 and record("2026-00003", "LIBRARY")["reason"] == "x'; DROP TABLE students;--" and count("students") == 4)

    # --- all-or-nothing ------------------------------------------------------------------------------
    c = db.get_connection(path)
    before_row = tuple(record("2026-00003", "ACCOUNTING"))
    before_audit = count("audit_log")
    try:
        set_office_status(c, 99999, "2026-00003", "ACCOUNTING", "HOLD", "should not be saved")   # user 99999 does not exist
        failed = False
    except sqlite3.IntegrityError:
        failed = True
    c.close()
    check("if the write fails halfway, nothing is saved (no record change, no audit entry)",
          failed and tuple(record("2026-00003", "ACCOUNTING")) == before_row and count("audit_log") == before_audit)

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)