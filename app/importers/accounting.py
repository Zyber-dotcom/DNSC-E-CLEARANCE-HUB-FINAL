"""Accounting CSV importer: turns balance rows into common clearance items (R9)."""
import csv
import io
import re
from datetime import datetime

from .common import MAX_FILE_BYTES, STUDENT_ID_PATTERN, ImporterError, parse_money, reason

OFFICE_CODE = "ACCOUNTING"
HEADER = ["StudentNo", "Name", "Term", "Assessed", "Paid", "Balance", "LastPaymentDate"]

NAME_PATTERN = re.compile(r"[A-Za-zÑñ][A-Za-zÑñ' .-]*, [A-Za-zÑñ][A-Za-zÑñ' .-]*")   # Last, First
TERM_PATTERN = re.compile(r"(1S|2S|SS) [0-9]{4}-[0-9]{4}")                           # e.g. 1S 2026-2027
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")                             # YYYY-MM-DD
# 9200 or 9200.50 or 9,200.00 - but not 92,00.00 or ,500
AMOUNT_PATTERN = re.compile(r"-?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?")


def _shorten(text):
    return text if len(text) <= 40 else text[:40] + "..."


def parse_amount(text):
    """'10,450.50' -> Decimal('10450.50'). Raises ValueError for anything that is not a proper amount."""
    if not AMOUNT_PATTERN.fullmatch(text):
        raise ValueError(f"not a valid amount: {text[:30]!r}")
    return parse_money(text.replace(",", ""))


def _check_row(values, registrar_ids, accepted_students):
    """Validate one CSV row. Returns (amounts, list_of_reasons). No reasons means valid."""
    problems = []

    for name in HEADER:
        if name != "LastPaymentDate" and not values[name]:   # an empty payment date is allowed (see below)
            problems.append(reason("MISSING_FIELD", f"{name} is missing or empty"))

    student_no = values["StudentNo"]
    if student_no:
        if not STUDENT_ID_PATTERN.fullmatch(student_no):
            problems.append(reason("BAD_STUDENT_ID", f"student number '{_shorten(student_no)}' is not like 2026-12345"))
        elif student_no not in registrar_ids:
            problems.append(reason("NOT_IN_REGISTRAR", f"{student_no} is not in the Registrar masterlist"))
        if student_no in accepted_students:
            problems.append(reason("DUPLICATE_STUDENT",
                                   f"{student_no} already imported from {accepted_students[student_no]}"))

    if values["Name"] and not NAME_PATTERN.fullmatch(values["Name"]):
        problems.append(reason("BAD_NAME", f"name '{_shorten(values['Name'])}' is not like 'Last, First'"))

    if values["Term"] and not TERM_PATTERN.fullmatch(values["Term"]):
        problems.append(reason("BAD_TERM", f"term '{_shorten(values['Term'])}' is not like '1S 2026-2027'"))

    amounts = {}
    for field in ("Assessed", "Paid", "Balance"):
        text = values[field]
        if not text:
            continue
        try:
            amount = parse_amount(text)
        except ValueError:
            problems.append(reason("BAD_AMOUNT", f"{field} '{_shorten(text)}' is not a valid amount"))
            continue
        if amount < 0:
            problems.append(reason("NEGATIVE_AMOUNT", f"{field} {text} is negative"))
        else:
            amounts[field] = amount

    if len(amounts) == 3 and amounts["Assessed"] - amounts["Paid"] != amounts["Balance"]:
        difference = amounts["Assessed"] - amounts["Paid"]
        problems.append(reason("BALANCE_MISMATCH",
                               f"Assessed minus Paid is {difference:,.2f} but Balance says {amounts['Balance']:,.2f}"))

    date_text = values["LastPaymentDate"]
    if date_text:
        try:
            if not DATE_PATTERN.fullmatch(date_text):
                raise ValueError
            datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError:
            problems.append(reason("BAD_DATE", f"date '{_shorten(date_text)}' is not a real YYYY-MM-DD date"))
    elif amounts.get("Paid", 0) > 0:
        problems.append(reason("MISSING_PAYMENT_DATE", "money was paid but there is no payment date"))

    return amounts, problems


def _to_clearance_item(line, values, amounts):
    """Common clearance schema: one HOLD/CLEARED decision for one student and one office."""
    balance = amounts["Balance"]
    return {
        "student_id": values["StudentNo"],
        "office_code": OFFICE_CODE,
        "status": "HOLD" if balance > 0 else "CLEARED",
        "reason": f"unpaid balance of PHP {balance:,.2f}" if balance > 0 else None,
        "source_ref": f"line {line}",
    }


def parse_accounting_csv(csv_bytes, registrar_ids):
    """Parse and validate the Accounting export.

    Returns {"total": n, "accepted": [clearance items], "rejects": [rejected rows with reasons]}.
    Raises ImporterError if the whole file is unusable. Saves nothing.
    """
    if len(csv_bytes) > MAX_FILE_BYTES:
        raise ImporterError("FILE_TOO_LARGE", "Accounting file is larger than the 5 MB limit")
    if b"\x00" in csv_bytes:
        raise ImporterError("CSV_INVALID", "Accounting file contains binary data")
    try:
        text = csv_bytes.decode("utf-8-sig")   # utf-8-sig also copes with the BOM that Excel adds
    except UnicodeDecodeError:
        raise ImporterError("CSV_INVALID", "Accounting file is not valid UTF-8 text") from None

    accepted = []
    rejects = []
    accepted_students = {}  # student number -> where we found the record we kept
    total = 0

    try:
        reader = csv.reader(io.StringIO(text, newline=""))
        header = next(reader, None)
        if header is None or [cell.strip() for cell in header] != HEADER:
            raise ImporterError("BAD_HEADER", f"First line must be exactly: {','.join(HEADER)}")

        for row in reader:
            if not row:          # a blank line is not a record
                continue
            total += 1
            line = reader.line_num
            row_ref = f"line {line}"

            if len(row) != len(HEADER):
                rejects.append({"row_ref": row_ref, "raw": {"line": line, "fields": [c[:100] for c in row[:12]]},
                                "reasons": [reason("BAD_ROW_SHAPE", f"expected {len(HEADER)} fields, found {len(row)}")]})
                continue

            values = {name: cell.strip() for name, cell in zip(HEADER, row)}
            raw = {"line": line, **{name: value[:100] for name, value in values.items()}}
            amounts, problems = _check_row(values, registrar_ids, accepted_students)
            if problems:
                rejects.append({"row_ref": row_ref, "raw": raw, "reasons": problems})
            else:
                accepted.append(_to_clearance_item(line, values, amounts))
                accepted_students[values["StudentNo"]] = row_ref
    except csv.Error as error:
        raise ImporterError("CSV_INVALID", f"Accounting file is not valid CSV: {error}") from None

    return {"total": total, "accepted": accepted, "rejects": rejects}