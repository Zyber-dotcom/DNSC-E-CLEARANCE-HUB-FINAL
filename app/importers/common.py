"""Pieces shared by the Library and Accounting importers."""
import re
from decimal import Decimal

# re.ASCII makes \d mean only 0-9 (without it, digits from other scripts would also match).
STUDENT_ID_PATTERN = re.compile(r"\d{4}-\d{5}", re.ASCII)
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MONEY_PATTERN = re.compile(r"-?[0-9]+(\.[0-9]{1,2})?")
WHOLE_NUMBER_PATTERN = re.compile(r"[0-9]+")
MAX_FILE_BYTES = 5 * 1024 * 1024  # refuse files bigger than 5 MB


class ImporterError(Exception):
    """The whole file is unusable (as opposed to one bad record). .code says why."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def reason(code, message):
    """One reason a record was rejected."""
    return {"code": code, "message": message}


def parse_money(text):
    """'40.50' -> Decimal('40.50'). Raises ValueError unless it is a plain amount with 0-2 decimals.

    Decimal (not float) is used for money so cents are never rounded wrongly.
    """
    if not MONEY_PATTERN.fullmatch(text):
        raise ValueError(f"not a valid amount: {text[:30]!r}")
    return Decimal(text)