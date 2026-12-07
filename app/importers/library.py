"""Library XML importer: turns <borrower> records into common clearance items (R9)."""
import re
import xml.etree.ElementTree as ET
from datetime import datetime

from .common import (
    EMAIL_PATTERN, MAX_FILE_BYTES, STUDENT_ID_PATTERN, WHOLE_NUMBER_PATTERN,
    ImporterError, parse_money, reason,
)

OFFICE_CODE = "LIBRARY"

# Library program code -> Registrar program code (the allow-list of known programs)
PROGRAM_MAP = {"BSA": "AGRI", "BSED-MATH": "EDMATH", "BSCRIM": "CRIM", "BSIT": "IT", "BSIS": "IS"}

CARD_PATTERN = re.compile(r"LIB-[0-9]{4}")
NAME_PATTERN = re.compile(r"[A-ZÑ][A-ZÑ' -]*, [A-Za-zÑñ][A-Za-zÑñ' .-]*")  # LAST, First M.
FIELDS = ("name", "studentNo", "program", "yearLevel", "email",
          "lastBorrowed", "unreturnedBooks", "unpaidFines")


def _shorten(text):
    return text if len(text) <= 40 else text[:40] + "..."


def _check_record(element, registrar_ids, accepted_students):
    """Validate one <borrower>. Returns (values, list_of_reasons). No reasons means valid."""
    problems = []

    card = element.get("card") or ""
    if not CARD_PATTERN.fullmatch(card):
        problems.append(reason("BAD_CARD", f"card '{_shorten(card)}' is not like LIB-0001"))

    unexpected = sorted({child.tag for child in element} - set(FIELDS))
    if unexpected:
        problems.append(reason("UNEXPECTED_FIELD", f"unexpected element(s): {', '.join(unexpected)}"))

    values = {}
    for name in FIELDS:
        values[name] = (element.findtext(name) or "").strip()
        if not values[name]:
            problems.append(reason("MISSING_FIELD", f"{name} is missing or empty"))

    def present(name):
        return bool(values[name])

    if present("studentNo"):
        student_no = values["studentNo"]
        if not STUDENT_ID_PATTERN.fullmatch(student_no):
            problems.append(reason("BAD_STUDENT_ID", f"student number '{_shorten(student_no)}' is not like 2026-12345"))
        elif student_no not in registrar_ids:
            problems.append(reason("NOT_IN_REGISTRAR", f"{student_no} is not in the Registrar masterlist"))
        if student_no in accepted_students:
            problems.append(reason("DUPLICATE_STUDENT",
                                   f"{student_no} already imported from card {accepted_students[student_no]}"))

    if present("name") and not NAME_PATTERN.fullmatch(values["name"]):
        problems.append(reason("BAD_NAME", f"name '{_shorten(values['name'])}' is not like 'LAST, First M.'"))

    if present("program") and values["program"] not in PROGRAM_MAP:
        problems.append(reason("UNKNOWN_PROGRAM", f"program '{_shorten(values['program'])}' is not a known program"))

    if present("yearLevel"):
        year = values["yearLevel"]
        if not (WHOLE_NUMBER_PATTERN.fullmatch(year) and 1 <= int(year) <= 6):
            problems.append(reason("BAD_YEAR", f"year level '{_shorten(year)}' must be 1 to 6"))

    if present("email") and not EMAIL_PATTERN.fullmatch(values["email"]):
        problems.append(reason("BAD_EMAIL", f"email '{_shorten(values['email'])}' is not valid"))

    if present("lastBorrowed"):
        try:
            datetime.strptime(values["lastBorrowed"], "%m/%d/%Y")
        except ValueError:
            problems.append(reason("BAD_DATE", f"date '{_shorten(values['lastBorrowed'])}' is not a real MM/DD/YYYY date"))

    if present("unreturnedBooks") and not WHOLE_NUMBER_PATTERN.fullmatch(values["unreturnedBooks"]):
        problems.append(reason("BAD_COUNT", f"unreturned books '{_shorten(values['unreturnedBooks'])}' must be a whole number"))

    if present("unpaidFines"):
        try:
            if parse_money(values["unpaidFines"]) < 0:
                problems.append(reason("NEGATIVE_FINE", f"fine {values['unpaidFines']} is negative"))
        except ValueError:
            problems.append(reason("BAD_FINE", f"fine '{_shorten(values['unpaidFines'])}' is not a valid amount"))

    return values, problems


def _to_clearance_item(card, values):
    """Common clearance schema: one HOLD/CLEARED decision for one student and one office."""
    books = int(values["unreturnedBooks"])
    fine = parse_money(values["unpaidFines"])

    hold_reasons = []
    if books > 0:
        hold_reasons.append(f"{books} unreturned book(s)")
    if fine > 0:
        hold_reasons.append(f"unpaid library fine of PHP {fine:.2f}")

    return {
        "student_id": values["studentNo"],
        "office_code": OFFICE_CODE,
        "status": "HOLD" if hold_reasons else "CLEARED",
        "reason": "; ".join(hold_reasons) or None,
        "source_ref": card,
    }


def parse_library_xml(xml_bytes, registrar_ids):
    """Parse and validate the Library export.

    Returns {"total": n, "accepted": [clearance items], "rejects": [rejected records with reasons]}.
    Raises ImporterError if the whole file is unusable. Saves nothing.
    """
    if len(xml_bytes) > MAX_FILE_BYTES:
        raise ImporterError("FILE_TOO_LARGE", "Library file is larger than the 5 MB limit")
    lowered = xml_bytes.lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise ImporterError("XML_FORBIDDEN", "DOCTYPE and ENTITY declarations are not allowed")
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as error:
        raise ImporterError("XML_INVALID", f"Library file is not valid XML: {error}") from None
    if root.tag != "borrowers":
        raise ImporterError("XML_INVALID", "Root element must be <borrowers>")

    accepted = []
    rejects = []
    accepted_students = {}  # student number -> card of the record we kept

    for position, element in enumerate(root, start=1):
        card = element.get("card") or f"element #{position}"
        raw = {"card": card, **{child.tag: (child.text or "").strip()[:100] for child in element}}

        if element.tag != "borrower":
            rejects.append({"row_ref": card, "raw": raw,
                            "reasons": [reason("UNEXPECTED_ELEMENT", f"<{element.tag}> is not a <borrower>")]})
            continue

        values, problems = _check_record(element, registrar_ids, accepted_students)
        if problems:
            rejects.append({"row_ref": card, "raw": raw, "reasons": problems})
        else:
            accepted.append(_to_clearance_item(card, values))
            accepted_students[values["studentNo"]] = card

    return {"total": len(root), "accepted": accepted, "rejects": rejects}
