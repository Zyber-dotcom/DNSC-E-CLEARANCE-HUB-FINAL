"""Hub API tests (part 3: admin data). Run from the project root with:  python -m tests.test_admin"""
import logging
import sqlite3
import sys
import tempfile
from pathlib import Path

from app import create_app, db
from app.audit import log_event
from app.students import sync_students
from app.users import create_user

logging.disable(logging.CRITICAL)

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def student(number):
    return {"student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": f"Juan{number}", "middle_initial": "A",
            "program_code": "IT", "program_name": "BS Information Technology", "year_level": 2,
            "email": f"s{number}@dnsc.edu.ph", "status": "ENROLLED"}


PASSWORD = "Str0ng-Pass!"

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    path = Path(tmp) / "admin.db"
    db.init_db(path)
    conn = db.get_connection(path)
    sync_students(conn, [student(1), student(2), student(3)])
    rec = ("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
           "VALUES (?, ?, ?, ?, 'IMPORT', '2026-11-23T00:00:00Z')")
    for row in [("2026-00001", "LIBRARY", "CLEARED", None), ("2026-00001", "ACCOUNTING", "CLEARED", None),
                ("2026-00002", "LIBRARY", "HOLD", "1 unreturned book(s)"), ("2026-00002", "ACCOUNTING", "HOLD", "unpaid balance of PHP 9,200.00")]:
        conn.execute(rec, row)
    # 25 import batches alternating Library / Accounting, so paging and the source filter have something to do
    for n in range(1, 26):
        conn.execute("INSERT INTO import_batches (source, file_name, file_sha256, nonce, total_records, accepted_count, rejected_count, imported_at) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     ("LIBRARY" if n % 2 else "ACCOUNTING", f"file_{n:02d}.xml", "a" * 64, f"secret-nonce-{n:02d}", 10, 9, 1, f"2026-11-{n:02d}T00:00:00Z"))
    conn.execute("INSERT INTO reject_log (batch_id, row_ref, reason, raw_data, logged_at) VALUES (1, 'row 4', 'BAD_ID: not a student number', '{\"studentNo\": \"<b>x</b>\"}', '2026-11-01T00:00:00Z')")
    conn.execute("INSERT INTO reject_log (batch_id, row_ref, reason, raw_data, logged_at) VALUES (1, 'row 7', 'BAD_AMOUNT: not a valid amount', '{}', '2026-11-01T00:00:01Z')")
    conn.execute("INSERT INTO reject_log (batch_id, row_ref, reason, raw_data, logged_at) VALUES (2, 'row 1', 'DUPLICATE', '{}', '2026-11-02T00:00:00Z')")
    conn.commit()
    create_user(conn, "stud.two", PASSWORD, "student", student_id="2026-00002")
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

    def code(response):
        return (response.get_json(silent=True) or {}).get("error", {}).get("code")

    tokens = {n: call("POST", "/api/login", json={"username": n, "password": PASSWORD}).get_json()["token"]
              for n in ("stud.two", "staff.lib", "admin.one")}
    admin = tokens["admin.one"]

    # --- who may read ---------------------------------------------------------------------------------
    for endpoint in ("/api/imports", "/api/rejects", "/api/audit", "/api/summary"):
        check(f"{endpoint}: no token gives 401", call("GET", endpoint).status_code == 401)
        check(f"{endpoint}: a student gets 403", call("GET", endpoint, token=tokens["stud.two"]).status_code == 403)
        check(f"{endpoint}: office staff get 403", call("GET", endpoint, token=tokens["staff.lib"]).status_code == 403)
        check(f"{endpoint}: an admin gets 200", call("GET", endpoint, token=admin).status_code == 200)

    # --- imports ----------------------------------------------------------------------------------------
    body = call("GET", "/api/imports", token=admin).get_json()
    first = body["items"][0]
    check("imports: default page has 20 of 25 batches, newest first (batch 25)",
          body["total"] == 25 and body["size"] == 20 and len(body["items"]) == 20 and first["batch_id"] == 25 and body["items"][-1]["batch_id"] == 6)
    check("imports: each item has the batch facts", set(first) == {"batch_id", "source", "file_name", "file_sha256", "total_records", "accepted_count", "rejected_count", "imported_at"})
    check("imports: the one-time nonce is never shown", "secret-nonce" not in call("GET", "/api/imports?size=50", token=admin).get_data(as_text=True))
    body = call("GET", "/api/imports?page=2&size=20", token=admin).get_json()
    check("imports: page 2 holds the last 5 batches", [i["batch_id"] for i in body["items"]] == [5, 4, 3, 2, 1])
    body = call("GET", "/api/imports?source=ACCOUNTING&size=50", token=admin).get_json()
    check("imports: filter source=ACCOUNTING gives the 12 even batches", body["total"] == 12 and all(i["source"] == "ACCOUNTING" for i in body["items"]))
    body = call("GET", "/api/imports?source=LIBRARY", token=admin).get_json()
    check("imports: filter source=LIBRARY gives 13 in total", body["total"] == 13)

    # --- rejects ------------------------------------------------------------------------------------------
    body = call("GET", "/api/rejects", token=admin).get_json()
    check("rejects: 3 records, newest first, with reason and raw row",
          body["total"] == 3 and [i["reject_id"] for i in body["items"]] == [3, 2, 1] and body["items"][2]["reason"].startswith("BAD_ID")
          and "<b>x</b>" in body["items"][2]["raw_data"])
    body = call("GET", "/api/rejects?batch_id=1", token=admin).get_json()
    check("rejects: filter batch_id=1 gives its 2 records", body["total"] == 2 and all(i["batch_id"] == 1 for i in body["items"]))
    check("rejects: a batch with none gives an empty list (200)", call("GET", "/api/rejects?batch_id=24", token=admin).get_json()["items"] == [])

    # --- audit ------------------------------------------------------------------------------------------------
    log_event(conn := db.get_connection(path), None, "LOGIN_FAILED", detail="username=ghost")
    conn.close()
    body = call("GET", "/api/audit?size=50", token=admin).get_json()
    actions = [i["action"] for i in body["items"]]
    check("audit: the logins from this test are listed, newest first, with the username",
          "LOGIN_OK" in actions and body["items"][0]["action"] == "LOGIN_FAILED" and body["items"][0]["username"] is None
          and any(i["username"] == "admin.one" for i in body["items"]))
    check("audit: each item has the audit fields", set(body["items"][0]) == {"audit_id", "user_id", "username", "action", "student_id", "office_code", "detail", "created_at"})
    check("audit: no password or token text appears anywhere in it", PASSWORD not in str(body) and tokens["admin.one"] not in str(body))

    r = call("POST", "/api/clearance/2026-00002/LIBRARY/signoff", token=tokens["staff.lib"], json={})
    check("setup: Library staff sign off student 2 (Step 16 endpoint)", r.status_code == 200)
    body = call("GET", "/api/audit?action=SIGNOFF", token=admin).get_json()
    check("audit: the sign-off shows who, which student, which office and the detail",
          body["total"] == 1 and body["items"][0]["username"] == "staff.lib" and body["items"][0]["student_id"] == "2026-00002"
          and body["items"][0]["office_code"] == "LIBRARY" and body["items"][0]["detail"] == "HOLD -> CLEARED")
    check("audit: filter by student_id finds that student's entries", call("GET", "/api/audit?student_id=2026-00002", token=admin).get_json()["total"] == 1)
    check("audit: filter by office_code finds that office's entries", call("GET", "/api/audit?office_code=LIBRARY", token=admin).get_json()["total"] == 1)
    check("audit: filters combine (SIGNOFF + wrong student gives none)", call("GET", "/api/audit?action=SIGNOFF&student_id=2026-00001", token=admin).get_json()["total"] == 0)
    body = call("GET", "/api/audit?size=2&page=2", token=admin).get_json()
    check("audit: paging works (page 2 of size 2)", body["page"] == 2 and body["size"] == 2 and len(body["items"]) == 2 and body["total"] > 4)

    # --- summary ---------------------------------------------------------------------------------------------------
    body = call("GET", "/api/summary", token=admin).get_json()
    check("summary: counts students, cleared, hold and holds per office (student 2 is now Accounting only)",
          body["students"] == 3 and body["cleared"] == 1 and body["hold"] == 2
          and body["holds_by_office"] == {"LIBRARY": 0, "ACCOUNTING": 2, "STUDENT_AFFAIRS": 0})

    # --- bad input -----------------------------------------------------------------------------------------------------
    for query in ("/api/imports?source=CANTEEN", "/api/imports?source=library", "/api/imports?debug=1", "/api/imports?size=1000", "/api/imports?page=0",
                  "/api/rejects?batch_id=abc", "/api/rejects?batch_id=0", "/api/rejects?batch_id=1%27%20OR%20%271%27=%271", "/api/rejects?source=LIBRARY",
                  "/api/audit?action=signoff", "/api/audit?action=SIGNOFF%27%20OR%20%271%27=%271", "/api/audit?student_id=abc",
                  "/api/audit?office_code=CANTEEN", "/api/audit?user=1", "/api/summary?x=1"):
        r = call("GET", query, token=admin)
        check(f"a bad admin query is refused with 400 ({query[5:45]})", r.status_code == 400 and code(r) in ("INVALID_PARAMETER", "UNKNOWN_PARAMETER"))
    check("the admin tables survived all the injection attempts",
          sqlite3.connect(path).execute("SELECT (SELECT COUNT(*) FROM import_batches), (SELECT COUNT(*) FROM reject_log)").fetchone() == (25, 3))
    check("admin endpoints are read-only: POST is refused (405)", call("POST", "/api/imports", token=admin, json={}).status_code == 405)
    check("admin responses are marked no-store", call("GET", "/api/audit", token=admin).headers.get("Cache-Control") == "no-store")

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)