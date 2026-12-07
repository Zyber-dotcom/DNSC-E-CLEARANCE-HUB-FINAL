"""Library import (saving) tests. Run from the project root with:  python -m tests.test_library_import"""
import json
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from app import config, db
from app.importers.common import ImporterError
from app.importers.pipeline import import_library_file
from app.importers.store import save_import
from app.manifest import (
    ManifestError, build_manifest, manifest_path_for, read_checked_bytes, verify_and_read,
)
from app.students import sync_students

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


KEY = secrets.token_hex(16)


def student(number):
    return {"student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": "Juan",
            "middle_initial": "A", "program_code": "IT", "program_name": "BS Information Technology",
            "year_level": 2, "email": f"s{number}@dnsc.edu.ph", "status": "ENROLLED"}


def borrower(card, number, books="0", fine="0.00"):
    return (f'<borrower card="{card}"><name>DELA CRUZ, Juan A.</name><studentNo>2026-{number:05d}</studentNo>'
            f"<program>BSIT</program><yearLevel>2</yearLevel><email>s{number}@dnsc.edu.ph</email>"
            f"<lastBorrowed>10/05/2026</lastBorrowed><unreturnedBooks>{books}</unreturnedBooks>"
            f"<unpaidFines>{fine}</unpaidFines></borrower>")


def signed_file(folder, name, records, source="library", count=None, key=KEY):
    """Write a Library XML file plus a signed manifest. Returns the path."""
    path = Path(folder) / name
    path.write_text('<?xml version="1.0"?><borrowers>' + "".join(records) + "</borrowers>", encoding="utf-8")
    manifest = build_manifest(path, source, len(records) if count is None else count, key)
    manifest_path_for(path).write_text(json.dumps(manifest), encoding="utf-8")
    return path


def new_db(folder, name, students):
    path = Path(folder) / name
    db.init_db(path)
    conn = db.get_connection(path)
    sync_students(conn, students)
    return conn


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def error_code(func, *args):
    try:
        func(*args)
    except (ManifestError, ImporterError) as error:
        return error.code
    return "OK"


with tempfile.TemporaryDirectory() as tmp:
    # --- a normal import ------------------------------------------------------
    conn = new_db(tmp, "a.db", [student(1), student(2), student(3)])
    first = signed_file(tmp, "lib1.xml", [
        borrower("LIB-0001", 1),
        borrower("LIB-0002", 2, books="1", fine="40.50"),
        borrower("LIB-0003", 99),   # not in the Registrar: will be rejected
    ])
    summary = import_library_file(first, KEY, conn)
    check("import reports 3 records: 2 accepted (1 HOLD, 1 CLEARED), 1 rejected",
          (summary["total"], summary["accepted"], summary["holds"], summary["cleared"], summary["rejected"]) == (3, 2, 1, 1, 1))
    rows = {r["student_id"]: r for r in conn.execute("SELECT * FROM clearance_records")}
    check("clearance records saved for the 2 accepted students only", set(rows) == {"2026-00001", "2026-00002"})
    check("HOLD row keeps its reason; CLEARED row has none",
          rows["2026-00002"]["status"] == "HOLD" and rows["2026-00002"]["reason"] == "1 unreturned book(s); unpaid library fine of PHP 40.50"
          and rows["2026-00001"]["status"] == "CLEARED" and rows["2026-00001"]["reason"] is None)
    check("records are marked as coming from an IMPORT", all(r["source"] == "IMPORT" and r["office_code"] == "LIBRARY" for r in rows.values()))

    batch = conn.execute("SELECT * FROM import_batches").fetchone()
    manifest = json.loads(manifest_path_for(first).read_text(encoding="utf-8"))
    check("batch row stores the nonce, file hash and counts",
          batch["nonce"] == manifest["nonce"] and batch["file_sha256"] == manifest["sha256"]
          and (batch["total_records"], batch["accepted_count"], batch["rejected_count"]) == (3, 2, 1))
    rejected = conn.execute("SELECT * FROM reject_log").fetchall()
    check("reject log has 1 row with the reason and the raw record",
          len(rejected) == 1 and rejected[0]["row_ref"] == "LIB-0003" and "NOT_IN_REGISTRAR" in rejected[0]["reason"]
          and json.loads(rejected[0]["raw_data"])["studentNo"] == "2026-00099")

    # --- replay -----------------------------------------------------------------
    check("importing the same file again is rejected (REPLAY)", error_code(import_library_file, first, KEY, conn) == "REPLAY")
    check("the replay saved nothing extra (1 batch, 2 clearance rows, 1 reject row)",
          (count(conn, "import_batches"), count(conn, "clearance_records"), count(conn, "reject_log")) == (1, 2, 1))

    # --- a newer file updates the same students ---------------------------------
    second = signed_file(tmp, "lib2.xml", [borrower("LIB-0001", 1, books="1"), borrower("LIB-0002", 2)])
    import_library_file(second, KEY, conn)
    rows = {r["student_id"]: r for r in conn.execute("SELECT * FROM clearance_records")}
    check("a newer file updates existing records (no duplicates: still 2 rows)",
          len(rows) == 2 and rows["2026-00001"]["status"] == "HOLD" and rows["2026-00002"]["status"] == "CLEARED")

    # --- staff decisions and other offices are protected -------------------------
    conn.execute("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
                 "VALUES ('2026-00003', 'LIBRARY', 'HOLD', 'Staff placed a hold', 'MANUAL', '2026-11-22T00:00:00Z')")
    conn.execute("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
                 "VALUES ('2026-00001', 'ACCOUNTING', 'HOLD', 'Unpaid balance', 'IMPORT', '2026-11-22T00:00:00Z')")
    conn.commit()
    third = signed_file(tmp, "lib3.xml", [borrower("LIB-0001", 1), borrower("LIB-0003", 3)])
    summary = import_library_file(third, KEY, conn)
    manual = conn.execute("SELECT * FROM clearance_records WHERE student_id='2026-00003' AND office_code='LIBRARY'").fetchone()
    check("an import never overwrites a record set by office staff",
          manual["status"] == "HOLD" and manual["source"] == "MANUAL" and summary["skipped_manual"] == 1)
    other = conn.execute("SELECT * FROM clearance_records WHERE student_id='2026-00001' AND office_code='ACCOUNTING'").fetchone()
    check("a Library import does not touch the Accounting record of the same student",
          other["status"] == "HOLD" and other["reason"] == "Unpaid balance")
    conn.close()

    # --- files that must never be saved --------------------------------------------
    conn = new_db(tmp, "b.db", [student(1), student(2)])

    tampered = signed_file(tmp, "tampered.xml", [borrower("LIB-0001", 1)])
    tampered.write_text(tampered.read_text(encoding="utf-8").replace("0.00", "0.01"), encoding="utf-8")
    check("tampered file is rejected (HASH_MISMATCH)", error_code(import_library_file, tampered, KEY, conn) == "HASH_MISMATCH")

    check("wrong key is rejected (BAD_SIGNATURE)",
          error_code(import_library_file, signed_file(tmp, "k.xml", [borrower("LIB-0001", 1)]), secrets.token_hex(16), conn) == "BAD_SIGNATURE")

    wrong_source = signed_file(tmp, "ws.xml", [borrower("LIB-0001", 1)], source="accounting")
    check("a manifest for another source is rejected (WRONG_SOURCE)", error_code(import_library_file, wrong_source, KEY, conn) == "WRONG_SOURCE")

    short = signed_file(tmp, "short.xml", [borrower("LIB-0001", 1), borrower("LIB-0002", 2)], count=5)
    check("file with fewer records than the manifest promises is rejected (COUNT_MISMATCH)",
          error_code(import_library_file, short, KEY, conn) == "COUNT_MISMATCH")
    check("none of the rejected files saved anything",
          (count(conn, "import_batches"), count(conn, "clearance_records"), count(conn, "reject_log")) == (0, 0, 0))
    check("a refused file does not use up its nonce (it can be fixed and re-sent)",
          error_code(import_library_file, signed_file(tmp, "ok.xml", [borrower("LIB-0001", 1)]), KEY, conn) == "OK")
    conn.close()

    # --- all-or-nothing --------------------------------------------------------------
    conn = new_db(tmp, "c.db", [student(1)])
    good = {"student_id": "2026-00001", "office_code": "LIBRARY", "status": "CLEARED", "reason": None, "source_ref": "LIB-0001"}
    bad = {"student_id": "9999-99999", "office_code": "LIBRARY", "status": "CLEARED", "reason": None, "source_ref": "LIB-0002"}
    fake_manifest = {"source": "library", "file": "x.xml", "sha256": "0" * 64, "nonce": "ab" * 16}
    try:
        save_import(conn, fake_manifest, {"total": 2, "accepted": [good, bad], "rejects": []})
        failed = False
    except Exception:
        failed = True
    check("if saving fails halfway, everything is rolled back (batch, nonce and rows)",
          failed and (count(conn, "import_batches"), count(conn, "clearance_records")) == (0, 0))
    conn.close()

    # --- file swapped between verification and reading ---------------------------------
    swap = signed_file(tmp, "swap.xml", [borrower("LIB-0001", 1)])
    manifest = json.loads(manifest_path_for(swap).read_text(encoding="utf-8"))
    swap.write_text("<borrowers/>", encoding="utf-8")
    check("a file swapped after verification is caught when it is read (HASH_MISMATCH)",
          error_code(read_checked_bytes, swap, manifest) == "HASH_MISMATCH")

    # --- the instructor's real file ------------------------------------------------------
    kit = config.BASE_DIR / "starter_kit"
    registrar = json.loads((kit / "registrar_students.json").read_text(encoding="utf-8"))["students"]
    conn = new_db(tmp, "real.db", registrar)
    real = Path(tmp) / "library_export_2026-11-20.xml"
    shutil.copy(kit / "drop_folder" / "library_export_2026-11-20.xml", real)
    manifest_path_for(real).write_text(json.dumps(build_manifest(real, "library", 29, KEY)), encoding="utf-8")
    summary = import_library_file(real, KEY, conn)
    check("real file: 29 records, 25 accepted (15 HOLD, 10 CLEARED), 4 rejected",
          (summary["total"], summary["accepted"], summary["holds"], summary["cleared"], summary["rejected"]) == (29, 25, 15, 10, 4))
    check("real file: 25 clearance rows and 4 reject-log rows saved",
          (count(conn, "clearance_records"), count(conn, "reject_log")) == (25, 4))
    check("real file: a second import is rejected as a replay", error_code(import_library_file, real, KEY, conn) == "REPLAY")
    conn.close()

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)