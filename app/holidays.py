"""Fetch Philippine public holidays from nager.date API.

This module provides an alternative to the hardcoded holidays_ph.json file.
It fetches holiday data from https://date.nager.at/api/v3/PublicHolidays/{year}/{country}

Usage:
    from app.holidays import load_holidays_from_api

    # Fetch holidays for specific years
    holidays = load_holidays_from_api([2026, 2027])
"""
import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Set, Any
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

from .deadline import CalendarError

NAGER_API_URL = "https://date.nager.at/api/v3/PublicHolidays"
NAGER_COUNTRY_CODE = "PH"

# Map nager.date types to our kinds
TYPE_TO_KIND = {
    "Public holiday": "REGULAR",
    "School holiday": "REGULAR",
    "National holiday": "REGULAR",
    "Bank holiday": "SPECIAL_NON_WORKING",
    "Observance": "SPECIAL_NON_WORKING",
}

# Known working days that should NOT be in holiday list
# These are special working days like EDSA anniversary
WORKING_DAY_DATES: Dict[int, List[date]] = {}


@lru_cache(maxsize=4)
def _fetch_holidays_from_api(year: int) -> List[Dict]:
    """Fetch holidays for a specific year from nager.date API.

    Uses LRU cache to avoid repeated API calls for the same year.
    """
    url = f"{NAGER_API_URL}/{year}/{NAGER_COUNTRY_CODE}"
    request = Request(url, headers={"User-Agent": "DNSC-Clearance-Hub/1.0"})

    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode('utf-8'))
    except HTTPError as e:
        raise CalendarError(f"nager.date API error {e.code}: {e.reason}")
    except URLError as e:
        raise CalendarError(f"Cannot connect to nager.date API: {e.reason}")
    except json.JSONDecodeError as e:
        raise CalendarError(f"Invalid JSON from nager.date API: {e}")


def load_holidays_from_api(years: List[int]) -> Dict[str, Any]:
    """Fetch holidays from nager.date API for the specified years.

    Returns a dict with:
        - "days": {date: [names]}
        - "years": set of covered years
        - "all": sorted list of {"date", "name", "kind"}

    This format is compatible with the existing load_holidays() output.
    """
    all_holidays: List[Dict[str, str]] = []
    days: Dict[date, List[str]] = {}
    covered_years: Set[int] = set()

    for year in years:
        try:
            api_holidays = _fetch_holidays_from_api(year)
            covered_years.add(year)

            for h in api_holidays:
                date_str = h.get("date")
                name = h.get("localName") or h.get("name")
                types = h.get("types", [])

                if not date_str or not name:
                    continue

                day = date.fromisoformat(date_str)

                # Skip if this is a known working day (like EDSA anniversary)
                if day in WORKING_DAY_DATES.get(year, []):
                    continue

                # Skip if marked as "Working day" in the API
                if "Working day" in types:
                    continue

                # Determine kind based on types
                kind = "REGULAR"
                for t in types:
                    if t in TYPE_TO_KIND:
                        kind = TYPE_TO_KIND[t]
                        break

                days.setdefault(day, []).append(name.strip())
                all_holidays.append({
                    "date": date_str,
                    "name": name.strip(),
                    "kind": kind,
                })

        except CalendarError:
            raise
        except Exception as e:
            raise CalendarError(f"Failed to process holidays for {year}: {e}")

    all_holidays.sort(key=lambda h: h["date"])

    return {
        "days": days,
        "years": covered_years,
        "all": all_holidays,
    }


def set_working_day(year: int, holiday_date: date):
    """Mark a date as a working day (should be excluded from holidays).

    Use this for special working days like EDSA anniversary.
    """
    if year not in WORKING_DAY_DATES:
        WORKING_DAY_DATES[year] = []
    if holiday_date not in WORKING_DAY_DATES[year]:
        WORKING_DAY_DATES[year].append(holiday_date)


def clear_api_cache():
    """Clear the API fetch cache. Useful for testing or refreshing data."""
    _fetch_holidays_from_api.cache_clear()