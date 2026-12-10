"""Clearance deadline (R6): admin sets start date and deadline date directly, skipping weekends and Philippine holidays for validation.

How the deadline is worked out:
  The deadline_date is set by the admin (must be a working day, after start_date).
  For backward compatibility, if only working_days is present, deadline_date is computed as Nth working day after start_date.
Where the numbers come from:
  holidays_ph.json        (default) the national holidays and special non-working days
  nager.date API          when USE_NAGER_API=true, fetches holidays from date.nager.at
  clearance_period.json   the label, start_date, and deadline_date (or working_days for backward compatibility)
"""
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REFERENCE_DIR = Path(__file__).resolve().parent / "reference"
HOLIDAYS_FILE = REFERENCE_DIR / "holidays_ph.json"
PERIOD_FILE = REFERENCE_DIR / "clearance_period.json"

# API mode configuration - set USE_NAGER_API=true in environment to use nager.date API
USE_NAGER_API = os.environ.get("USE_NAGER_API", "").lower() in ("1", "true", "yes")

# The Philippines is UTC+8 all year (no daylight saving). A fixed offset needs no tzdata package, which Windows lacks by default.
PHT = timezone(timedelta(hours=8), "PHT")

DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MAX_WORKING_DAYS = 365
NOTE = "The deadline date must be a working day (Monday–Friday, excluding Philippine holidays)."
DEADLINE_ERROR = "deadline_date must be a working day (not a weekend or Philippine holiday)"


class CalendarError(Exception):
    """A data file is missing or wrong. The message says which file and what is wrong (for the server log, not the user)."""


def today_ph(now=None):
    """Today's date in the Philippines (a computer in another time zone must not shift the deadline)."""
    return (now or datetime.now(timezone.utc)).astimezone(PHT).date()


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise CalendarError(f"{Path(path).name} not found") from None
    except (OSError, ValueError) as error:
        raise CalendarError(f"{Path(path).name} cannot be read: {error}") from None
    if not isinstance(data, dict):
        raise CalendarError(f"{Path(path).name} must contain a JSON object")
    return data


def _parse_date(text, where):
    if not isinstance(text, str) or not DATE_PATTERN.fullmatch(text):
        raise CalendarError(f"{where}: date must look like 2026-12-25")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise CalendarError(f"{where}: {text} is not a real date") from None


def load_holidays(path=None):
    """Read and check the holiday file. Returns {"days": {date: [names]}, "years": set of covered years, "all": sorted list of {"date", "name", "kind"}}.

    If USE_NAGER_API is true, fetches holidays from nager.date API instead of reading the JSON file.
    """
    # Check if we should use the nager.date API
    if USE_NAGER_API:
        # Import here to avoid circular import
        from .holidays import load_holidays_from_api

        # Determine which years to fetch (current year + next 5 years)
        current_year = date.today().year
        years_to_fetch = [current_year + i for i in range(6)]

        return load_holidays_from_api(years_to_fetch)

    # Default: read from JSON file (backward compatible)
    data = _read_json(path or HOLIDAYS_FILE)
    kinds = data.get("kinds")
    years = data.get("covered_years")
    items = data.get("holidays")
    if not isinstance(kinds, list) or not kinds or not all(isinstance(k, str) for k in kinds):
        raise CalendarError("holidays: 'kinds' must be a list of names")
    if not isinstance(years, list) or not years or not all(isinstance(y, int) and not isinstance(y, bool) and 2000 <= y <= 2100 for y in years):
        raise CalendarError("holidays: 'covered_years' must be a list of years")
    if not isinstance(items, list):
        raise CalendarError("holidays: 'holidays' must be a list")
    days = {}
    all_holidays = []
    for position, item in enumerate(items, start=1):
        where = f"holidays entry {position}"
        if not isinstance(item, dict):
            raise CalendarError(f"{where}: must be an object")
        day = _parse_date(item.get("date"), where)
        name = item.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            raise CalendarError(f"{where}: name must be 1 to 100 characters")
        kind = item.get("kind")
        if kind not in kinds:
            raise CalendarError(f"{where}: kind must be one of {', '.join(kinds)}")
        days.setdefault(day, []).append(name.strip())
        all_holidays.append({"date": day.isoformat(), "name": name.strip(), "kind": kind})
    all_holidays.sort(key=lambda h: h["date"])
    return {"days": days, "years": set(years), "all": all_holidays}


def load_period(path=None):
    """Read and check the clearance period file. Returns {"label", "start", "deadline", "working_days"}.

    Backward compatibility: if deadline_date is present, use it; otherwise compute from working_days.
    """
    data = _read_json(path or PERIOD_FILE)
    start = _parse_date(data.get("start_date"), "period start_date")
    label = data.get("label", "Clearance period")
    if not isinstance(label, str) or not 1 <= len(label.strip()) <= 80:
        raise CalendarError("period label must be 1 to 80 characters")

    # Check for deadline_date first (new format), then fallback to working_days (old format)
    deadline_date = data.get("deadline_date")
    working_days = data.get("working_days")

    if deadline_date is not None:
        # New format: validate the deadline_date directly
        _parse_date(deadline_date, "period deadline_date")
        return {"label": label.strip(), "start": start, "deadline_date": deadline_date}
    elif working_days is not None:
        # Old format: store working_days, deadline will be computed in deadline_status()
        if not isinstance(working_days, int) or isinstance(working_days, bool) or not 1 <= working_days <= MAX_WORKING_DAYS:
            raise CalendarError(f"period working_days must be a whole number from 1 to {MAX_WORKING_DAYS}")
        return {"label": label.strip(), "start": start, "working_days": working_days}
    else:
        raise CalendarError("period must have either deadline_date or working_days")


def is_working_day(day, holidays):
    """Monday to Friday, and not a holiday. `holidays` is the "days" dict from load_holidays."""
    return day.weekday() < 5 and day not in holidays


def add_working_days(start, count, holidays):
    """The date that is `count` working days after `start` (start itself is not counted)."""
    day, counted = start, 0
    while counted < count:
        day += timedelta(days=1)
        if is_working_day(day, holidays):
            counted += 1
    return day


def working_days_between(after, upto, holidays):
    """How many working days fall after `after`, up to and including `upto` (0 if upto is not later)."""
    day, counted = after, 0
    while day < upto:
        day += timedelta(days=1)
        if is_working_day(day, holidays):
            counted += 1
    return counted


def deadline_status(period, calendar, today):
    """Everything the dashboards need about the deadline, as plain JSON-ready data."""
    holidays = calendar["days"]
    start = period["start"]

    # Get deadline: either from deadline_date (new format) or compute from working_days (old format)
    if "deadline_date" in period:
        deadline_str = period["deadline_date"]
        deadline = date.fromisoformat(deadline_str)
        # Compute working_days for backward compatibility with response format
        working_days = working_days_between(start, deadline, holidays)
    else:
        working_days = period["working_days"]
        deadline = add_working_days(start, working_days, holidays)
        deadline_str = deadline.isoformat()

    remaining = overdue = 0
    if today < start:
        status, remaining = "NOT_STARTED", working_days_between(today, deadline, holidays)
    elif today < deadline:
        status, remaining = "OPEN", working_days_between(today, deadline, holidays)
    elif today == deadline:
        status = "DUE_TODAY"
    else:
        status, overdue = "PAST_DUE", working_days_between(deadline, today, holidays)

    # The weekday holidays that pushed the deadline later (weekend holidays change nothing, so they are not listed).
    skipped, day = [], start
    while day < deadline:
        day += timedelta(days=1)
        if day.weekday() < 5 and day in holidays:
            skipped.append({"date": day.isoformat(), "name": " / ".join(holidays[day])})

    warnings = []
    needed = sorted({start.year, deadline.year, today.year})
    missing = [year for year in needed if year not in calendar["years"]]
    if missing:
        warnings.append("The holiday list does not cover " + ", ".join(str(y) for y in missing) +
                        ", so the deadline may be wrong. Ask the administrator to update holidays_ph.json " +
                        "or set USE_NAGER_API=true to fetch holidays from the nager.date API.")

    return {
        "label": period["label"],
        "start_date": start.isoformat(),
        "working_days": working_days,
        "deadline_date": deadline_str,
        "deadline_weekday": WEEKDAYS[deadline.weekday()],
        "today": today.isoformat(),
        "status": status,
        "working_days_remaining": remaining,
        "working_days_overdue": overdue,
        "skipped_holidays": skipped,
        "holidays": calendar.get("all", []),
        "note": NOTE,
        "warnings": warnings,
    }