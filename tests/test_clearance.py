"""Clearance processing tests. Run from the project root with:  python -m tests.test_clearance"""
import json
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from app import config, db
from app.clearance import OFFICE_CODES, get_student_clearance, list_clearances, summarize
from app.importers.pipeline import import_accounting_file, import_library_file
from app.manifest import build_manifest, manifest_path_for
from app.students import sync_students

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def student(number, status="ENROLLED", middle="A"):
    return {"student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": "Juan",
            "middle_initial": middle, "program_code": "IT", "program_name": "BS Information Technology",
            "year_level": 2, "email": f"s{number}@dnsc.edu.ph", "status": status}


def put(conn, number, office, status, reason=None, source="IMPORT"):
    conn.execute("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
                 "VALUES (?, ?, ?, ?, ?, '2026-11-22T00:00:00Z')", (f"2026-{number:05d}", office, status, reason, source))
    conn.commit()


def sid(number):
    return f"2026-{number:05d}"


def office(clearance, code):
    return next(o for o in clearance["offices"] if o["office_code"] == code)


with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "a.db"
    db.init_db(path)
    conn = db.get_connection(path)
    sync_students(conn, [student(1), student(2), student(3), student(4), student(5),
                         student(6, status="LOA"), student(7, middle=None)])

    put(conn, 1, "LIBRARY", "CLEARED");  put(conn, 1, "ACCOUNTING", "CLEARED")
    put(conn, 2, "LIBRARY", "HOLD", "1 unreturned book(s)");  put(conn, 2, "ACCOUNTING", "CLEARED")
    put(conn, 3, "LIBRARY", "CLEARED");  put(conn, 3, "ACCOUNTING", "HOLD", "unpaid balance of PHP 1,500.00")
    put(conn, 4, "LIBRARY", "HOLD", "unpaid library fine of PHP 10.00");  put(conn, 4, "ACCOUNTING", "HOLD", "unpaid balance of PHP 9,200.00")
    # student 5 has no records at all
    put(conn, 6, "ACCOUNTING", "CLEARED")                      # on leave of absence, Accounting only
    put(conn, 7, "LIBRARY", "CLEARED"); put(conn, 7, "ACCOUNTING", "CLEARED")
    put(conn, 7, "STUDENT_AFFAIRS", "HOLD", "Unreturned equipment: projector", source="MANUAL")

    c1, c2, c3, c4, c5, c6, c7 = (get_student_clearance(conn, sid(n)) for n in range(1, 8))

    check("offices are always listed in the same order", [o["office_code"] for o in c1["offices"]] == ["LIBRARY", "ACCOUNTING", "STUDENT_AFFAIRS"])
    check("every office CLEARED gives overall CLEARED with no holds", c1["overall_status"] == "CLEARED" and c1["holds"] == [])
    check("a Library HOLD makes the overall status HOLD, with its reason",
          c2["overall_status"] == "HOLD" and c2["holds"] == [{"office_code": "LIBRARY", "office_name": "Library", "reason": "1 unreturned book(s)"}])
    check("the other office stays CLEARED when only one office has a HOLD (no overwriting)",
          office(c2, "ACCOUNTING")["status"] == "CLEARED" and office(c3, "LIBRARY")["status"] == "CLEARED")
    check("an Accounting HOLD makes the overall status HOLD", c3["overall_status"] == "HOLD" and c3["holds"][0]["office_code"] == "ACCOUNTING")
    check("two offices on HOLD list both reasons",
          c4["overall_status"] == "HOLD" and [h["office_code"] for h in c4["holds"]] == ["LIBRARY", "ACCOUNTING"]
          and all(h["reason"] for h in c4["holds"]))

    conn.execute("UPDATE clearance_records SET status='HOLD', reason='changed' WHERE student_id=? AND office_code='LIBRARY'", (sid(1),))
    conn.commit()
    after = get_student_clearance(conn, sid(1))
    check("changing one office's record never changes another office's status",
          office(after, "LIBRARY")["status"] == "HOLD" and office(after, "ACCOUNTING")["status"] == "CLEARED")
    conn.execute("UPDATE clearance_records SET status='CLEARED', reason=NULL WHERE student_id=? AND office_code='LIBRARY'", (sid(1),))
    conn.commit()

    check("no Library record means Library is CLEARED (nothing borrowed, nothing owed)",
          office(c6, "LIBRARY")["status"] == "CLEARED" and office(c6, "LIBRARY")["has_record"] is False)
    check("no Accounting record means HOLD with a clear reason",
          office(c5, "ACCOUNTING")["status"] == "HOLD" and office(c5, "ACCOUNTING")["reason"] == "No accounting record on file"
          and office(c5, "ACCOUNTING")["has_record"] is False)
    check("a student with no records at all is on HOLD only because Accounting has nothing on file",
          c5["overall_status"] == "HOLD" and [h["office_code"] for h in c5["holds"]] == ["ACCOUNTING"])
    check("no Student Affairs record means CLEARED", office(c1, "STUDENT_AFFAIRS")["status"] == "CLEARED" and not office(c1, "STUDENT_AFFAIRS")["has_record"])
    check("a manual Student Affairs HOLD makes the overall status HOLD and keeps its source",
          c7["overall_status"] == "HOLD" and office(c7, "STUDENT_AFFAIRS")["source"] == "MANUAL"
          and c7["holds"][0]["reason"] == "Unreturned equipment: projector")
    check("a student on leave of absence is computed like everyone else and shows the Registrar status",
          c6["registrar_status"] == "LOA" and c6["overall_status"] == "CLEARED")

    check("unknown student gives None", get_student_clearance(conn, "9999-99999") is None)
    check("SQL in a student number finds nothing and the tables survive",
          get_student_clearance(conn, "' OR '1'='1") is None
          and get_student_clearance(conn, "x'; DROP TABLE students;--") is None
          and conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 7)
    check("name is shown as 'Last, First M.' with or without a middle initial",
          c1["name"] == "Dela Cruz, Juan A." and c7["name"] == "Dela Cruz, Juan")

    everyone = list_clearances(conn)
    check("every HOLD in the whole list has a non-empty reason",
          all(h["reason"] for c in everyone for h in c["holds"]) and sum(len(c["holds"]) for c in everyone) > 0)
    check("filter overall=HOLD returns only students on hold",
          {c["student_id"] for c in list_clearances(conn, overall="HOLD")} == {sid(2), sid(3), sid(4), sid(5), sid(7)})
    check("filter overall=CLEARED returns only cleared students",
          {c["student_id"] for c in list_clearances(conn, overall="CLEARED")} == {sid(1), sid(6)})
    check("filter hold_office=LIBRARY returns students with a Library hold",
          {c["student_id"] for c in list_clearances(conn, hold_office="LIBRARY")} == {sid(2), sid(4)})
    try:
        list_clearances(conn, overall="MAYBE")
        bad_filter = False
    except ValueError:
        bad_filter = True
    try:
        list_clearances(conn, hold_office="CANTEEN")
        bad_office = False
    except ValueError:
        bad_office = True
    check("unknown filter values are refused (allow-list)", bad_filter and bad_office)

    summary = summarize(everyone)
    check("summary counts: 7 students, 2 cleared, 5 on hold",
          (summary["students"], summary["cleared"], summary["hold"]) == (7, 2, 5))
    check("summary counts holds per office (Library 2, Accounting 3, Student Affairs 1)",
          summary["holds_by_office"] == {"LIBRARY": 2, "ACCOUNTING": 3, "STUDENT_AFFAIRS": 1})
    conn.close()

    # --- the instructor's real data, imported through the real pipeline -----------------
    KEY = secrets.token_hex(16)
    kit = config.BASE_DIR / "starter_kit"
    registrar = json.loads((kit / "registrar_students.json").read_text(encoding="utf-8"))["students"]
    path = Path(tmp) / "real.db"
    db.init_db(path)
    conn = db.get_connection(path)
    sync_students(conn, registrar)
    for name, source, records in (("library_export_2026-11-20.xml", "library", 29), ("accounting_balances_2026-11-20.csv", "accounting", 42)):
        copy = Path(tmp) / name
        shutil.copy(kit / "drop_folder" / name, copy)
        manifest_path_for(copy).write_text(json.dumps(build_manifest(copy, source, records, KEY)), encoding="utf-8")
        (import_library_file if source == "library" else import_accounting_file)(copy, KEY, conn)

    real = list_clearances(conn)
    summary = summarize(real)
    check("real data: 40 students, 11 CLEARED, 29 on HOLD",
          (summary["students"], summary["cleared"], summary["hold"]) == (40, 11, 29))
    check("real data: 15 Library holds, 21 Accounting holds, 0 Student Affairs holds",
          summary["holds_by_office"] == {"LIBRARY": 15, "ACCOUNTING": 21, "STUDENT_AFFAIRS": 0})

    ana = get_student_clearance(conn, "2025-81367")
    check("real data: Ana Morales (on leave) is HOLD only because of the Library",
          ana["registrar_status"] == "LOA" and ana["overall_status"] == "HOLD" and [h["office_code"] for h in ana["holds"]] == ["LIBRARY"])
    rhea = get_student_clearance(conn, "2024-46072")
    check("real data: Rhea Santos is on HOLD at both Library and Accounting",
          [h["office_code"] for h in rhea["holds"]] == ["LIBRARY", "ACCOUNTING"] and "1,500.00" in rhea["holds"][1]["reason"])
    no_library = [c for c in real if not office(c, "LIBRARY")["has_record"]]
    check("real data: the 15 students missing from the Library file are all CLEARED at the Library",
          len(no_library) == 15 and all(office(c, "LIBRARY")["status"] == "CLEARED" for c in no_library))
    check("real data: every HOLD has a reason", all(h["reason"] for c in real for h in c["holds"]))
    check("real data: every student has an answer for all offices", all(len(c["offices"]) == len(OFFICE_CODES) for c in real))
    conn.close()

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)