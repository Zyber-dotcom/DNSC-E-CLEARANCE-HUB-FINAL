"""Hub API tests (part 1). Run from the project root with:  python -m tests.test_api"""
import logging
import sqlite3
import sys
import tempfile
from pathlib import Path

from app import create_app, db
from app.students import sync_students
from app.users import create_user

logging.disable(logging.CRITICAL)   # expected errors would otherwise print server tracebacks

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def student(number):
    return {"student_id": f"2026-{number:05d}", "last_name": "Dela Cruz", "first_name": f"Juan{number}", "middle_initial": "A",
            "program_code": "IT", "program_name": "BS Information Technology", "year_level": 2,
            "email": f"s{number}@dnsc.edu.ph", "status": "ENROLLED"}


PASSWORD = "Str0ng-Pass!"
SQL_RECORD = ("INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at) "
              "VALUES (?, ?, ?, ?, 'IMPORT', '2026-11-23T00:00:00Z')")

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    path = Path(tmp) / "api.db"
    db.init_db(path)
    conn = db.get_connection(path)
    sync_students(conn, [student(1), student(2), student(3), student(4)])
    for row in [("2026-00001", "LIBRARY", "CLEARED", None), ("2026-00001", "ACCOUNTING", "CLEARED", None),
                ("2026-00002", "LIBRARY", "HOLD", "1 unreturned book(s)"), ("2026-00002", "ACCOUNTING", "HOLD", "unpaid balance of PHP 9,200.00"),
                ("2026-00003", "LIBRARY", "HOLD", "unpaid library fine of PHP 10.00"), ("2026-00003", "ACCOUNTING", "CLEARED", None)]:
        conn.execute(SQL_RECORD, row)
    conn.commit()
    create_user(conn, "stud.one", PASSWORD, "student", student_id="2026-00001")
    create_user(conn, "stud.two", PASSWORD, "student", student_id="2026-00002")
    create_user(conn, "staff.lib", PASSWORD, "staff", office_code="LIBRARY")
    create_user(conn, "staff.acc", PASSWORD, "staff", office_code="ACCOUNTING")
    create_user(conn, "admin.one", PASSWORD, "admin")
    conn.close()

    app = create_app({"DATABASE_PATH": path, "TESTING": True})
    client = app.test_client()

    def call(method, url, token=None, **kwargs):
        headers = kwargs.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return client.open(url, method=method, headers=headers, **kwargs)

    def login_as(username, password=PASSWORD):
        return call("POST", "/api/login", json={"username": username, "password": password})

    def code(response):
        return (response.get_json(silent=True) or {}).get("error", {}).get("code")

    tokens = {name: login_as(name).get_json()["token"] for name in ("stud.one", "stud.two", "staff.lib", "staff.acc", "admin.one")}

    # --- basics ---------------------------------------------------------------------
    r = call("GET", "/api/health")
    check("health check answers 200 without any login", r.status_code == 200 and r.get_json()["status"] == "ok")
    r = call("GET", "/api/nothing-here")
    check("an unknown address gives a JSON 404 in the standard error format",
          r.status_code == 404 and r.is_json and "code" in r.get_json()["error"] and "message" in r.get_json()["error"])
    r = call("GET", "/api/login")
    check("the wrong method gives a JSON 405", r.status_code == 405 and r.is_json)
    r = call("GET", "/api/health")
    check("API responses are marked no-store and nosniff",
          r.headers.get("Cache-Control") == "no-store" and r.headers.get("X-Content-Type-Options") == "nosniff")

    # --- login ------------------------------------------------------------------------
    r = login_as("stud.one")
    body = r.get_json()
    check("login with the right password gives 200, a token, and the user (never the password hash)",
          r.status_code == 200 and len(body["token"]) >= 40 and body["user"]["role"] == "student" and "password_hash" not in str(body))
    wrong = login_as("stud.one", "wrong-password")
    unknown = login_as("nobody.here", "wrong-password")
    check("a wrong password gives 401 INVALID_CREDENTIALS with a WWW-Authenticate header",
          wrong.status_code == 401 and code(wrong) == "INVALID_CREDENTIALS" and "Bearer" in wrong.headers.get("WWW-Authenticate", ""))
    check("an unknown username gets exactly the same response as a wrong password", unknown.status_code == 401 and unknown.get_json() == wrong.get_json())
    check("a body that is not JSON gives 415", call("POST", "/api/login", data="username=a", content_type="text/plain").status_code == 415)
    r = call("POST", "/api/login", data="{bad json", content_type="application/json")
    check("broken JSON gives 400 INVALID_JSON", r.status_code == 400 and code(r) == "INVALID_JSON")
    check("a JSON list instead of an object gives 400", call("POST", "/api/login", json=["a", "b"]).status_code == 400)
    check("a missing field gives 400 INVALID_FIELDS", code(call("POST", "/api/login", json={"username": "stud.one"})) == "INVALID_FIELDS")
    check("an extra field gives 400 INVALID_FIELDS",
          code(call("POST", "/api/login", json={"username": "stud.one", "password": PASSWORD, "role": "admin"})) == "INVALID_FIELDS")
    check("a password that is not text gives 400", call("POST", "/api/login", json={"username": "stud.one", "password": 12345}).status_code == 400)
    r = call("POST", "/api/login", json={"username": "admin.one' OR '1'='1", "password": "' OR '1'='1"})
    check("SQL injection at login gives 401 and the users table is intact",
          r.status_code == 401 and sqlite3.connect(path).execute("SELECT COUNT(*) FROM users").fetchone()[0] == 5)
    r = call("POST", "/api/login", data=b"x" * (70 * 1024), content_type="application/json")
    check("a request body over 64 KB is refused with 413", r.status_code == 413 and r.is_json)

    # --- tokens on protected endpoints ---------------------------------------------------
    check("no token gives 401 TOKEN_MISSING", call("GET", "/api/me").status_code == 401 and code(call("GET", "/api/me")) == "TOKEN_MISSING")
    check("a malformed Authorization header gives 401",
          all(call("GET", "/api/me", headers={"Authorization": h}).status_code == 401 for h in ("Token abc", "Bearer", "Basic dXNlcjpwYXNz", "garbage")))
    r = call("GET", "/api/me", token="A" * 43)
    check("a made-up token gives 401 TOKEN_INVALID", r.status_code == 401 and code(r) == "TOKEN_INVALID")
    r = call("GET", "/api/me", token=tokens["stud.one"])
    check("GET /api/me tells the caller who they are", r.status_code == 200 and r.get_json()["username"] == "stud.one" and r.get_json()["student_id"] == "2026-00001")

    expired_login = login_as("stud.two").get_json()["token"]
    other = sqlite3.connect(path)
    other.execute("UPDATE auth_tokens SET expires_at = '2000-01-01T00:00:00Z'")
    other.commit()
    other.close()
    r = call("GET", "/api/me", token=expired_login)
    check("an expired token gives 401 TOKEN_EXPIRED", r.status_code == 401 and code(r) == "TOKEN_EXPIRED")
    tokens = {name: login_as(name).get_json()["token"] for name in ("stud.one", "stud.two", "staff.lib", "staff.acc", "admin.one")}

    # --- one student's clearance ------------------------------------------------------------
    r = call("GET", "/api/clearance/2026-00001", token=tokens["stud.one"])
    body = r.get_json()
    check("a student sees their own clearance: overall status, 3 offices, holds",
          r.status_code == 200 and body["overall_status"] == "CLEARED" and len(body["offices"]) == 3 and body["holds"] == [])
    r = call("GET", "/api/clearance/2026-00002", token=tokens["stud.two"])
    body = r.get_json()
    check("a student on hold sees every reason in full",
          body["overall_status"] == "HOLD" and [h["office_code"] for h in body["holds"]] == ["LIBRARY", "ACCOUNTING"]
          and "9,200.00" in body["holds"][1]["reason"])
    r = call("GET", "/api/clearance/2026-00002", token=tokens["stud.one"])
    check("a student asking for ANOTHER student gets 403 FORBIDDEN", r.status_code == 403 and code(r) == "FORBIDDEN")
    r = call("GET", "/api/clearance/2026-00999", token=tokens["stud.one"])
    check("a student asking for a number that does not exist gets the same 403 (no way to find real numbers)",
          r.status_code == 403 and code(r) == "FORBIDDEN")
    check("no token on a clearance gives 401", call("GET", "/api/clearance/2026-00001").status_code == 401)
    for bad, description in (("abc", "letters"), ("2026-1234", "too short"), ("x'; DROP TABLE students;--", "SQL injection"),
        ("..%2F..%2Fadmin", "path traversal"), ("\uff12\uff10\uff12\uff16-\uff10\uff10\uff10\uff10\uff11", "full-width digits")):
        r = call("GET", f"/api/clearance/{bad}", token=tokens["staff.lib"])
        check(f"a malformed student number is refused ({description})", r.status_code in (400, 404) and r.status_code != 500)
    check("the students table survived the injection attempt", sqlite3.connect(path).execute("SELECT COUNT(*) FROM students").fetchone()[0] == 4)
    r = call("GET", "/api/clearance/2026-00003", token=tokens["staff.lib"])
    check("staff can look up any student", r.status_code == 200 and r.get_json()["student_id"] == "2026-00003")
    r = call("GET", "/api/clearance/2026-00999", token=tokens["staff.lib"])
    check("staff asking for an unknown student gets 404 NOT_FOUND", r.status_code == 404 and code(r) == "NOT_FOUND")
    r = call("GET", "/api/clearance/2026-00002", token=tokens["admin.one"])
    check("an admin sees every office's reason in full", r.status_code == 200 and "9,200.00" in r.get_json()["holds"][1]["reason"])

    r = call("GET", "/api/clearance/2026-00002", token=tokens["staff.lib"])
    body = r.get_json()
    library = next(o for o in body["offices"] if o["office_code"] == "LIBRARY")
    accounting = next(o for o in body["offices"] if o["office_code"] == "ACCOUNTING")
    check("Library staff see the Library reason but NOT the Accounting amount (need to know)",
          library["reason"] == "1 unreturned book(s)" and accounting["status"] == "HOLD"
          and "9,200" not in str(body) and accounting["reason"] == "Details are held by the Accounting / Cashier office")

    audit = sqlite3.connect(path).execute("SELECT * FROM audit_log WHERE action = 'VIEW_CLEARANCE'").fetchall()
    viewed = {row[3] for row in audit}
    check("looking up someone else's record is audit-logged; a student viewing their own is not",
          len(audit) == 3 and viewed == {"2026-00002", "2026-00003"})

    # --- the list -------------------------------------------------------------------------------
    check("a student cannot list clearances (403)", call("GET", "/api/clearance", token=tokens["stud.one"]).status_code == 403)
    r = call("GET", "/api/clearance?hold_office=LIBRARY", token=tokens["staff.lib"])
    body = r.get_json()
    check("Library staff list the students on hold at the Library (students 2 and 3)",
          r.status_code == 200 and body["total"] == 2 and [i["student_id"] for i in body["items"]] == ["2026-00002", "2026-00003"])
    check("in that list, staff still do not see another office's details", "9,200" not in str(body))
    check("staff asking for ANOTHER office's list get 403",
          call("GET", "/api/clearance?hold_office=ACCOUNTING", token=tokens["staff.lib"]).status_code == 403)
    check("staff must name their office (403 without hold_office)", call("GET", "/api/clearance", token=tokens["staff.lib"]).status_code == 403)
    r = call("GET", "/api/clearance", token=tokens["admin.one"])
    check("an admin lists everyone (4 students)", r.status_code == 200 and r.get_json()["total"] == 4 and len(r.get_json()["items"]) == 4)
    r = call("GET", "/api/clearance?status=HOLD", token=tokens["admin.one"])
    check("filter status=HOLD returns students 2, 3 and 4 (student 4 has no Accounting record)",
          [i["student_id"] for i in r.get_json()["items"]] == ["2026-00002", "2026-00003", "2026-00004"])
    r = call("GET", "/api/clearance?status=CLEARED", token=tokens["admin.one"])
    check("filter status=CLEARED returns student 1 only", [i["student_id"] for i in r.get_json()["items"]] == ["2026-00001"])
    r = call("GET", "/api/clearance?hold_office=ACCOUNTING&status=HOLD", token=tokens["admin.one"])
    check("filters combine (Accounting holds: students 2 and 4)", [i["student_id"] for i in r.get_json()["items"]] == ["2026-00002", "2026-00004"])
    r = call("GET", "/api/clearance?size=2&page=2", token=tokens["admin.one"])
    body = r.get_json()
    check("paging works: page 2 of size 2 holds students 3 and 4, total is still 4",
          body["total"] == 4 and body["page"] == 2 and [i["student_id"] for i in body["items"]] == ["2026-00003", "2026-00004"])
    for query in ("status=MAYBE", "hold_office=CANTEEN", "page=0", "page=abc", "size=1000", "size=-1", "debug=1", "status=HOLD' OR '1'='1"):
        check(f"a bad query parameter is refused with 400 ({query[:24]})", call("GET", f"/api/clearance?{query}", token=tokens["admin.one"]).status_code == 400)

    # --- logout ---------------------------------------------------------------------------------
    r = call("POST", "/api/logout", token=tokens["stud.one"])
    check("logout answers 204 with no body", r.status_code == 204 and r.data == b"")
    check("after logout the same token is refused (401)", call("GET", "/api/me", token=tokens["stud.one"]).status_code == 401)
    check("logging out twice is refused (401)", call("POST", "/api/logout", token=tokens["stud.one"]).status_code == 401)
    check("logout needs a token", call("POST", "/api/logout").status_code == 401)

    # --- unexpected errors never leak details --------------------------------------------------
    boom_app = create_app({"DATABASE_PATH": path, "TESTING": True})

    @boom_app.get("/api/boom")
    def boom():
        raise RuntimeError("secret internal detail: C:\\private\\path")

    r = boom_app.test_client().get("/api/boom")
    check("an unexpected crash gives a generic JSON 500 without internal details",
          r.status_code == 500 and code(r) == "SERVER_ERROR" and "secret" not in r.get_data(as_text=True))

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)