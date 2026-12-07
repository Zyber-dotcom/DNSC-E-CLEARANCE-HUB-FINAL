"""Vue interface tests (Kirby's front-end part). Run from the project root with:  python -m tests.test_vue_app

Checks that the built Vue site is served safely at /app/, that it obeys the same rules as the other pages
(no inline scripts, no outside addresses, security headers) and that every URL it calls exists in the Hub API.
"""
import logging
import re
import sys
import tempfile
from pathlib import Path

from app import create_app

logging.disable(logging.CRITICAL)

results = []
ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "app" / "vue_dist"
SOURCE = ROOT / "frontend" / "src"


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    app = create_app({"DATABASE_PATH": Path(tmp) / "vue.db", "TESTING": True})
    client = app.test_client()

    # --- the site is served -----------------------------------------------------------------------
    r = client.get("/app/")
    html = r.get_data(as_text=True)
    check("/app/ answers 200 as HTML and has the app root", r.status_code == 200 and r.mimetype == "text/html" and 'id="app"' in html)
    check("/app (no slash) redirects to /app/", client.get("/app").status_code in (301, 308) and client.get("/app").headers["Location"].endswith("/app/"))
    check("the page is mobile friendly (viewport meta) and has a title", 'name="viewport"' in html and "<title>DNSC e-Clearance" in html)

    # --- same security rules as the other pages ---------------------------------------------------
    csp = r.headers.get("Content-Security-Policy", "")
    script_src = next((part for part in csp.split(";") if part.strip().startswith("script-src")), "")
    check("the page carries a policy that allows scripts only from this site", script_src.strip() == "script-src 'self'" and "unsafe-eval" not in csp)
    check("pages cannot be framed, are not sniffed, send no Referer and are never cached",
          r.headers.get("X-Frame-Options") == "DENY" and r.headers.get("X-Content-Type-Options") == "nosniff"
          and r.headers.get("Referrer-Policy") == "no-referrer" and r.headers.get("Cache-Control") == "no-store")
    check("index.html has no inline <script> block and no onclick-style handler (the policy would block them)",
          not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html) and not re.search(r"\son[a-z]+\s*=", html))
    check("index.html loads nothing from another site", not re.findall(r"https?://", html))
    check("index.html contains no student data", not re.findall(r"\d{4}-\d{5}", html))

    # --- every file the page links to is served with the right type -------------------------------
    links = re.findall(r'(?:src|href)="(/app/[^"]+)"', html)
    check("index.html links to a script and a stylesheet", any(l.endswith(".js") for l in links) and any(l.endswith(".css") for l in links))
    bad = [l for l in links if client.get(l).status_code != 200]
    check("every linked file is served (200)", links and not bad)
    js = next(l for l in links if l.endswith(".js"))
    css = next(l for l in links if l.endswith(".css"))
    check("scripts are served as JavaScript and styles as CSS", "javascript" in client.get(js).mimetype and client.get(css).mimetype == "text/css")
    stylesheet = (ROOT / "app" / "vue_dist" / css.removeprefix("/app/")).read_text(encoding="utf-8")
    fonts = re.findall(r"url\(([^)]+)\)", stylesheet)
    check("fonts and images are files on this site (no data: or outside addresses, which the policy would block)",
          fonts and all(not u.strip("\"'").startswith(("data:", "http")) for u in fonts))
    font_url = "/app/assets/" + next(u for u in fonts if u.endswith(".woff2")).strip("\"'").split("/")[-1]
    check("a font file is served", client.get(font_url).status_code == 200)

    probes = ("/app/../config.py", "/app/%2e%2e/config.py", "/app/..%2f..%2f.env", "/app/..\\..\\.env", "/app/assets/../../.env")
    leaked = [p for p in probes if client.get(p).status_code == 200 or b"FLASK_SECRET_KEY" in client.get(p).data]
    check("a path-traversal attempt on /app cannot reach project files", not leaked)
    check("a file that does not exist answers 404", client.get("/app/nothing-here.js").status_code == 404)

    # --- the other pages are untouched ------------------------------------------------------------
    check("the original pages are still there with ?classic=1", client.get("/login?classic=1").status_code == 200 and client.get("/home?classic=1").status_code == 200)
    check("the home address sends visitors to the Vue interface", client.get("/").status_code == 302 and client.get("/").headers["Location"].endswith("/app/"))

    # --- the Vue code follows the project rules ---------------------------------------------------
    sources = {p.relative_to(SOURCE).as_posix(): p.read_text(encoding="utf-8") for p in SOURCE.rglob("*") if p.suffix in (".vue", ".js") and ".test." not in p.name}
    check("our Vue source never uses v-html, innerHTML, eval, document.write or new Function",
          all(not re.search(r"v-html|innerHTML|outerHTML|insertAdjacentHTML|eval\(|document\.write|new Function", t) for t in sources.values()))
    check("the token is kept in sessionStorage only (never localStorage or cookies)",
          "sessionStorage" in sources["api/http.js"] and not any("localStorage" in t or "document.cookie" in t for t in sources.values()))
    bundle = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in (DIST / "assets").glob("*.js"))
    check("the built site never reads or writes cookies or localStorage", "document.cookie" not in bundle and "localStorage" not in bundle)
    check("the built site does not contain the demo data", "Navarro" not in bundle and "DNSC-5AF9" not in bundle)

    # --- every URL the Vue code calls exists in the API ------------------------------------------
    endpoint_text = sources["api/endpoints.js"]
    wanted = {re.sub(r"\$\{[^}]*\}", "<p>", m) for m in re.findall(r"[`'](/[^`']*)[`']", endpoint_text)}
    served = {re.sub(r"<[^>]+>", "<p>", rule.rule) for rule in app.url_map.iter_rules()}
    missing = sorted(w for w in wanted if "/api" + w not in served)
    check(f"all {len(wanted)} URLs in frontend/src/api/endpoints.js exist in the Hub API", wanted and not missing)
    if missing:
        print("   missing:", missing)

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)
