"""The web pages (R8). The pages are only a shell: all data comes from the /api endpoints through JavaScript,
so the API's permission checks are the single source of truth about who may see what."""
from pathlib import Path

from flask import Blueprint, redirect, render_template, request, send_from_directory, url_for

ui = Blueprint("ui", __name__)

# The Vue interface (source in frontend/, built with "npm run build") is served at /app/.
VUE_DIST = Path(__file__).resolve().parent / "vue_dist"

# Only our own scripts, styles and the Bootstrap CDN may load. No inline scripts and no framing (clickjacking).
# The Permissions-Policy for camera allows it for the Hub's own origin only.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "style-src 'self' https://cdn.jsdelivr.net; "
    "script-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "font-src 'self' https://cdn.jsdelivr.net; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)

# Permissions-Policy header: allow camera for the Hub's own origin only
# The camera is needed for QR code scanning in the Verify page
PERMISSIONS_POLICY = "camera=({source}), microphone=()"


@ui.after_app_request
def add_page_headers(response):
    """Security headers for the HTML pages (the /api responses get their own headers in api.py)."""
    if response.mimetype == "text/html" and not request.path.startswith("/api"):
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["Permissions-Policy"] = PERMISSIONS_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
    return response


@ui.get("/")
def index():
    return redirect(url_for("ui.vue_app"))


# The Vue interface (served at /app/, see below) is the main interface. The original Bootstrap pages are kept for the team:
# add ?classic=1 to open them, for example /login?classic=1 and /home?classic=1.
@ui.get("/login")
def login_page():
    if not request.args.get("classic"):
        return redirect(url_for("ui.vue_app") + "#/login")
    return render_template("login.html")


@ui.get("/home")
def home_page():
    if not request.args.get("classic"):
        return redirect(url_for("ui.vue_app"))
    # The page itself holds no student data. Its script asks /api/me and sends visitors without a valid token back to /login.
    return render_template("home.html")


# ----- the Vue interface at /app/ -------------------------------------------------------------------------------------
# It is a static site: one index.html plus hashed script, style, font and image files. It holds no student data
# and talks to /api only, exactly like the pages above, so the API's permission checks decide what anyone sees.

@ui.get("/app/")
def vue_app():
    return send_from_directory(VUE_DIST, "index.html")


@ui.get("/app/<path:filename>")
def vue_files(filename):
    return send_from_directory(VUE_DIST, filename)     # send_from_directory refuses paths that leave the folder
