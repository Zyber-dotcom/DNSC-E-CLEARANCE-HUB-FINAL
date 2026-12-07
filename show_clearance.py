"""Shows computed clearance status from the database.

Usage:  python show_clearance.py                  -> summary counts
        python show_clearance.py 2025-81367       -> one student, office by office
        python show_clearance.py --holds          -> every student who is on HOLD, with reasons
"""
import sys

from app import db
from app.clearance import get_student_clearance, list_clearances, summarize


def print_student(c):
    print(f"{c['name']}  ({c['student_id']})  {c['program_code']} year {c['year_level']}  Registrar: {c['registrar_status']}")
    print(f"OVERALL: {c['overall_status']}")
    for office in c["offices"]:
        note = ""
        if office["reason"]:
            note = office["reason"]
        elif not office["has_record"]:
            note = "(no record)"
        print(f"  {office['office_code']:<16} {office['status']:<8} {note}")


conn = db.get_connection()
try:
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    if arg is None:
        summary = summarize(list_clearances(conn))
        print(f"Students       : {summary['students']}")
        print(f"Overall CLEARED: {summary['cleared']}")
        print(f"Overall HOLD   : {summary['hold']}")
        print("HOLDs by office (a student can have more than one):")
        for code, count in summary["holds_by_office"].items():
            print(f"  {code:<16} {count}")
    elif arg == "--holds":
        for c in list_clearances(conn, overall="HOLD"):
            print(f"{c['student_id']}  {c['name']}")
            for hold in c["holds"]:
                print(f"    {hold['office_code']:<16} {hold['reason']}")
    else:
        clearance = get_student_clearance(conn, arg)
        if clearance is None:
            sys.exit(f"No student with number {arg!r} in the masterlist.")
        print_student(clearance)
finally:
    conn.close()