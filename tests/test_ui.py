"""Hub web page tests (Step 17). Run from the project root with:  python -m tests.test_ui"""
import logging
import re
import sys
import tempfile
from pathlib import Path

from app import create_app

logging.disable(logging.CRITICAL)

results = []
ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "app" / "templates"
STATIC = ROOT / "app" / "static"


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    app = create_app({"DATABASE_PATH": Path(tmp) / "ui.db", "TESTING": True})
    client = app.test_client()

    # --- routes ---------------------------------------------------------------------------------
    r = client.get("/")
    check("the home address / sends visitors to the Vue interface (302 to /app/)",
          r.status_code == 302 and r.headers["Location"].endswith("/app/"))
    plain = client.get("/login")
    check("/login and /home also lead to the Vue interface unless ?classic=1 is added",
          plain.status_code == 302 and plain.headers["Location"].endswith("/app/#/login")
          and client.get("/home").status_code == 302 and client.get("/home").headers["Location"].endswith("/app/"))
    login = client.get("/login?classic=1")
    login_html = login.get_data(as_text=True)
    check("the login page answers 200 as HTML", login.status_code == 200 and login.mimetype == "text/html")
    check("the login form has a username field, a password field and a submit button",
          'id="login-form"' in login_html and 'name="username"' in login_html and 'type="password"' in login_html
          and 'type="submit"' in login_html)
    check("the fields tell password managers what they are (autocomplete) and have labels",
          'autocomplete="username"' in login_html and 'autocomplete="current-password"' in login_html
          and 'for="username"' in login_html and 'for="password"' in login_html)
    check("the page is mobile friendly (viewport meta) and has a title", 'name="viewport"' in login_html and "<title>Log in" in login_html)
    home = client.get("/home?classic=1")
    home_html = home.get_data(as_text=True)
    check("the home page answers 200 as HTML and has a logout button", home.status_code == 200 and 'id="logout-button"' in home_html)
    check("the home page itself carries no student data (only its script loads it, with a token)",
          not [n for n in re.findall(r"\d{4}-\d{5}", home_html) if n != "2026-12345"] and "Welcome," not in home_html)   # 2026-12345 is only the example in the lookup box
    check("the login page cannot be posted to directly (405)", client.post("/login").status_code == 405)

    # --- security headers -----------------------------------------------------------------------
    csp = login.headers.get("Content-Security-Policy", "")
    script_src = next((part for part in csp.split(";") if part.strip().startswith("script-src")), "")
    check("pages carry a Content-Security-Policy that allows scripts only from this site",
          script_src.strip() == "script-src 'self'" and "unsafe-inline" not in script_src and "unsafe-eval" not in csp)
    check("the policy forbids framing, plugins and other form targets",
          "frame-ancestors 'none'" in csp and "object-src 'none'" in csp and "form-action 'self'" in csp)
    check("pages cannot be framed (X-Frame-Options DENY), are not sniffed, and are never cached",
          login.headers.get("X-Frame-Options") == "DENY" and login.headers.get("X-Content-Type-Options") == "nosniff"
          and login.headers.get("Cache-Control") == "no-store")
    check("pages send no Referer to other sites", login.headers.get("Referrer-Policy") == "no-referrer")
    check("the home page has the same headers", home.headers.get("Content-Security-Policy") == csp and home.headers.get("X-Frame-Options") == "DENY")
    api = client.get("/api/health")
    check("API answers keep their own headers and get no page policy",
          api.headers.get("Cache-Control") == "no-store" and "Content-Security-Policy" not in api.headers)

    # --- what the pages are made of -------------------------------------------------------------
    pages = {path.name: path.read_text(encoding="utf-8") for path in TEMPLATES.glob("*.html")}
    check("no template has an inline <script> block or onclick-style handler (the policy would block them)",
          all(not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", text) and not re.search(r"\son[a-z]+\s*=", text) for text in pages.values()))
    outside = {url for text in pages.values() for url in re.findall(r"https?://[^\s\"'<>]+", text)
               if not url.startswith("https://cdn.jsdelivr.net/")}
    check("the only outside address the pages load from is the Bootstrap CDN", not outside)
    scripts = {path.name: path.read_text(encoding="utf-8") for path in (STATIC / "js").glob("*.js")}
    check("our scripts never use innerHTML, eval or document.write (text from the server is shown as plain text)",
          all(not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|eval\(|document\.write|new Function", text) for text in scripts.values()))
    check("the token is kept in sessionStorage only (never localStorage or cookies)",
          "sessionStorage" in scripts["api.js"] and not any("localStorage" in t or "document.cookie" in t for t in scripts.values()))

    css = (STATIC / "css" / "hub.css").read_text(encoding="utf-8")
    check("hidden sections stay hidden even when the Bootstrap CDN is unreachable (hub.css has its own d-none rule)",
          re.search(r"\.d-none\s*\{\s*display:\s*none\s*!important", css) is not None)

    # --- student dashboard (Step 18 & Step 23) -----------------------------------------------------
    for element in ("student-dashboard", "overall-badge", "overall-message", "slip-card", "slip-qr", "slip-code", "slip-token", "slip-copy", "slip-print", "office-cards", "office-card-template", "refresh-button"):
        check(f"the home page has the dashboard element #{element}", f'id="{element}"' in home_html)
    check("the dashboard asks the API for the student's own clearance and signed slip (nothing is built into the page)",
          "/api/clearance/" in scripts["home.js"] and "/api/slip/" in scripts["home.js"] and "encodeURIComponent" in scripts["home.js"])
    check("hold reasons and names are written with textContent (so a hold reason can never inject HTML)",
          sum(t.count("textContent") for t in scripts.values()) >= 20)
    check("a hold shows the words ON HOLD, not just a colour", "ON HOLD" in scripts["view.js"] and "status-hold" in (STATIC / "css" / "hub.css").read_text(encoding="utf-8"))

    # --- staff dashboard (Step 19 & Step 23) -------------------------------------------------------
    for element in ("staff-dashboard", "lookup-form", "lookup-id", "student-panel", "btn-signoff", "btn-hold", "action-panel",
                    "hold-reason", "action-confirm", "action-cancel", "slip-verify-card", "verify-slip-form", "verify-slip-token",
                    "holds-table", "holds-prev", "holds-next", "hold-row-template"):
        check(f"the home page has the staff element #{element}", f'id="{element}"' in home_html)
    check("the page loads view.js, staff.js and admin.js before home.js",
          home_html.index("js/view.js") < home_html.index("js/staff.js") < home_html.index("js/admin.js") < home_html.index("js/home.js"))
    staff_js = scripts["staff.js"]
    check("staff.js lists holds for the staff member's own office, looks students up, and verifies clearance slips",
          "/api/clearance?hold_office=" in staff_js and '"/api/clearance/" + encodeURIComponent' in staff_js and '"/api/slip/verify"' in staff_js)
    check("staff.js writes only through the Step 16 endpoints (signoff and hold), after a confirmation panel",
          '"/" + state.action' in staff_js and 'openAction("signoff")' in staff_js and 'openAction("hold")' in staff_js and "action-confirm" in staff_js)
    check("there is no way in the page to choose another office (the office comes from /api/me only)",
          "office_code" in staff_js and "lookup-office" not in home_html and 'name="office"' not in home_html)

    # --- admin dashboard (Step 20 & Step 22) -------------------------------------------------------
    for element in ("admin-dashboard", "admin-summary", "registrar-report-card", "report-status", "report-masked",
                    "report-download-csv", "report-download-json", "report-download-xml",
                    "admin-tabs", "admin-filters", "admin-table", "admin-body", "admin-prev", "admin-next", "admin-error"):
        check(f"the home page has the admin element #{element}", f'id="{element}"' in home_html)
    admin_js = scripts["admin.js"]
    check("admin.js reads the data endpoints, summary, and Registrar report endpoint",
          all(path in admin_js for path in ('"/api/clearance"', '"/api/imports"', '"/api/rejects"', '"/api/audit"', '"/api/summary"', '"/api/reports/registrar?')))
    check("admin.js only reads: it never sends POST, PUT, PATCH or DELETE (separation of duties)",
          not re.search(r'request\(\s*"(POST|PUT|PATCH|DELETE)"', admin_js) and "signoff" not in admin_js)
    check("the admin page has no sign-off or hold buttons", "btn-signoff" not in admin_js and "action-confirm" not in admin_js)
    check("table cells are filled with textContent (a reason or file name cannot inject HTML)",
          "textContent = text" in admin_js and "innerHTML" not in admin_js)

    # --- clearance deadline card (Step 21) ---------------------------------------------------------
    for element in ("deadline-card", "deadline-label", "deadline-date", "deadline-badge", "deadline-note", "deadline-warning"):
        check(f"the home page has the deadline element #{element}", f'id="{element}"' in home_html)
    check("home.js loads the deadline for every role, and failing to load it does not break the page",
          '"/api/deadline"' in scripts["home.js"] and "HubView.renderDeadline" in scripts["home.js"] and scripts["home.js"].index("loadDeadline();") < scripts["home.js"].index('user.role === "student"'))
    check("the deadline is drawn with textContent from the API's fields (no date or text is built into the page)",
          "renderDeadline" in scripts["view.js"] and "textContent" in scripts["view.js"] and not re.search(r"\d{4}-\d{2}-\d{2}", home_html))
    check("the date is built from its parts (so a reader's time zone cannot move the deadline by a day)", "new Date(Number(parts[1])" in scripts["view.js"])
    check("the page has the warning style for a deadline that is close", ".status-warning" in css)

    # --- static files -----------------------------------------------------------------------------
    for name in ("js/api.js", "js/view.js", "js/login.js", "js/home.js", "js/staff.js", "js/admin.js", "css/hub.css"):
        r = client.get(f"/static/{name}")
        check(f"static file {name} is served (200)", r.status_code == 200 and len(r.data) > 100)
    check("scripts are served as JavaScript", "javascript" in client.get("/static/js/api.js").mimetype)
    probes = ("/static/../config.py", "/static/%2e%2e/config.py", "/static/..%2f..%2f.env", "/static/..\\..\\.env")
    leaked = [p for p in probes if client.get(p).status_code == 200 or b"FLASK_SECRET_KEY" in client.get(p).data]
    check("a path-traversal attempt on /static cannot reach project files", not leaked)

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)