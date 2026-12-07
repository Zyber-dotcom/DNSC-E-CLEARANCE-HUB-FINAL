"""Digital clearance slip & QR tests (Step 23, R15 & R4). Run from project root with:  python -m tests.test_slip"""
import logging
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import create_app, db
from app.qr import render_qr_svg
from app.slip import SlipError, issue_clearance_slip, verify_clearance_slip
from app.students import sync_students
from app.users import create_user

logging.disable(logging.CRITICAL)

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def student(number):
    return {
        "student_id": f"2026-{number:05d}",
        "last_name": "Mante",
        "first_name": f"Cyril{number}",
        "middle_initial": "F",
        "program_code": "IT",
        "program_name": "BS Information Technology",
        "year_level": 3,
        "email": f"s{number}@dnsc.edu.ph",
        "status": "ENROLLED",
    }


PASSWORD = "Str0ng-Pass!"
TEST_HMAC_KEY = "unit-test-hmac-secret-key-2026"

# --- unit tests for pure-Python QR SVG generation -------------------------------------------
svg_text = render_qr_svg("sample-token-payload.0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef")
svg_root = ET.fromstring(svg_text)
check("render_qr_svg produces a valid SVG element with dark QR modules",
      svg_root.tag.endswith("svg") and len(svg_root.findall(".//{http://www.w3.org/2000/svg}rect")) > 50)

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    path = Path(tmp) / "slip.db"
    db.init_db(path)
    conn = db.get_connection(path)
    sync_students(conn, [student(1), student(2)])
    rec = ("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
           "VALUES (?, ?, ?, ?, 'IMPORT', '2026-11-25T00:00:00Z')")
    for row in [
        ("2026-00001", "LIBRARY", "CLEARED", None),
        ("2026-00001", "ACCOUNTING", "CLEARED", None),
        ("2026-00002", "LIBRARY", "HOLD", "1 unreturned book(s)"),
        ("2026-00002", "ACCOUNTING", "CLEARED", None),
    ]:
        conn.execute(rec, row)
    conn.commit()
    create_user(conn, "stud.cleared", PASSWORD, "student", student_id="2026-00001")
    create_user(conn, "stud.hold", PASSWORD, "student", student_id="2026-00002")
    create_user(conn, "staff.lib", PASSWORD, "staff", office_code="LIBRARY")
    create_user(conn, "admin.one", PASSWORD, "admin")

    # --- unit tests for slip signing, tamper detection, expiry, and revocation --------------
    t0 = datetime(2026, 11, 25, 8, 0, tzinfo=timezone.utc)
    slip = issue_clearance_slip(conn, "2026-00001", TEST_HMAC_KEY, now=t0, ttl_hours=24)
    check("issue_clearance_slip returns signed token, short code, and QR SVG for CLEARED student",
          slip["overall_status"] == "CLEARED"
          and slip["short_code"].startswith("DNSC-")
          and "." in slip["token"]
          and "<svg" in slip["qr_svg"])

    verified = verify_clearance_slip(conn, slip["token"], TEST_HMAC_KEY, now=t0 + timedelta(hours=2))
    check("verify_clearance_slip accepts valid untampered slip within validity window",
          verified["valid"] is True and verified["status"] == "VALID" and verified["student_id"] == "2026-00001")

    tampered = ("A" if slip["token"][0] != "A" else "B") + slip["token"][1:]
    try:
        verify_clearance_slip(conn, tampered, TEST_HMAC_KEY, now=t0 + timedelta(hours=1))
        check("tampered slip token is rejected", False)
    except SlipError as err:
        check("tampered slip token is rejected with INVALID_SLIP", err.code == "INVALID_SLIP")

    try:
        verify_clearance_slip(conn, slip["token"], "wrong-hmac-key", now=t0 + timedelta(hours=1))
        check("slip signed with wrong key is rejected", False)
    except SlipError as err:
        check("slip signed with wrong key is rejected with INVALID_SLIP", err.code == "INVALID_SLIP")

    try:
        verify_clearance_slip(conn, slip["token"], TEST_HMAC_KEY, now=t0 + timedelta(hours=25))
        check("expired slip is rejected", False)
    except SlipError as err:
        check("expired slip is rejected with SLIP_EXPIRED", err.code == "SLIP_EXPIRED")

    conn.close()

    # --- API tests --------------------------------------------------------------------------
    app = create_app({"DATABASE_PATH": path, "HUB_HMAC_KEY": TEST_HMAC_KEY, "TESTING": True})
    client = app.test_client()

    def call(method, url, token=None, **kwargs):
        headers = kwargs.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return client.open(url, method=method, headers=headers, **kwargs)

    tokens = {
        name: call("POST", "/api/login", json={"username": name, "password": PASSWORD}).get_json()["token"]
        for name in ("stud.cleared", "stud.hold", "staff.lib", "admin.one")
    }

    # --- RBAC & issuance checks -------------------------------------------------------------
    check("slip issue: missing token returns 401", call("GET", "/api/slip/2026-00001").status_code == 401)
    check("slip issue: student cannot fetch another student's slip (403)",
          call("GET", "/api/slip/2026-00001", token=tokens["stud.hold"]).status_code == 403)
    check("slip issue: student on HOLD gets 409 NOT_CLEARED",
          call("GET", "/api/slip/2026-00002", token=tokens["stud.hold"]).status_code == 409)
    check("slip issue: invalid student_id format returns 400",
          call("GET", "/api/slip/bad-id", token=tokens["staff.lib"]).status_code == 400)
    check("slip issue: unknown query parameter returns 400",
          call("GET", "/api/slip/2026-00001?extra=1", token=tokens["stud.cleared"]).status_code == 400)

    r_issue = call("GET", "/api/slip/2026-00001", token=tokens["stud.cleared"])
    issued_data = r_issue.get_json()
    check("slip issue: cleared student gets 200 with signed token, short_code, and QR SVG",
          r_issue.status_code == 200
          and issued_data["student_id"] == "2026-00001"
          and issued_data["short_code"].startswith("DNSC-")
          and "<svg" in issued_data["qr_svg"]
          and r_issue.headers.get("Cache-Control") == "no-store")

    # --- verification endpoint checks -------------------------------------------------------
    check("slip verify: missing token returns 401",
          call("POST", "/api/slip/verify", json={"token": issued_data["token"]}).status_code == 401)
    check("slip verify: student role is forbidden (403)",
          call("POST", "/api/slip/verify", token=tokens["stud.cleared"], json={"token": issued_data["token"]}).status_code == 403)
    check("slip verify: rejects extra JSON fields with 400 (R11)",
          call("POST", "/api/slip/verify", token=tokens["staff.lib"], json={"token": issued_data["token"], "extra": 1}).status_code == 400)

    r_verify = call("POST", "/api/slip/verify", token=tokens["staff.lib"], json={"token": issued_data["token"]})
    v_data = r_verify.get_json()
    check("slip verify: office staff verifies authentic slip as VALID (200)",
          r_verify.status_code == 200 and v_data["valid"] is True and v_data["status"] == "VALID"
          and v_data["short_code"] == issued_data["short_code"])

    r_tamper = call("POST", "/api/slip/verify", token=tokens["staff.lib"], json={"token": issued_data["token"][:-2] + "ff"})
    check("slip verify: altered signature returns 400 INVALID_SLIP",
          r_tamper.status_code == 400 and r_tamper.get_json()["error"]["code"] == "INVALID_SLIP")

    # --- live hold placed AFTER slip was issued ---------------------------------------------
    r_hold = call("POST", "/api/clearance/2026-00001/LIBRARY/hold", token=tokens["staff.lib"], json={"reason": "Late book return"})
    check("setup: Library staff places hold on student 1 after slip issuance", r_hold.status_code == 200)

    r_revoked = call("POST", "/api/slip/verify", token=tokens["admin.one"], json={"token": issued_data["token"]})
    rev_data = r_revoked.get_json()
    check("slip verify: detects hold placed after slip issuance (valid=False, status=REVOKED_HOLD)",
          r_revoked.status_code == 200 and rev_data["valid"] is False and rev_data["status"] == "REVOKED_HOLD")

    # --- audit log checks -------------------------------------------------------------------
    audit = call("GET", "/api/audit?size=20", token=tokens["admin.one"]).get_json()
    actions = [item["action"] for item in audit["items"]]
    check("slip audit: ISSUE_SLIP and VERIFY_SLIP are recorded in the audit log",
          "ISSUE_SLIP" in actions and "VERIFY_SLIP" in actions)

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)