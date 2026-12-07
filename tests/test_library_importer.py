"""Library importer tests. Run from the project root with:  python -m tests.test_library_importer"""
import json
import sys

from app import config
from app.importers.common import MAX_FILE_BYTES, ImporterError
from app.importers.library import parse_library_xml

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


IDS = {"2026-00001", "2026-00002", "2026-00003"}

DEFAULTS = {
    "name": "DELA CRUZ, Juan A.", "studentNo": "2026-00001", "program": "BSIT", "yearLevel": "2",
    "email": "juan@dnsc.edu.ph", "lastBorrowed": "10/05/2026", "unreturnedBooks": "0", "unpaidFines": "0.00",
}


def borrower(card="LIB-0001", **changes):
    """One <borrower> element as text. Use field=None to leave a field out."""
    fields = {**DEFAULTS, **changes}
    inner = "".join(f"<{name}>{value}</{name}>" for name, value in fields.items() if value is not None)
    return f'<borrower card="{card}">{inner}</borrower>'


def xml(*records):
    return ('<?xml version="1.0" encoding="UTF-8"?><borrowers>' + "".join(records) + "</borrowers>").encode("utf-8")


def parse(*records):
    return parse_library_xml(xml(*records), IDS)


def reject_codes(result, index=0):
    return {item["code"] for item in result["rejects"][index]["reasons"]}


def only_reject(*records, **expect):
    """True if exactly one record was rejected, with exactly these codes."""
    result = parse(*records)
    return len(result["rejects"]) == 1 and not result["accepted"] and reject_codes(result) == expect["codes"]


def import_error_code(data):
    try:
        parse_library_xml(data, IDS)
    except ImporterError as error:
        return error.code
    return "OK"


# --- good records and the common schema --------------------------------------
r = parse(borrower())
check("clean record becomes CLEARED with no reason",
      r["accepted"] == [{"student_id": "2026-00001", "office_code": "LIBRARY", "status": "CLEARED",
                         "reason": None, "source_ref": "LIB-0001"}] and not r["rejects"])

r = parse(borrower(unreturnedBooks="2"))
check("unreturned books give a HOLD with the count in the reason",
      r["accepted"][0]["status"] == "HOLD" and r["accepted"][0]["reason"] == "2 unreturned book(s)")

r = parse(borrower(unpaidFines="40.50"))
check("unpaid fine gives a HOLD with the exact amount",
      r["accepted"][0]["status"] == "HOLD" and r["accepted"][0]["reason"] == "unpaid library fine of PHP 40.50")

r = parse(borrower(unreturnedBooks="1", unpaidFines="5"))
check("books and fine together give one HOLD with both reasons",
      r["accepted"][0]["reason"] == "1 unreturned book(s); unpaid library fine of PHP 5.00")

check("a fine of exactly 0.00 does not cause a HOLD", parse(borrower(unpaidFines="0.00"))["accepted"][0]["status"] == "CLEARED")

# --- one bad field at a time --------------------------------------------------
check("name without a comma is rejected (BAD_NAME)", only_reject(borrower(name="PASCUAL Ramil"), codes={"BAD_NAME"}))
check("malformed student number is rejected (BAD_STUDENT_ID)", only_reject(borrower(studentNo="2026-1234"), codes={"BAD_STUDENT_ID"}))
check("full-width digits in the student number are rejected, not accepted as numbers",
      only_reject(borrower(studentNo="２０２６-００００１"), codes={"BAD_STUDENT_ID"}))
check("student missing from the Registrar is rejected (NOT_IN_REGISTRAR)",
      only_reject(borrower(studentNo="2024-99999"), codes={"NOT_IN_REGISTRAR"}))
check("unknown program is rejected (UNKNOWN_PROGRAM)", only_reject(borrower(program="BSHM"), codes={"UNKNOWN_PROGRAM"}))
check("year level 0 is rejected (BAD_YEAR)", only_reject(borrower(yearLevel="0"), codes={"BAD_YEAR"}))
check("year level 7 is rejected (BAD_YEAR)", only_reject(borrower(yearLevel="7"), codes={"BAD_YEAR"}))
check("invalid email is rejected (BAD_EMAIL)", only_reject(borrower(email="not-an-email"), codes={"BAD_EMAIL"}))
check("day and month swapped (31/09/2026) is rejected (BAD_DATE)", only_reject(borrower(lastBorrowed="31/09/2026"), codes={"BAD_DATE"}))
check("impossible date 02/30/2026 is rejected (BAD_DATE)", only_reject(borrower(lastBorrowed="02/30/2026"), codes={"BAD_DATE"}))
check("negative fine is rejected (NEGATIVE_FINE)", only_reject(borrower(unpaidFines="-5.00"), codes={"NEGATIVE_FINE"}))
check("fine with 3 decimals is rejected (BAD_FINE)", only_reject(borrower(unpaidFines="1.234"), codes={"BAD_FINE"}))
check("fine that is text is rejected (BAD_FINE)", only_reject(borrower(unpaidFines="abc"), codes={"BAD_FINE"}))
check("negative book count is rejected (BAD_COUNT)", only_reject(borrower(unreturnedBooks="-1"), codes={"BAD_COUNT"}))
check("missing field is rejected (MISSING_FIELD)", only_reject(borrower(email=None), codes={"MISSING_FIELD"}))
check("unexpected extra element is rejected (UNEXPECTED_FIELD)",
      only_reject(borrower().replace("</borrower>", "<isAdmin>true</isAdmin></borrower>"), codes={"UNEXPECTED_FIELD"}))
check("bad library card number is rejected (BAD_CARD)", only_reject(borrower(card="HACK"), codes={"BAD_CARD"}))
check("an element that is not a <borrower> is rejected (UNEXPECTED_ELEMENT)",
      only_reject("<note>hello</note>", codes={"UNEXPECTED_ELEMENT"}))

# --- several problems in one record, and duplicates ------------------------
r = parse(borrower(name="TORRES Ana", studentNo="2024-99999", program="BSHM", lastBorrowed="31/09/2026", unpaidFines="15.00"))
check("every problem in one record is reported, not just the first",
      reject_codes(r) == {"BAD_NAME", "NOT_IN_REGISTRAR", "UNKNOWN_PROGRAM", "BAD_DATE"})

r = parse(borrower("LIB-0001"), borrower("LIB-0002", unpaidFines="9.00"))
check("second card for the same student is rejected (DUPLICATE_STUDENT), first is kept",
      [a["source_ref"] for a in r["accepted"]] == ["LIB-0001"] and reject_codes(r) == {"DUPLICATE_STUDENT"})

r = parse(borrower("LIB-0001", unpaidFines="-5.00"), borrower("LIB-0002", unpaidFines="9.00"))
check("a valid record is NOT called a duplicate of an earlier invalid one",
      [a["source_ref"] for a in r["accepted"]] == ["LIB-0002"] and reject_codes(r) == {"NEGATIVE_FINE"})

r = parse(borrower("LIB-0001"), borrower("LIB-0002", studentNo="2026-00002"), borrower("LIB-0003", studentNo="2026-1"))
check("good and bad records are separated and counted correctly",
      r["total"] == 3 and len(r["accepted"]) == 2 and len(r["rejects"]) == 1)

# --- whole-file problems ----------------------------------------------------
check("XML with a DOCTYPE is refused (XML_FORBIDDEN)",
      import_error_code(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><borrowers>&a;</borrowers>') == "XML_FORBIDDEN")
check("broken XML is refused (XML_INVALID)", import_error_code(b"<borrowers><borrower>") == "XML_INVALID")
check("wrong root element is refused (XML_INVALID)", import_error_code(b"<students/>") == "XML_INVALID")
check("file over the size limit is refused (FILE_TOO_LARGE)",
      import_error_code(b"<borrowers>" + b" " * MAX_FILE_BYTES + b"</borrowers>") == "FILE_TOO_LARGE")

# --- the instructor's real file ---------------------------------------------
kit = config.BASE_DIR / "starter_kit"
real_ids = {s["student_id"] for s in json.loads((kit / "registrar_students.json").read_text(encoding="utf-8"))["students"]}
real = parse_library_xml((kit / "drop_folder" / "library_export_2026-11-20.xml").read_bytes(), real_ids)
rejected = {item["row_ref"]: {c["code"] for c in item["reasons"]} for item in real["rejects"]}

check("real file: 29 records, 25 accepted, 4 rejected",
      real["total"] == 29 and len(real["accepted"]) == 25 and len(real["rejects"]) == 4)
check("real file: exactly LIB-0026 to LIB-0029 are rejected", set(rejected) == {"LIB-0026", "LIB-0027", "LIB-0028", "LIB-0029"})
check("real file: LIB-0026 bad name + not in Registrar", rejected["LIB-0026"] == {"BAD_NAME", "NOT_IN_REGISTRAR"})
check("real file: LIB-0027 bad student number", rejected["LIB-0027"] == {"BAD_STUDENT_ID"})
check("real file: LIB-0028 not in Registrar + BSHM + impossible date",
      rejected["LIB-0028"] == {"NOT_IN_REGISTRAR", "UNKNOWN_PROGRAM", "BAD_DATE"})
check("real file: LIB-0029 negative fine + duplicate of LIB-0001", rejected["LIB-0029"] == {"NEGATIVE_FINE", "DUPLICATE_STUDENT"})
check("real file: Ana Morales (on LOA) is imported as a HOLD for 1 book and PHP 40.50",
      any(a["student_id"] == "2025-81367" and a["status"] == "HOLD"
          and a["reason"] == "1 unreturned book(s); unpaid library fine of PHP 40.50" for a in real["accepted"]))

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)