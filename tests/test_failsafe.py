"""Fail-safe tests: a record we cannot process must never become a free pass.
Run from the project root with:  python -m tests.test_failsafe
"""
import csv
import io
import json
import secrets
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from app import config, db
from app.clearance import get_student_clearance, list_clearances, summarize
from app.importers.accounting import HEADER
from app.importers.pipeline import import_accounting_file, import_library_file
from app.manifest import build_manifest, manifest_path_for
from app.students import sync_students

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


KEY = secrets.token_hex(16)
LIBRARY_REASON = "Library record could not be processed - please see the Library office"
ACCOUNTING_REASON = "Accounting record could not be processed - please see the Accounting office"


def student(number):
    return {"student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": "Juan", "middle_initial": "A",
            "program_code": "IT", "program_name": "BS Information Technology", "year_level": 2,
            "email": f"s{number}@dnsc.edu.ph", "status": "ENROLLED"}


def borrower(card, number, fine="0.00", name="DELA CRUZ, Juan A.", student_no=None):
    return (f'<borrower card="{card}"><name>{name}</name><studentNo>{student_no or f"2026-{number:05d}"}</studentNo>'
            f"<program>BSIT</program><yearLevel>2</yearLevel><email>s{number}@dnsc.edu.ph</email>"
            f"<lastBorrowed>10/05/2026</lastBorrowed><unreturnedBooks>0</unreturnedBooks>"
            f"<unpaidFines>{fine}</unpaidFines></borrower>")


def library_file(folder, name, records):
    path = Path(folder) / name
    path.write_text('<?xml version="1.0"?><borrowers>' + "".join(records) + "</borrowers>", encoding="utf-8")
    manifest_path_for(path).write_text(json.dumps(build_manifest(path, "library", len(records), KEY)), encoding="utf-8")
    return path


def acc_row(number, **changes):
    row = {"StudentNo": f"2026-{number:05d}", "Name": "Dela Cruz, Juan", "Term": "1S 2026-2027",
           "Assessed": "9,200.00", "Paid": "9,200.00", "Balance": "0.00", "LastPaymentDate": "2026-10-11"}
    row.update(changes)
    return row


def accounting_file(folder, name, rows, raw_lines=()):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEADER)
    for r in rows:
        writer.writerow([r[h] for h in HEADER])
    text = out.getvalue() + "".join(line + "\r\n" for line in raw_lines)
    path = Path(folder) / name
    path.write_bytes(text.encode("utf-8"))
    count = len([r for r in csv.reader(io.StringIO(text))][1:])
    manifest_path_for(path).write_text(json.dumps(build_manifest(path, "accounting", count, KEY)), encoding="utf-8")
    return path


def new_db(folder, name, students):
    path = Path(folder) / name
    db.init_db(path)
    conn = db.get_connection(path)
    sync_students(conn, students)
    return conn


def office(clearance, code):
    return next(o for o in clearance["offices"] if o["office_code"] == code)


def clearance_row(conn, number, office_code):
    return conn.execute("SELECT * FROM clearance_records WHERE student_id=? AND office_code=?",
                        (f"2026-{number:05d}", office_code)).fetchone()


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    # --- Library ------------------------------------------------------------------
    conn = new_db(tmp, "a.db", [student(1), student(2), student(3), student(4)])
    summary = import_library_file(library_file(tmp, "l1.xml", [
        borrower("LIB-0001", 1, fine="-5.00"),                        # known student, record rejected
        borrower("LIB-0002", 2, name="no comma"),                      # known student, record rejected
        borrower("LIB-0003", 3, student_no="2024-99999"),              # student NOT in the Registrar
        borrower("LIB-0004", 4, student_no="2026-12"),                 # malformed student number
    ]), KEY, conn)
    row = clearance_row(conn, 1, "LIBRARY")
    check("rejected Library record (negative fine) for a known student becomes a HOLD, not a free pass",
          row["status"] == "HOLD" and row["reason"] == LIBRARY_REASON and row["source"] == "IMPORT")
    check("rejected Library record (bad name) for a known student becomes a HOLD",
          clearance_row(conn, 2, "LIBRARY")["status"] == "HOLD")
    check("rejected record for a student who is not in the Registrar creates nothing",
          conn.execute("SELECT COUNT(*) FROM clearance_records WHERE student_id='2024-99999'").fetchone()[0] == 0)
    check("rejected record with a malformed student number creates nothing",
          conn.execute("SELECT COUNT(*) FROM clearance_records").fetchone()[0] == 2)
    check("import summary reports the fail-safe HOLDs and still logs all 4 rejects",
          summary["failsafe_holds"] == 2 and summary["rejected"] == 4
          and conn.execute("SELECT COUNT(*) FROM reject_log").fetchone()[0] == 4)
    c = get_student_clearance(conn, "2026-00001")
    check("the clearance answer shows HOLD with the plain-language reason (no internal error codes)",
          c["overall_status"] == "HOLD" and "BAD_" not in office(c, "LIBRARY")["reason"]
          and "NEGATIVE" not in office(c, "LIBRARY")["reason"])

    # --- the corrected file heals the fail-safe HOLD ---------------------------------
    import_library_file(library_file(tmp, "l2.xml", [borrower("LIB-0001", 1), borrower("LIB-0002", 2)]), KEY, conn)
    check("a corrected file replaces the fail-safe HOLD with the real status (self-healing)",
          clearance_row(conn, 1, "LIBRARY")["status"] == "CLEARED" and clearance_row(conn, 2, "LIBRARY")["status"] == "CLEARED")

    # --- duplicates and staff decisions -----------------------------------------------
    conn.close()
    conn = new_db(tmp, "b.db", [student(1), student(2), student(3)])
    import_library_file(library_file(tmp, "l3.xml", [
        borrower("LIB-0001", 1),                                       # accepted
        borrower("LIB-0002", 1, fine="-9.00"),                         # rejected duplicate of the same student
        borrower("LIB-0003", 2, fine="-9.00"),                         # rejected first ...
        borrower("LIB-0004", 2, fine="12.00"),                         # ... but a valid one follows
    ]), KEY, conn)
    check("a rejected duplicate does NOT override the student's accepted record",
          clearance_row(conn, 1, "LIBRARY")["status"] == "CLEARED")
    r2 = clearance_row(conn, 2, "LIBRARY")
    check("a student with a rejected record AND a valid record gets the valid one (no fail-safe)",
          r2["status"] == "HOLD" and "unpaid library fine of PHP 12.00" in r2["reason"])

    conn.execute("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
                 "VALUES ('2026-00003', 'LIBRARY', 'CLEARED', NULL, 'MANUAL', '2026-11-22T00:00:00Z')")
    conn.commit()
    summary = import_library_file(library_file(tmp, "l4.xml", [borrower("LIB-0001", 3, fine="-1.00")]), KEY, conn)
    manual = clearance_row(conn, 3, "LIBRARY")
    check("a fail-safe HOLD never overwrites a decision made by office staff",
          manual["status"] == "CLEARED" and manual["source"] == "MANUAL" and summary["skipped_manual"] == 1)
    conn.close()

    # --- Accounting ----------------------------------------------------------------------
    conn = new_db(tmp, "c.db", [student(1), student(2), student(3), student(4)])
    import_library_file(library_file(tmp, "l5.xml", [borrower("LIB-0001", 1)]), KEY, conn)
    summary = import_accounting_file(accounting_file(
        tmp, "a1.csv",
        [acc_row(1, Paid="abc"),                                        # known student, row rejected
         acc_row(2, StudentNo="2023-55555"),                            # not in the Registrar
         acc_row(3)],                                                   # fine
        raw_lines=["2026-00004,\"Dela Cruz, Juan\",1S 2026-2027,9200.00"]), KEY, conn)   # wrong field count, known student
    row = clearance_row(conn, 1, "ACCOUNTING")
    check("rejected Accounting row for a known student becomes a HOLD with a plain reason",
          row["status"] == "HOLD" and row["reason"] == ACCOUNTING_REASON)
    check("a row with the wrong number of fields still protects the student named in its first cell",
          clearance_row(conn, 4, "ACCOUNTING")["status"] == "HOLD")
    check("rejected Accounting row for a student not in the Registrar creates nothing",
          conn.execute("SELECT COUNT(*) FROM clearance_records WHERE student_id='2023-55555'").fetchone()[0] == 0)
    c = get_student_clearance(conn, "2026-00001")
    check("the fail-safe at one office leaves the other office's answer alone, and the overall status is HOLD",
          office(c, "LIBRARY")["status"] == "CLEARED" and office(c, "ACCOUNTING")["status"] == "HOLD" and c["overall_status"] == "HOLD")
    check("Accounting fail-safe count is reported", summary["failsafe_holds"] == 2)
    conn.close()

    # --- the instructor's real data ---------------------------------------------------------
    kit = config.BASE_DIR / "starter_kit"
    registrar = json.loads((kit / "registrar_students.json").read_text(encoding="utf-8"))["students"]

    def real_database(name, library_bytes=None):
        conn = new_db(tmp, name, registrar)
        lib = Path(tmp) / f"library_{name}.xml"
        lib.write_bytes(library_bytes or (kit / "drop_folder" / "library_export_2026-11-20.xml").read_bytes())
        manifest_path_for(lib).write_text(json.dumps(build_manifest(lib, "library", 29, KEY)), encoding="utf-8")
        acc = Path(tmp) / f"accounting_{name}.csv"
        shutil.copy(kit / "drop_folder" / "accounting_balances_2026-11-20.csv", acc)
        manifest_path_for(acc).write_text(json.dumps(build_manifest(acc, "accounting", 42, KEY)), encoding="utf-8")
        return conn, import_library_file(lib, KEY, conn), import_accounting_file(acc, KEY, conn)

    conn, lib_summary, acc_summary = real_database("real1.db")
    summary = summarize(list_clearances(conn))
    check("real data: the fail-safe changes nothing for the instructor's files (no real student is affected)",
          lib_summary["failsafe_holds"] == 0 and acc_summary["failsafe_holds"] == 0
          and (summary["cleared"], summary["hold"]) == (11, 29))
    conn.close()

    root = ET.fromstring((kit / "drop_folder" / "library_export_2026-11-20.xml").read_bytes())
    for element in root:
        if element.findtext("studentNo") == "2026-29417":      # Mark Navarro: CLEARED at both offices
            element.find("unpaidFines").text = "-25.00"
    damaged = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    conn, lib_summary, acc_summary = real_database("real2.db", library_bytes=damaged)
    navarro = get_student_clearance(conn, "2026-29417")
    summary = summarize(list_clearances(conn))
    check("real data, damaged record: a student who would have been CLEARED is now on HOLD for a staff check",
          lib_summary["failsafe_holds"] == 1 and navarro["overall_status"] == "HOLD"
          and office(navarro, "LIBRARY")["reason"] == LIBRARY_REASON and office(navarro, "ACCOUNTING")["status"] == "CLEARED")
    check("real data, damaged record: overall counts move from 11/29 to 10/30",
          (summary["cleared"], summary["hold"]) == (10, 30))
    conn.close()

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)