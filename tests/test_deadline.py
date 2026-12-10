"""Clearance deadline tests (Step 21, R6). Run from the project root with:  python -m tests.test_deadline

These tests validate the deadline calculation logic and API endpoints.
They use test data files (tests/data/) to ensure consistent test results
regardless of what admin changes in the production reference files.

Note: When USE_NAGER_API=true, Eid holidays are not checked (API doesn't return lunar calendar holidays).
"""
import json
import logging
import os
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

from app import create_app, db, deadline
from app.deadline import (CalendarError, add_working_days, deadline_status, is_working_day, load_holidays, load_period,
                          today_ph, working_days_between)
from app.users import create_user

logging.disable(logging.CRITICAL)

# Check if we're running in API mode
USE_NAGER_API = os.environ.get("USE_NAGER_API", "").lower() in ("1", "true", "yes")

# Test data paths - use test data files for consistent testing
TEST_DATA_DIR = Path(__file__).resolve().parent / "data"
TEST_HOLIDAYS_FILE = TEST_DATA_DIR / "holidays_test.json"
TEST_PERIOD_FILE = TEST_DATA_DIR / "period_test.json"

# Also fallback to production reference files
PROD_HOLIDAYS_FILE = Path(__file__).resolve().parent.parent / "app" / "reference" / "holidays_ph.json"
PROD_PERIOD_FILE = Path(__file__).resolve().parent.parent / "app" / "reference" / "clearance_period.json"

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def raises(function, *args):
    try:
        function(*args)
    except CalendarError:
        return True
    return False


# Use test data files for consistent testing
# This ensures tests pass regardless of admin UI changes to production files
holidays_path = TEST_HOLIDAYS_FILE if TEST_HOLIDAYS_FILE.exists() else PROD_HOLIDAYS_FILE
period_path = TEST_PERIOD_FILE if TEST_PERIOD_FILE.exists() else PROD_PERIOD_FILE

real = load_holidays(holidays_path)
H = real["days"]
PERIOD = load_period(period_path)

# --- the real data files ------------------------------------------------------------------------------
# In API mode, we don't expect Eid holidays (lunar calendar, not proclaimed)
# In file mode, we expect all holidays including Eid
if USE_NAGER_API:
    # API mode - check for core holidays but not Eid (not in API)
    needed_2026 = ["2026-01-01", "2026-04-02", "2026-04-03", "2026-04-09", "2026-05-01",
                   "2026-06-12", "2026-08-31", "2026-11-30", "2026-12-25", "2026-12-30"]
    needed_2026_special = ["2026-02-17", "2026-04-04", "2026-08-21", "2026-11-01", "2026-11-02", "2026-12-08", "2026-12-24", "2026-12-31"]
    needed_2027 = ["2027-01-01", "2027-03-25", "2027-03-26", "2027-04-09", "2027-05-01",
                   "2027-06-12", "2027-08-30", "2027-11-30", "2027-12-25", "2027-12-30"]
    min_holidays = 30  # API mode has fewer holidays
else:
    # File mode - check for all holidays including Eid
    check("the holiday file loads and covers 2026 and 2027", real["years"] == {2026, 2027} and len(H) >= 36)
    needed_2026 = ["2026-01-01", "2026-03-20", "2026-04-02", "2026-04-03", "2026-04-09", "2026-05-01", "2026-05-27", "2026-06-12",
                   "2026-08-31", "2026-11-30", "2026-12-25", "2026-12-30"]
    check("all 2026 regular holidays are there (Proclamation 1006 plus the two Eid'l proclamations)",
          all(date.fromisoformat(d) in H for d in needed_2026))
    check("the 2026 special non-working days are there (Chinese New Year, Black Saturday, All Souls, Christmas Eve, Dec 31 ...)",
          all(date.fromisoformat(d) in H for d in ["2026-02-17", "2026-04-04", "2026-08-21", "2026-11-01", "2026-11-02", "2026-12-08", "2026-12-24", "2026-12-31"]))
    check("the 2027 regular holidays are there (Proclamation 1427)", all(date.fromisoformat(d) in H for d in
          ["2027-01-01", "2027-03-25", "2027-03-26", "2027-04-09", "2027-05-01", "2027-06-12", "2027-08-30", "2027-11-30", "2027-12-25", "2027-12-30"]))
    check("the EDSA anniversary is a special WORKING day, so it is deliberately not listed", date(2026, 2, 25) not in H and date(2027, 2, 25) not in H)
    check("every holiday date is inside a covered year", all(day.year in real["years"] for day in H))
    check("the clearance period file loads (start date and deadline_date)", "deadline_date" in PERIOD and isinstance(PERIOD["start"], date))

if USE_NAGER_API:
    # API mode checks
    check("holiday file/API loads successfully", len(H) >= min_holidays)
    check("all 2026 regular holidays are there (core holidays)",
          all(date.fromisoformat(d) in H for d in needed_2026))
    check("the 2026 special non-working days are there (Chinese New Year, Black Saturday, All Souls, Christmas Eve, Dec 31 ...)",
          all(date.fromisoformat(d) in H for d in needed_2026_special))
    check("the 2027 regular holidays are there (core holidays)", all(date.fromisoformat(d) in H for d in needed_2027))
    check("the EDSA anniversary is a special WORKING day, so it is deliberately not listed", date(2026, 2, 25) not in H and date(2027, 2, 25) not in H)
    check("every holiday date is inside a covered year", all(day.year in real["years"] for day in H))
    check("the clearance period file loads (start date and deadline_date)", "deadline_date" in PERIOD and isinstance(PERIOD["start"], date))

# --- working days ------------------------------------------------------------------------------------------------
check("Monday to Friday are working days; Saturday and Sunday are not",
      [is_working_day(date(2026, 11, d), H) for d in (23, 24, 25, 26, 27, 28, 29)] == [True, True, True, True, True, False, False])
check("a holiday on a weekday is not a working day (Bonifacio Day, Mon 30 Nov 2026)", not is_working_day(date(2026, 11, 30), H))
check("the day after Bonifacio Day is a working day again", is_working_day(date(2026, 12, 1), H))

# --- adding working days ------------------------------------------------------------------------------------------
check("1 working day after Friday 20 Nov 2026 is Monday 23 Nov (the weekend is skipped)", add_working_days(date(2026, 11, 20), 1, H) == date(2026, 11, 23))
check("the start date is not counted: 1 working day after Mon 23 Nov is Tue 24 Nov", add_working_days(date(2026, 11, 23), 1, H) == date(2026, 11, 24))
check("5 working days after Mon 23 Nov 2026 is Tue 1 Dec (Bonifacio Day, Mon 30 Nov, is skipped)", add_working_days(date(2026, 11, 23), 5, H) == date(2026, 12, 1))
check("10 working days after Mon 23 Nov 2026 is Wed 9 Dec (skips 30 Nov and Tue 8 Dec)", add_working_days(date(2026, 11, 23), 10, H) == date(2026, 12, 9))
check("Holy Week 2026: 1 working day after Wed 1 Apr is Mon 6 Apr (Thu, Fri, Sat holidays, then the weekend)", add_working_days(date(2026, 4, 1), 1, H) == date(2026, 4, 6))
check("Christmas 2026: 1 day after Wed 23 Dec is Mon 28 Dec (24 and 25 Dec holidays, then the weekend)", add_working_days(date(2026, 12, 23), 1, H) == date(2026, 12, 28))
check("year end: 3 days after Wed 23 Dec 2026 is Mon 4 Jan 2027 (30 Dec, 31 Dec and 1 Jan are holidays)", add_working_days(date(2026, 12, 23), 3, H) == date(2027, 1, 4))
check("with no holidays at all it is plain weekday counting (10 working days from Mon 23 Nov is Mon 7 Dec)", add_working_days(date(2026, 11, 23), 10, {}) == date(2026, 12, 7))
check("a holiday that falls on a weekend changes nothing (Sun 1 Nov 2026, All Saints)", add_working_days(date(2026, 10, 30), 1, H) == date(2026, 11, 3))

# --- counting what is left ---------------------------------------------------------------------------------------------
check("working days between Mon 23 Nov and Wed 9 Dec 2026 = 10", working_days_between(date(2026, 11, 23), date(2026, 12, 9), H) == 10)
check("working days from a date to itself, or backwards, = 0", working_days_between(date(2026, 12, 9), date(2026, 12, 9), H) == 0 and working_days_between(date(2026, 12, 9), date(2026, 11, 1), H) == 0)
check("a holiday in the middle is not counted (Mon 30 Nov to Tue 1 Dec = 1)", working_days_between(date(2026, 11, 29), date(2026, 12, 1), H) == 1)

# --- the status for each stage -------------------------------------------------------------------------------------------
def status(today):
    return deadline_status(PERIOD, real, today)


s = status(date(2026, 11, 20))
check("before the start date: NOT_STARTED (11 working days away: the 10 of the period plus the start day itself)", s["status"] == "NOT_STARTED" and s["working_days_remaining"] == 11 and s["deadline_date"] == "2026-12-09")
s = status(date(2026, 11, 23))
check("on the start date: OPEN with all 10 working days left", s["status"] == "OPEN" and s["working_days_remaining"] == 10)
s = status(date(2026, 11, 24))
check("the next day: OPEN with 9 left", s["status"] == "OPEN" and s["working_days_remaining"] == 9)
s = status(date(2026, 11, 28))
check("on a Saturday the weekend adds nothing (6 left: 1-4 Dec, 7 Dec and 9 Dec; 30 Nov and 8 Dec are holidays)", s["status"] == "OPEN" and s["working_days_remaining"] == 6)
s = status(date(2026, 12, 8))
check("on a holiday the day before the deadline: OPEN with 1 left", s["status"] == "OPEN" and s["working_days_remaining"] == 1)
s = status(date(2026, 12, 9))
check("on the deadline day: DUE_TODAY with 0 left", s["status"] == "DUE_TODAY" and s["working_days_remaining"] == 0 and s["working_days_overdue"] == 0)
s = status(date(2026, 12, 10))
check("the day after: PAST_DUE by 1 working day", s["status"] == "PAST_DUE" and s["working_days_overdue"] == 1 and s["working_days_remaining"] == 0)
s = status(date(2026, 12, 13))
check("on the Sunday after: still 2 working days overdue (Thu and Fri)", s["status"] == "PAST_DUE" and s["working_days_overdue"] == 2)
s = status(date(2026, 11, 24))
check("it lists the weekday holidays that pushed the deadline (30 Nov and 8 Dec) and its weekday",
      [h["date"] for h in s["skipped_holidays"]] == ["2026-11-30", "2026-12-08"] and s["skipped_holidays"][0]["name"] == "Bonifacio Day" and s["deadline_weekday"] == "Wednesday")
check("a covered year gives no warning", s["warnings"] == [])
# Test deadline_status with deadline_date (new format)
w = deadline_status({"label": "Later", "start": date(2028, 1, 3), "deadline_date": "2028-01-10"}, real, date(2028, 1, 4))
check("a year the holiday list does not cover gives a clear warning", len(w["warnings"]) == 1 and "2028" in w["warnings"][0])

# --- time zone -----------------------------------------------------------------------------------------------------------------
check("'today' is the Philippine date: 5 pm UTC on 24 Nov is already 25 Nov in Manila",
      today_ph(datetime(2026, 11, 24, 17, 0, tzinfo=timezone.utc)) == date(2026, 11, 25))
check("and 3 pm UTC on 24 Nov is still 24 Nov", today_ph(datetime(2026, 11, 24, 15, 0, tzinfo=timezone.utc)) == date(2026, 11, 24))

# --- bad data files are refused with a clear error -----------------------------------------------------------------------------------
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    tmp = Path(tmp)

    def write(name, content):
        path = tmp / name
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        return path

    good = {"kinds": ["REGULAR"], "covered_years": [2026], "holidays": [{"date": "2026-12-25", "name": "Christmas Day", "kind": "REGULAR"}]}

    def with_holiday(**changes):
        return {**good, "holidays": [{**good["holidays"][0], **changes}]}

    check("a missing file is refused", raises(load_holidays, tmp / "nope.json"))
    check("a file that is not JSON is refused", raises(load_holidays, write("bad.json", "{not json")))
    check("a JSON list instead of an object is refused", raises(load_holidays, write("list.json", "[]")))
    check("a holiday with an impossible date is refused (2026-02-30)", raises(load_holidays, write("d1.json", with_holiday(date="2026-02-30"))))
    check("a holiday date in the wrong format is refused (25/12/2026)", raises(load_holidays, write("d2.json", with_holiday(date="25/12/2026"))))
    check("a holiday with an unknown kind is refused", raises(load_holidays, write("d3.json", with_holiday(kind="PARTY"))))
    check("a holiday with an empty name is refused", raises(load_holidays, write("d4.json", with_holiday(name="  "))))
    check("missing covered_years is refused", raises(load_holidays, write("d5.json", {k: v for k, v in good.items() if k != "covered_years"})))
    check("a valid minimal holiday file loads", load_holidays(write("ok.json", good))["days"] == {date(2026, 12, 25): ["Christmas Day"]})
    for name, change in (("start in the wrong format", {"start_date": "23-11-2026"}), ("start not a real date", {"start_date": "2026-13-01"}),
                         ("deadline in the wrong format", {"deadline_date": "23-12-2026"}), ("deadline not a real date", {"deadline_date": "2026-13-09"}),
                         ("an empty label", {"label": ""})):
        check(f"a bad clearance period is refused ({name})", raises(load_period, write("p.json", {"label": "x", "start_date": "2026-11-23", "deadline_date": "2026-12-09", **change})))
    check("a valid period loads with deadline_date", load_period(write("p_ok.json", {"start_date": "2026-11-23", "deadline_date": "2026-12-09"}))["deadline_date"] == "2026-12-09")

    # Test that deadline_date is stored as string
    new_period = load_period(write("p_new.json", {"start_date": "2026-11-23", "deadline_date": "2026-12-09"}))
    check("new format period stores deadline_date as string", isinstance(new_period["deadline_date"], str))

    # Test backward compatibility: old format with working_days still loads
    check("a valid old-format period loads with working_days", load_period(write("p_old.json", {"start_date": "2026-11-23", "working_days": 10}))["working_days"] == 10)
    # And it computes deadline correctly
    old_period = load_period(write("p_old.json", {"start_date": "2026-11-23", "working_days": 10}))
    check("old format period has working_days", "working_days" in old_period)

    # --- the API -----------------------------------------------------------------------------------------------------------------------
    PASSWORD = "Str0ng-Pass!"
    path = tmp / "deadline.db"
    db.init_db(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO students (student_id, last_name, first_name, middle_initial, program_code, program_name, year_level, email, reg_status, synced_at) "
                 "VALUES ('2026-00001', 'Dela Cruz', 'Juan', 'A', 'IT', 'BSIT', 2, 'a@b.ph', 'ENROLLED', '2026-11-23T00:00:00Z')")
    conn.commit()
    create_user(conn, "stud.one", PASSWORD, "student", student_id="2026-00001")
    create_user(conn, "staff.lib", PASSWORD, "staff", office_code="LIBRARY")
    create_user(conn, "admin.one", PASSWORD, "admin")
    conn.close()

    period_file = write("period_api.json", {"label": "Clearance period", "start_date": "2026-11-23", "deadline_date": "2026-12-09"})
    app = create_app({"DATABASE_PATH": path, "TESTING": True, "CLEARANCE_TODAY": date(2026, 11, 24), "PERIOD_PATH": period_file})
    client = app.test_client()

    def call(method, url, token=None, **kwargs):
        headers = kwargs.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return client.open(url, method=method, headers=headers, **kwargs)

    tokens = {n: call("POST", "/api/login", json={"username": n, "password": PASSWORD}).get_json()["token"] for n in ("stud.one", "staff.lib", "admin.one")}

    check("no token gives 401", call("GET", "/api/deadline").status_code == 401)
    for role, name in (("a student", "stud.one"), ("office staff", "staff.lib"), ("an admin", "admin.one")):
        r = call("GET", "/api/deadline", token=tokens[name])
        check(f"{role} can read the deadline (200, deadline Wed 9 Dec 2026, 9 working days left)",
              r.status_code == 200 and r.get_json()["deadline_date"] == "2026-12-09" and r.get_json()["working_days_remaining"] == 9)
    body = call("GET", "/api/deadline", token=tokens["stud.one"]).get_json()
    check("the answer has every field the dashboards use",
          set(body) == {"label", "start_date", "working_days", "deadline_date", "deadline_weekday", "today", "status", "working_days_remaining",
                        "working_days_overdue", "skipped_holidays", "holidays", "note", "warnings"})
    check("the answer holds no student or user data", "2026-00001" not in str(body) and "stud.one" not in str(body))
    check("holidays includes every entry from the holiday file (sorted by date)",
          [h["date"] for h in body["holidays"]] == sorted(h["date"] for h in body["holidays"]) and len(body["holidays"]) >= 36)
    check("each holiday has date, name and kind",
          all(set(h) == {"date", "name", "kind"} for h in body["holidays"]) and all(h["date"].count("-") == 2 for h in body["holidays"]))
    check("an unknown query parameter is refused (400)", call("GET", "/api/deadline?today=2026-12-01", token=tokens["stud.one"]).status_code == 400)
    check("a client cannot choose 'today' (the parameter is refused, so nobody can fake an extension)", call("GET", "/api/deadline?today=2027-01-01", token=tokens["admin.one"]).get_json()["error"]["code"] == "UNKNOWN_PARAMETER")
    check("PUT with invalid JSON is refused (400)", call("PUT", "/api/deadline", token=tokens["admin.one"], json={}).status_code == 400)
    check("PUT with missing deadline_date is refused (400)", call("PUT", "/api/deadline", token=tokens["admin.one"], json={"label": "test", "start_date": "2026-11-23"}).status_code == 400)
    check("PUT with invalid deadline_date is refused (400)", call("PUT", "/api/deadline", token=tokens["admin.one"], json={"start_date": "2026-11-23", "deadline_date": "ten"}).status_code == 400)
    check("PUT with invalid start_date is refused (400)", call("PUT", "/api/deadline", token=tokens["admin.one"], json={"start_date": "not-a-date", "deadline_date": "2026-12-09"}).status_code == 400)
    check("PUT with deadline before start_date is refused (400)", call("PUT", "/api/deadline", token=tokens["admin.one"], json={"start_date": "2026-12-09", "deadline_date": "2026-11-23"}).status_code == 400)
    check("PUT with deadline on a weekend is refused (400)", call("PUT", "/api/deadline", token=tokens["admin.one"], json={"start_date": "2026-11-23", "deadline_date": "2026-12-12"}).status_code == 400)  # Saturday
    check("PUT with deadline on a Philippine holiday is refused (400)", call("PUT", "/api/deadline", token=tokens["admin.one"], json={"start_date": "2026-11-23", "deadline_date": "2026-12-08"}).status_code == 400)  # Feast of Immaculate Conception
    r = call("PUT", "/api/deadline", token=tokens["admin.one"], json={"label": "New label", "start_date": "2026-11-23", "deadline_date": "2026-12-09"})
    check("PUT by admin updates the deadline (200)", r.status_code == 200 and r.get_json()["label"] == "New label")
    check("the response is marked no-store", call("GET", "/api/deadline", token=tokens["stud.one"]).headers.get("Cache-Control") == "no-store")

    # Test that old format with working_days still works (backward compatibility)
    period_file.write_text(json.dumps({"label": "Second term", "start_date": "2026-12-14", "working_days": 3}), encoding="utf-8")
    body = call("GET", "/api/deadline", token=tokens["stud.one"]).get_json()
    check("editing the period file with old format takes effect immediately (Mon 14 Dec + 3 = Thu 17 Dec)",
          body["label"] == "Second term" and body["deadline_date"] == "2026-12-17" and body["status"] == "NOT_STARTED")

    period_file.write_text("{broken", encoding="utf-8")
    r = call("GET", "/api/deadline", token=tokens["stud.one"])
    check("a broken data file gives a clear 503, not a crash", r.status_code == 503 and r.get_json()["error"]["code"] == "CALENDAR_UNAVAILABLE")
    check("the 503 does not reveal file names, paths or JSON details", all(word not in r.get_data(as_text=True) for word in (".json", "period_api", "broken", str(tmp))))

    real_clock_app = create_app({"DATABASE_PATH": path, "TESTING": True})
    r = real_clock_app.test_client().get("/api/deadline", headers={"Authorization": f"Bearer {call('POST', '/api/login', json={'username': 'stud.one', 'password': PASSWORD}).get_json()['token']}"})
    check("without a pinned date the API uses the real Philippine date", r.status_code == 200 and r.get_json()["today"] == today_ph().isoformat())

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)