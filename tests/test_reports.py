"""Registrar report tests (Step 22, R10 & R16). Run from the project root with:  python -m tests.test_reports"""
import csv
import io
import json
import logging
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from app import create_app, db
from app.reports import mask_student_id
from app.students import sync_students
from app.users import create_user

logging.disable(logging.CRITICAL)

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def student(number, last_name="Dela Cruz"):
    return {
        "student_id": f"2026-{number:05d}",
        "last_name": last_name,
        "first_name": f"Juan{number}",
        "middle_initial": "A",
        "program_code": "IT",
        "program_name": "BS Information Technology",
        "year_level": 3,
        "email": f"s{number}@dnsc.edu.ph",
        "status": "ENROLLED",
    }


PASSWORD = "Str0ng-Pass!"

# --- unit tests for ID masking (R16) --------------------------------------------------------
check("mask_student_id masks middle digits while keeping year and last two digits",
      mask_student_id("2026-12345") == "2026-***45" and mask_student_id("2026-00001") == "2026-***01")

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    path = Path(tmp) / "reports.db"
    db.init_db(path)
    conn = db.get_connection(path)
    # Include XML special chars (&) and a CSV formula prefix (=) in names to test safe serialization
    sync_students(conn, [student(1, "Santos & Reyes"), student(2, "=SUM(1,2)")])
    rec = ("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
           "VALUES (?, ?, ?, ?, 'IMPORT', '2026-11-25T00:00:00Z')")
    for row in [
        ("2026-00001", "LIBRARY", "CLEARED", None),
        ("2026-00001", "ACCOUNTING", "CLEARED", None),
        ("2026-00002", "LIBRARY", "HOLD", "1 unreturned book(s)"),
        ("2026-00002", "ACCOUNTING", "HOLD", "unpaid balance of PHP 5,000.00"),
    ]:
        conn.execute(rec, row)
    conn.commit()
    create_user(conn, "stud.one", PASSWORD, "student", student_id="2026-00001")
    create_user(conn, "staff.lib", PASSWORD, "staff", office_code="LIBRARY")
    create_user(conn, "admin.one", PASSWORD, "admin")
    conn.close()

    app = create_app({"DATABASE_PATH": path, "TESTING": True})
    client = app.test_client()

    def call(method, url, token=None, **kwargs):
        headers = kwargs.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return client.open(url, method=method, headers=headers, **kwargs)

    tokens = {
        name: call("POST", "/api/login", json={"username": name, "password": PASSWORD}).get_json()["token"]
        for name in ("stud.one", "staff.lib", "admin.one")
    }
    admin = tokens["admin.one"]

    # --- authentication & RBAC (R12) --------------------------------------------------------
    check("reports: missing token returns 401", call("GET", "/api/reports/registrar").status_code == 401)
    check("reports: student gets 403", call("GET", "/api/reports/registrar", token=tokens["stud.one"]).status_code == 403)
    check("reports: staff gets 403", call("GET", "/api/reports/registrar", token=tokens["staff.lib"]).status_code == 403)
    check("reports: POST is not allowed (405)", call("POST", "/api/reports/registrar", token=admin, json={}).status_code == 405)

    # --- input allow-list validation (R11) --------------------------------------------------
    for bad_url in (
        "/api/reports/registrar?format=pdf",
        "/api/reports/registrar?format=CSV",
        "/api/reports/registrar?status=PENDING",
        "/api/reports/registrar?masked=yes",
        "/api/reports/registrar?extra=1",
    ):
        r = call("GET", bad_url, token=admin)
        err_code = (r.get_json(silent=True) or {}).get("error", {}).get("code")
        check(f"reports: rejects invalid query with 400 ({bad_url.split('?', 1)[1]})",
              r.status_code == 400 and err_code in ("INVALID_PARAMETER", "UNKNOWN_PARAMETER"))

    # --- CSV export (default format, masked IDs, formula-injection protection) -------------
    r_csv = call("GET", "/api/reports/registrar", token=admin)
    csv_text = r_csv.get_data(as_text=True)
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    check("reports CSV: 200 status, text/csv content-type, attachment disposition, no-store",
          r_csv.status_code == 200
          and r_csv.mimetype == "text/csv"
          and "attachment; filename=" in r_csv.headers.get("Content-Disposition", "")
          and r_csv.headers.get("Cache-Control") == "no-store")
    check("reports CSV: masks student IDs by default and never exposes full IDs",
          [row["student_id"] for row in rows] == ["2026-***01", "2026-***02"]
          and "2026-00001" not in csv_text
          and "2026-00002" not in csv_text)
    check("reports CSV: includes per-office status, overall status, and hold offices",
          rows[0]["overall_status"] == "CLEARED"
          and rows[0]["hold_count"] == "0"
          and rows[1]["overall_status"] == "HOLD"
          and rows[1]["library_status"] == "HOLD"
          and rows[1]["accounting_status"] == "HOLD"
          and "Library" in rows[1]["hold_offices"]
          and "Accounting" in rows[1]["hold_offices"])
    check("reports CSV: neutralizes spreadsheet formula prefixes",
          rows[1]["name"].startswith("'=SUM(1,2)"))

    # --- JSON export (R10 & R16) ------------------------------------------------------------
    r_json = call("GET", "/api/reports/registrar?format=json", token=admin)
    json_text = r_json.get_data(as_text=True)
    payload = json.loads(json_text)
    check("reports JSON: 200 status, application/json, valid structure with masked IDs",
          r_json.status_code == 200
          and r_json.mimetype == "application/json"
          and payload["masked"] is True
          and payload["total"] == 2
          and payload["summary"]["cleared"] == 1
          and payload["summary"]["hold"] == 1
          and [s["student_id"] for s in payload["students"]] == ["2026-***01", "2026-***02"]
          and "2026-00001" not in json_text)

    # --- XML export (R10 & R16) -------------------------------------------------------------
    r_xml = call("GET", "/api/reports/registrar?format=xml", token=admin)
    xml_text = r_xml.get_data(as_text=True)
    root = ET.fromstring(xml_text)
    xml_students = root.findall("./students/student")
    check("reports XML: 200 status, application/xml, well-formed XML with masked IDs",
          r_xml.status_code == 200
          and r_xml.mimetype == "application/xml"
          and root.tag == "registrar_report"
          and root.attrib["masked"] == "true"
          and len(xml_students) == 2
          and [s.findtext("student_id") for s in xml_students] == ["2026-***01", "2026-***02"]
          and "2026-00001" not in xml_text)
    check("reports XML: safely escapes special characters in student names and includes office statuses",
          xml_students[0].findtext("name") == "Santos & Reyes, Juan1 A."
          and xml_students[1].find("./offices/office[@code='LIBRARY']").text == "HOLD")

    # --- status filter and unmasked option --------------------------------------------------
    r_hold = call("GET", "/api/reports/registrar?format=json&status=HOLD", token=admin).get_json()
    check("reports filter: status=HOLD returns only students on hold",
          r_hold["total"] == 1 and r_hold["students"][0]["student_id"] == "2026-***02")

    r_unmasked = call("GET", "/api/reports/registrar?format=json&masked=false", token=admin).get_json()
    check("reports unmasked: masked=false returns full student IDs when requested by admin",
          r_unmasked["masked"] is False
          and [s["student_id"] for s in r_unmasked["students"]] == ["2026-00001", "2026-00002"])

    # --- audit log entry (R16) --------------------------------------------------------------
    audit_body = call("GET", "/api/audit?action=EXPORT_REPORT", token=admin).get_json()
    check("reports audit: exports are recorded in the audit log with format details",
          audit_body["total"] >= 1
          and audit_body["items"][0]["username"] == "admin.one"
          and "format=" in audit_body["items"][0]["detail"])

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)