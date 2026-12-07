"""Accounting importer tests (parsing and saving).
Run from the project root with:  python -m tests.test_accounting
"""
import codecs
import csv
import io
import json
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from app import config, db
from app.importers.accounting import HEADER, parse_accounting_csv
from app.importers.common import MAX_FILE_BYTES, ImporterError
from app.importers.pipeline import import_accounting_file, import_library_file
from app.manifest import ManifestError, build_manifest, manifest_path_for
from app.students import sync_students

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


IDS = {"2026-00001", "2026-00002", "2026-00003"}
DEFAULTS = {"StudentNo": "2026-00001", "Name": "Dela Cruz, Juan", "Term": "1S 2026-2027",
            "Assessed": "9,200.00", "Paid": "9,200.00", "Balance": "0.00", "LastPaymentDate": "2026-10-11"}


def row(**changes):
    return {**DEFAULTS, **changes}


def csv_bytes(*rows, header=None):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header or HEADER)
    for r in rows:
        writer.writerow([r[name] for name in HEADER])
    return out.getvalue().encode("utf-8")


def parse(*rows):
    return parse_accounting_csv(csv_bytes(*rows), IDS)


def codes(result, index=0):
    return {item["code"] for item in result["rejects"][index]["reasons"]}


def only_reject(*rows, expected):
    result = parse(*rows)
    return len(result["rejects"]) == 1 and not result["accepted"] and codes(result) == expected


def file_error(data):
    try:
        parse_accounting_csv(data, IDS)
    except ImporterError as error:
        return error.code
    return "OK"


# --- good rows ----------------------------------------------------------------
r = parse(row())
check("paid-in-full row becomes CLEARED with no reason",
      r["accepted"] == [{"student_id": "2026-00001", "office_code": "ACCOUNTING", "status": "CLEARED",
                         "reason": None, "source_ref": "line 2"}] and not r["rejects"])

r = parse(row(Assessed="10,450.50", Paid="0.00", Balance="10,450.50", LastPaymentDate=""))
check("amounts with thousands separators are understood (HOLD for PHP 10,450.50)",
      r["accepted"][0]["status"] == "HOLD" and r["accepted"][0]["reason"] == "unpaid balance of PHP 10,450.50")

r = parse(row(Assessed="8,500.00", Paid="5,299.75", Balance="3,200.25"))
check("partial payment gives a HOLD for the remaining PHP 3,200.25", r["accepted"][0]["reason"] == "unpaid balance of PHP 3,200.25")

check("amounts without separators (9200 and 9200.00) are accepted",
      len(parse(row(Assessed="9200", Paid="9200.00", Balance="0"))["accepted"]) == 1)

r = parse(row(Assessed="0.30", Paid="0.10", Balance="0.20", LastPaymentDate="2026-10-11"))
check("cents are exact (0.30 - 0.10 = 0.20, no floating-point error)",
      len(r["accepted"]) == 1 and r["accepted"][0]["reason"] == "unpaid balance of PHP 0.20")

check("empty payment date is fine when nothing was paid",
      len(parse(row(Assessed="9,200.00", Paid="0.00", Balance="9,200.00", LastPaymentDate=""))["accepted"]) == 1)
check("a payment date after the export date is accepted (it does not change the balance)",
      len(parse(row(LastPaymentDate="2099-01-01"))["accepted"]) == 1)
check("blank lines are ignored and not counted",
      parse_accounting_csv(csv_bytes(row()) + b"\r\n\r\n", IDS)["total"] == 1)
check("a file starting with a BOM (as Excel saves it) is accepted",
      len(parse_accounting_csv(codecs.BOM_UTF8 + csv_bytes(row()), IDS)["accepted"]) == 1)

# --- one bad field at a time ----------------------------------------------------
check("paid money without a payment date is rejected (MISSING_PAYMENT_DATE)",
      only_reject(row(LastPaymentDate=""), expected={"MISSING_PAYMENT_DATE"}))
check("bad thousands grouping '1,23,4.00' is rejected (BAD_AMOUNT)", only_reject(row(Assessed="1,23,4.00"), expected={"BAD_AMOUNT"}))
check("amount that is text is rejected (BAD_AMOUNT)", only_reject(row(Paid="abc"), expected={"BAD_AMOUNT"}))
check("amount with 3 decimals is rejected (BAD_AMOUNT)", only_reject(row(Paid="1.234"), expected={"BAD_AMOUNT"}))
check("negative amount is rejected (NEGATIVE_AMOUNT)", only_reject(row(Paid="-5.00"), expected={"NEGATIVE_AMOUNT"}))
check("Assessed - Paid that does not equal Balance is rejected (BALANCE_MISMATCH)",
      only_reject(row(Assessed="9,200.00", Paid="7,700.00", Balance="0.00"), expected={"BALANCE_MISMATCH"}))
check("month 13 (2026-13-01) is rejected (BAD_DATE)", only_reject(row(LastPaymentDate="2026-13-01"), expected={"BAD_DATE"}))
check("wrong date format 10/11/2026 is rejected (BAD_DATE)", only_reject(row(LastPaymentDate="10/11/2026"), expected={"BAD_DATE"}))
check("impossible date 2026-02-30 is rejected (BAD_DATE)", only_reject(row(LastPaymentDate="2026-02-30"), expected={"BAD_DATE"}))
check("student missing from the Registrar is rejected (NOT_IN_REGISTRAR)", only_reject(row(StudentNo="2023-55555"), expected={"NOT_IN_REGISTRAR"}))
check("malformed student number is rejected (BAD_STUDENT_ID)", only_reject(row(StudentNo="2026-1234"), expected={"BAD_STUDENT_ID"}))
check("full-width digits in the student number are rejected", only_reject(row(StudentNo="２０２６-００００１"), expected={"BAD_STUDENT_ID"}))
check("name without a comma is rejected (BAD_NAME)", only_reject(row(Name="dup row"), expected={"BAD_NAME"}))
check("unknown term format is rejected (BAD_TERM)", only_reject(row(Term="Fall 2026"), expected={"BAD_TERM"}))
check("empty name is rejected (MISSING_FIELD)", only_reject(row(Name=""), expected={"MISSING_FIELD"}))

short = (",".join(HEADER) + "\r\n2026-00001,\"Dela Cruz, Juan\",1S 2026-2027,9200.00,9200.00\r\n").encode()
r = parse_accounting_csv(short, IDS)
check("row with the wrong number of fields is rejected (BAD_ROW_SHAPE)",
      len(r["rejects"]) == 1 and {x["code"] for x in r["rejects"][0]["reasons"]} == {"BAD_ROW_SHAPE"})

# --- several problems, duplicates -------------------------------------------------
r = parse(row(Name="dup row", Paid="abc", Balance="x", LastPaymentDate="2026-13-01"))
check("every problem in a row is reported", codes(r) == {"BAD_NAME", "BAD_AMOUNT", "BAD_DATE"})

r = parse(row(), row(Paid="0.00", Balance="9,200.00", LastPaymentDate=""))
check("second row for the same student is rejected (DUPLICATE_STUDENT), first is kept",
      len(r["accepted"]) == 1 and r["accepted"][0]["source_ref"] == "line 2" and codes(r) == {"DUPLICATE_STUDENT"})

r = parse(row(Paid="abc"), row(StudentNo="2026-00001"))
check("a valid row is NOT called a duplicate of an earlier invalid one",
      len(r["accepted"]) == 1 and r["accepted"][0]["source_ref"] == "line 3" and codes(r) == {"BAD_AMOUNT"})

# --- whole-file problems ---------------------------------------------------------
check("missing column is refused (BAD_HEADER)", file_error(csv_bytes(row(), header=HEADER[:-1])) == "BAD_HEADER")
check("reordered columns are refused (BAD_HEADER)", file_error(csv_bytes(row(), header=list(reversed(HEADER)))) == "BAD_HEADER")
check("empty file is refused (BAD_HEADER)", file_error(b"") == "BAD_HEADER")
check("text that is not UTF-8 is refused (CSV_INVALID)", file_error(b"\xff\xfe\xc3\x28") == "CSV_INVALID")
check("binary data (NUL byte) is refused (CSV_INVALID)", file_error(csv_bytes(row()) + b"\x00") == "CSV_INVALID")
check("file over the size limit is refused (FILE_TOO_LARGE)", file_error(b"x" * (MAX_FILE_BYTES + 1)) == "FILE_TOO_LARGE")

# --- the instructor's real file -------------------------------------------------------
kit = config.BASE_DIR / "starter_kit"
registrar = json.loads((kit / "registrar_students.json").read_text(encoding="utf-8"))["students"]
real_ids = {s["student_id"] for s in registrar}
real = parse_accounting_csv((kit / "drop_folder" / "accounting_balances_2026-11-20.csv").read_bytes(), real_ids)
holds = sum(1 for a in real["accepted"] if a["status"] == "HOLD")
rejected = {x["row_ref"]: {c["code"] for c in x["reasons"]} for x in real["rejects"]}

check("real file: 42 rows, 40 accepted (21 HOLD, 19 CLEARED), 2 rejected",
      (real["total"], len(real["accepted"]), holds, len(real["accepted"]) - holds, len(real["rejects"])) == (42, 40, 21, 19, 2))
check("real file: the student missing from the Registrar (line 42) is rejected", rejected["line 42"] == {"NOT_IN_REGISTRAR"})
check("real file: the corrupted last row (line 43) shows all its faults and the duplicate",
      rejected["line 43"] == {"BAD_NAME", "BAD_AMOUNT", "DUPLICATE_STUDENT", "BAD_DATE"})
check("real file: Rhea Santos is a HOLD for PHP 1,500.00",
      any(a["student_id"] == "2024-46072" and a["reason"] == "unpaid balance of PHP 1,500.00" for a in real["accepted"]))

# --- saving, through the full pipeline -------------------------------------------------
KEY = secrets.token_hex(16)


def student(number):
    return {"student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": "Juan", "middle_initial": "A",
            "program_code": "IT", "program_name": "BS Information Technology", "year_level": 2,
            "email": f"s{number}@dnsc.edu.ph", "status": "ENROLLED"}


def signed_csv(folder, name, data, source="accounting", count=None):
    path = Path(folder) / name
    path.write_bytes(data)
    n = len(list(csv.DictReader(io.StringIO(data.decode("utf-8"))))) if count is None else count
    manifest_path_for(path).write_text(json.dumps(build_manifest(path, source, n, KEY)), encoding="utf-8")
    return path


def error_code(func, *args):
    try:
        func(*args)
    except (ManifestError, ImporterError) as error:
        return error.code
    return "OK"


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


with tempfile.TemporaryDirectory() as tmp:
    db_path = Path(tmp) / "a.db"
    db.init_db(db_path)
    conn = db.get_connection(db_path)
    sync_students(conn, [student(1), student(2), student(3)])

    good = signed_csv(tmp, "acc1.csv", csv_bytes(
        row(), row(StudentNo="2026-00002", Assessed="10,450.50", Paid="0.00", Balance="10,450.50", LastPaymentDate=""),
        row(StudentNo="2023-55555")))
    summary = import_accounting_file(good, KEY, conn)
    check("import saves 2 accepted (1 HOLD, 1 CLEARED) and 1 rejected",
          (summary["total"], summary["accepted"], summary["holds"], summary["cleared"], summary["rejected"]) == (3, 2, 1, 1, 1))
    rows = {r["student_id"]: r for r in conn.execute("SELECT * FROM clearance_records")}
    check("rows are saved under the ACCOUNTING office as imports",
          set(rows) == {"2026-00001", "2026-00002"} and all(r["office_code"] == "ACCOUNTING" and r["source"] == "IMPORT" for r in rows.values())
          and rows["2026-00002"]["reason"] == "unpaid balance of PHP 10,450.50")
    check("the rejected row is in the reject log with its reason",
          conn.execute("SELECT reason FROM reject_log").fetchone()["reason"].startswith("NOT_IN_REGISTRAR"))
    check("importing the same file again is rejected (REPLAY)", error_code(import_accounting_file, good, KEY, conn) == "REPLAY")

    library = Path(tmp) / "lib.xml"
    library.write_text('<?xml version="1.0"?><borrowers><borrower card="LIB-0001"><name>DELA CRUZ, Juan A.</name>'
                       "<studentNo>2026-00001</studentNo><program>BSIT</program><yearLevel>2</yearLevel>"
                       "<email>s1@dnsc.edu.ph</email><lastBorrowed>10/05/2026</lastBorrowed>"
                       "<unreturnedBooks>1</unreturnedBooks><unpaidFines>0.00</unpaidFines></borrower></borrowers>", encoding="utf-8")
    manifest_path_for(library).write_text(json.dumps(build_manifest(library, "library", 1, KEY)), encoding="utf-8")
    import_library_file(library, KEY, conn)
    both = {(r["student_id"], r["office_code"]): r["status"] for r in conn.execute("SELECT * FROM clearance_records")}
    check("Library and Accounting records for the same student sit side by side, neither overwrites the other",
          both[("2026-00001", "LIBRARY")] == "HOLD" and both[("2026-00001", "ACCOUNTING")] == "CLEARED")

    other = signed_csv(tmp, "acc2.csv", csv_bytes(row(Paid="0.00", Balance="9,200.00", LastPaymentDate="")))
    import_accounting_file(other, KEY, conn)
    after = {(r["student_id"], r["office_code"]): r["status"] for r in conn.execute("SELECT * FROM clearance_records")}
    check("a newer Accounting file updates only the ACCOUNTING record",
          after[("2026-00001", "ACCOUNTING")] == "HOLD" and after[("2026-00001", "LIBRARY")] == "HOLD")
    conn.close()

    db_path = Path(tmp) / "b.db"
    db.init_db(db_path)
    conn = db.get_connection(db_path)
    sync_students(conn, [student(1)])
    tampered = signed_csv(tmp, "t.csv", csv_bytes(row(Paid="0.00", Balance="9,200.00", LastPaymentDate="")))
    tampered.write_bytes(tampered.read_bytes().replace(b"9,200.00", b"0.00"))
    check("balance changed to 0.00 after signing is rejected (HASH_MISMATCH)",
          error_code(import_accounting_file, tampered, KEY, conn) == "HASH_MISMATCH")
    check("a Library manifest on a CSV file is rejected (WRONG_SOURCE)",
          error_code(import_accounting_file, signed_csv(tmp, "w.csv", csv_bytes(row()), source="library"), KEY, conn) == "WRONG_SOURCE")
    check("record count that disagrees with the manifest is rejected (COUNT_MISMATCH)",
          error_code(import_accounting_file, signed_csv(tmp, "c.csv", csv_bytes(row()), count=9), KEY, conn) == "COUNT_MISMATCH")
    check("none of the refused files saved anything",
          (count(conn, "import_batches"), count(conn, "clearance_records"), count(conn, "reject_log")) == (0, 0, 0))
    conn.close()

    db_path = Path(tmp) / "real.db"
    db.init_db(db_path)
    conn = db.get_connection(db_path)
    sync_students(conn, registrar)
    real_file = Path(tmp) / "accounting_balances_2026-11-20.csv"
    shutil.copy(kit / "drop_folder" / "accounting_balances_2026-11-20.csv", real_file)
    manifest_path_for(real_file).write_text(json.dumps(build_manifest(real_file, "accounting", 42, KEY)), encoding="utf-8")
    summary = import_accounting_file(real_file, KEY, conn)
    check("real file imports: 42 records, 40 accepted (21 HOLD, 19 CLEARED), 2 rejected",
          (summary["total"], summary["accepted"], summary["holds"], summary["cleared"], summary["rejected"]) == (42, 40, 21, 19, 2))
    check("real file: 40 clearance rows and 2 reject-log rows saved", (count(conn, "clearance_records"), count(conn, "reject_log")) == (40, 2))
    conn.close()

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)